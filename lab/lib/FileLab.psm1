# Shared host-side helpers for the fileask lab. Needs Hyper-V Administrators membership, no admin rights.
Set-StrictMode -Version 2
$ErrorActionPreference = 'Stop'

$script:Lab = [ordered]@{
    VmName     = 'filelab-dc1'
    Hostname   = 'DC1'
    Domain     = 'contoso.test'
    NetBios    = 'CONTOSO'
    VmRoot     = 'G:\Lab\vm'
    CacheRoot  = 'G:\Lab\cache\fileask'
    CredRoot   = 'C:\Lab\vm\filelab-dc1'          # DPAPI files only, never in the repo
    Switch     = 'FileLab'                        # internal switch: the lab's own network, shared only with this PC
    IpAddress  = '10.21.0.10'
    HostIp     = '10.21.0.2'                      # this PC on the lab network, handed out by DC1's DHCP server
    Prefix     = 24
    IsoPath    = 'G:\Lab\iso\WinServer2025_Eval_en-us.iso'
    IsoBytes   = 8152356864
    IsoSha256  = '7B052573BA7894C9924E3E87BA732CCD354D18CB75A883EFA9B900EA125BFD51'
    Edition    = 'ServerDatacenterEval'           # with InstallationType 'Server Core'
    Marker     = 'fileask-lab'                    # in the VM's Notes; only a VM carrying it is ever deleted
    Checkpoint = 'ready'
    GuestDir   = 'C:\FileLab'                     # scripts and design copied into the VM
    SharesRoot = 'C:\Shares'
}
$script:LabDir = Split-Path -Parent $PSScriptRoot

function Get-LabConfig { $script:Lab }
function Get-LabDir { $script:LabDir }

function Say([string]$Message, [ConsoleColor]$Color = [ConsoleColor]::Gray) {
    Write-Host ("{0:HH:mm:ss} {1}" -f (Get-Date), $Message) -ForegroundColor $Color
}

# --- Credentials (DPAPI: Export-Clixml encrypts the passwords to this Windows account) -----------------------------

function New-LabPassword([int]$Length = 22) {
    $all = 'ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789'.ToCharArray()
    $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    do {
        $bytes = New-Object byte[] $Length; $rng.GetBytes($bytes)
        $p = -join ($bytes | ForEach-Object { $all[$_ % $all.Length] })
    } until (($p -cmatch '[A-Z]') -and ($p -cmatch '[a-z]') -and ($p -match '[0-9]'))
    $p
}

function New-LabCredential([string]$UserName) {
    New-Object System.Management.Automation.PSCredential($UserName, (ConvertTo-SecureString (New-LabPassword) -AsPlainText -Force))
}

function Save-LabCredential([string]$Name, $Credential) {
    New-Item -ItemType Directory -Path $script:Lab.CredRoot -Force | Out-Null
    $Credential | Export-Clixml -LiteralPath (Join-Path $script:Lab.CredRoot "$Name.xml") -Depth 3
}

function Get-LabCredential([string]$Name) {
    $f = Join-Path $script:Lab.CredRoot "$Name.xml"
    if (-not (Test-Path -LiteralPath $f)) { throw "No lab credential '$Name' at $f. Build the lab first: lab\New-FileLab.ps1" }
    Import-Clixml -LiteralPath $f
}

# The local Administrator before the promotion becomes CONTOSO\Administrator after it, same password.
function Get-LabAdmin([switch]$Local) {
    $c = Get-LabCredential 'admin'
    if ($Local) { return New-Object System.Management.Automation.PSCredential('Administrator', $c.Password) }
    $c
}

function Get-LabPeople { @(Get-LabCredential 'people') }

# --- The VM ------------------------------------------------------------------------------------------------------

function Get-LabVm { Get-VM -Name $script:Lab.VmName -ErrorAction SilentlyContinue }

function Assert-OurVm($Vm) {
    if ($Vm -and ($Vm.Notes -notlike "*$($script:Lab.Marker)*")) {
        throw "A VM named $($Vm.Name) exists but was not built by this lab (no '$($script:Lab.Marker)' in its notes). Not touching it."
    }
}

# Runs a script block in the VM over PowerShell Direct (VMBus: no network needed).
function Invoke-Guest {
    param([Parameter(Mandatory = $true)][scriptblock]$ScriptBlock, [object[]]$ArgumentList = @(), $Credential, $Session)
    if ($Session) { return Invoke-Command -Session $Session -ScriptBlock $ScriptBlock -ArgumentList $ArgumentList }
    if (-not $Credential) { $Credential = Get-LabAdmin }
    Invoke-Command -VMName $script:Lab.VmName -Credential $Credential -ScriptBlock $ScriptBlock -ArgumentList $ArgumentList
}

# Waits until PowerShell Direct answers with this credential and $Ready returns true inside the VM.
function Wait-Guest {
    param($Credential, [scriptblock]$Ready = { $true }, [int]$Minutes = 20, [string]$What = 'the VM')
    if (-not $Credential) { $Credential = Get-LabAdmin }
    $deadline = (Get-Date).AddMinutes($Minutes); $last = ''
    while ((Get-Date) -lt $deadline) {
        try {
            $ok = Invoke-Command -VMName $script:Lab.VmName -Credential $Credential -ScriptBlock $Ready -ErrorAction Stop
            if ($ok) { return }
            $last = 'not ready yet'
        } catch { $last = $_.Exception.Message }
        Start-Sleep -Seconds 10
    }
    throw "Timed out after $Minutes minutes waiting for $What (last: $last). Look at it: vmconnect localhost $($script:Lab.VmName)"
}

# The domain is usable: AD web services answer, SYSVOL is shared, the DC finds itself.
function Wait-Domain([int]$Minutes = 20) {
    Wait-Guest -Minutes $Minutes -What 'Active Directory' -Ready {
        try {
            $null = Get-ADDomain -ErrorAction Stop
            $s = Get-SmbShare -Name SYSVOL, NETLOGON -ErrorAction Stop
            (@($s).Count -eq 2) -and ((nltest /dsgetdc:contoso.test 2>&1 | Out-String) -match 'DC1')
        } catch { $false }
    }
}

function Start-LabVm {
    $vm = Get-LabVm
    if (-not $vm) { throw "No VM $($script:Lab.VmName). Build it: lab\New-FileLab.ps1" }
    if ($vm.State -ne 'Running') { Start-VM -Name $script:Lab.VmName }
}

function Stop-LabVm([switch]$TurnOff) {
    $vm = Get-LabVm
    if (-not $vm -or $vm.State -eq 'Off') { return }
    if ($TurnOff) { Stop-VM -Name $script:Lab.VmName -TurnOff -Force; return }
    try { Stop-VM -Name $script:Lab.VmName -Force -ErrorAction Stop }   # guest shutdown through the integration service
    catch { Say "Clean shutdown failed ($($_.Exception.Message)); turning off." Yellow; Stop-VM -Name $script:Lab.VmName -TurnOff -Force }
}

# --- Media -------------------------------------------------------------------------------------------------------

# Lists the images inside install.wim by reading the WIM's own XML (no DISM, so no admin rights needed).
function Get-WimImages([string]$WimPath) {
    $fs = [System.IO.File]::OpenRead($WimPath)
    try {
        $br = New-Object System.IO.BinaryReader($fs)
        $fs.Position = 72                      # header: the XML resource (7-byte size + flags, offset, original size)
        $sizeBytes = $br.ReadBytes(8); $sizeBytes[7] = 0
        $size = [BitConverter]::ToInt64($sizeBytes, 0); $off = $br.ReadInt64()
        $fs.Position = $off
        $text = [System.Text.Encoding]::Unicode.GetString($br.ReadBytes([int]$size)).TrimStart([char]0xFEFF)
    } finally { $fs.Close() }
    $x = [xml]$text
    foreach ($img in $x.WIM.IMAGE) {
        [pscustomobject]@{
            Index = [int]$img.INDEX; Name = $img.NAME; EditionId = $img.WINDOWS.EDITIONID
            InstallationType = $img.WINDOWS.INSTALLATIONTYPE
            Build = "$($img.WINDOWS.VERSION.BUILD).$($img.WINDOWS.VERSION.SPBUILD)"
        }
    }
}

# Writes a folder into an ISO file with IMAPI2 (built into Windows, no admin rights). UDF, so no 4 GB file limit.
function New-IsoFromFolder([string]$Folder, [string]$Path, [string]$Label) {
    if (-not ('FileLabIsoWriter' -as [type])) {
        Add-Type -TypeDefinition @'
using System; using System.IO; using System.Runtime.InteropServices.ComTypes;
public static class FileLabIsoWriter {
    public static void Write(string path, object comStream, int blockSize, int totalBlocks) {
        IStream s = (IStream)comStream; byte[] buf = new byte[blockSize];
        using (FileStream f = new FileStream(path, FileMode.Create, FileAccess.Write)) {
            for (int i = 0; i < totalBlocks; i++) { s.Read(buf, blockSize, IntPtr.Zero); f.Write(buf, 0, blockSize); }
        }
    }
}
'@
    }
    $fsi = $null; $res = $null
    try {
        $fsi = New-Object -ComObject IMAPI2FS.MsftFileSystemImage
        $fsi.FileSystemsToCreate = 3; $fsi.VolumeName = $Label     # ISO9660 + Joliet: Windows Setup reads it
        $fsi.Root.AddTree($Folder, $false)
        $res = $fsi.CreateResultImage()
        [FileLabIsoWriter]::Write($Path, $res.ImageStream, $res.BlockSize, $res.TotalBlocks)
    } finally {
        if ($res) { [void][System.Runtime.InteropServices.Marshal]::ReleaseComObject($res) }
        if ($fsi) { [void][System.Runtime.InteropServices.Marshal]::ReleaseComObject($fsi) }
    }
}

# Presses the Down arrow on the VM's keyboard for a while: gets past "Press any key to boot from CD or DVD". Not Enter:
# when Setup starts quickly (the ISO already in the host's cache), a late Enter lands on Setup's Cancel button.
function Send-BootKeys([int]$Seconds = 10) {
    $cs = Get-CimInstance -Namespace root\virtualization\v2 -ClassName Msvm_ComputerSystem -Filter "ElementName='$($script:Lab.VmName)'"
    $kb = Get-CimAssociatedInstance -InputObject $cs -ResultClassName Msvm_Keyboard
    for ($i = 0; $i -lt ($Seconds * 2); $i++) { Invoke-CimMethod -InputObject $kb -MethodName TypeKey -Arguments @{ keyCode = [uint32]0x28 } | Out-Null; Start-Sleep -Milliseconds 500 }
}

# This PC's address on the lab network ('' while it has none: it asks DC1's DHCP server every few minutes).
function Get-HostLabAddress {
    $a = Get-NetIPAddress -InterfaceAlias "vEthernet ($($script:Lab.Switch))" -AddressFamily IPv4 -ErrorAction SilentlyContinue | Where-Object { $_.IPAddress -notlike '169.254.*' } | Select-Object -First 1
    if ($a) { $a.IPAddress } else { '' }
}

function Save-LabScreen([string]$Name) {
    $dir = Join-Path $script:Lab.CacheRoot 'screens'
    $path = Join-Path $dir ("{0:yyyyMMdd-HHmmss}-{1}.png" -f (Get-Date), $Name)
    try { & (Join-Path $script:LabDir 'tools\Save-VMScreen.ps1') -Vm $script:Lab.VmName -Path $path; $path } catch { $null }
}

Export-ModuleMember -Function * -Variable @()
