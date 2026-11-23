# Shared host-side helpers for the fileask lab. Needs Hyper-V Administrators membership, no admin rights.
# Two VMs: DC1, the domain controller (and the lab network's DHCP), and FS1, the member file server with the shares.
Set-StrictMode -Version 2
$ErrorActionPreference = 'Stop'

$script:Lab = [ordered]@{
    Domain     = 'contoso.test'
    NetBios    = 'CONTOSO'
    VmRoot     = 'G:\Lab\vm'
    CacheRoot  = 'G:\Lab\cache\fileask'
    CredRoot   = 'C:\Lab\vm\filelab-dc1'          # DPAPI files only, never in the repo (domain: admin, dsrm, people)
    Switch     = 'FileLab'                        # internal switch: the lab's own network, shared only with this PC
    Prefix     = 24
    HostIp     = '10.21.0.2'                      # this PC on the lab network, handed out by DC1's DHCP server
    IsoPath    = 'G:\Lab\iso\WinServer2025_Eval_en-us.iso'
    IsoBytes   = 8152356864
    IsoSha256  = '7B052573BA7894C9924E3E87BA732CCD354D18CB75A883EFA9B900EA125BFD51'
    Edition    = 'ServerDatacenterEval'           # with InstallationType 'Server Core'
    Marker     = 'fileask-lab'                    # in a VM's Notes; only a VM carrying it is ever deleted
    Checkpoint = 'ready'
    GuestDir   = 'C:\FileLab'                     # scripts and design copied into the VMs
    SharesRoot = 'C:\Shares'
    Vms        = [ordered]@{
        DC = [ordered]@{ Name = 'filelab-dc1'; Hostname = 'DC1'; Ip = '10.21.0.10'; Cpu = 2; MemMax = 4GB; Role = 'domain controller, DNS and DHCP' }
        FS = [ordered]@{ Name = 'filelab-fs1'; Hostname = 'FS1'; Ip = '10.21.0.11'; Cpu = 4; MemMax = 8GB; Role = 'member file server with the shares' }
    }
}
$script:LabDir = Split-Path -Parent $PSScriptRoot

function Get-LabConfig { $script:Lab }
function Get-LabDir { $script:LabDir }
function Get-LabVmSpec([ValidateSet('DC', 'FS')][string]$Role) { $script:Lab.Vms[$Role] }
function Get-FileServer { "$($script:Lab.Vms.FS.Hostname).$($script:Lab.Domain)" }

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

function Get-CredFile([string]$Name) {
    if ($Name -eq 'fs-local') { return Join-Path "C:\Lab\vm\$($script:Lab.Vms.FS.Name)" 'local-admin.xml' }
    Join-Path $script:Lab.CredRoot "$Name.xml"
}

function Save-LabCredential([string]$Name, $Credential) {
    $f = Get-CredFile $Name
    New-Item -ItemType Directory -Path (Split-Path -Parent $f) -Force | Out-Null
    $Credential | Export-Clixml -LiteralPath $f -Depth 3
}

function Get-LabCredential([string]$Name) {
    $f = Get-CredFile $Name
    if (-not (Test-Path -LiteralPath $f)) { throw "No lab credential '$Name' at $f. Build the lab first: lab\New-FileLab.ps1" }
    Import-Clixml -LiteralPath $f
}

# CONTOSO\Administrator (the DC's local Administrator before the promotion, same password). -Local: the VM's own
# local Administrator, before it is a DC or joins the domain.
function Get-LabAdmin([switch]$Local, [ValidateSet('DC', 'FS')][string]$Role = 'DC') {
    if ($Local) {
        $c = if ($Role -eq 'FS') { Get-LabCredential 'fs-local' } else { Get-LabCredential 'admin' }
        return New-Object System.Management.Automation.PSCredential('Administrator', $c.Password)
    }
    Get-LabCredential 'admin'
}

function Get-LabPeople { @(Get-LabCredential 'people') }

# --- The VMs -----------------------------------------------------------------------------------------------------

function Get-LabVm([ValidateSet('DC', 'FS')][string]$Role = 'DC') { Get-VM -Name $script:Lab.Vms[$Role].Name -ErrorAction SilentlyContinue }

function Assert-OurVm($Vm) {
    if ($Vm -and ($Vm.Notes -notlike "*$($script:Lab.Marker)*")) {
        throw "A VM named $($Vm.Name) exists but was not built by this lab (no '$($script:Lab.Marker)' in its notes). Not touching it."
    }
}

# Runs a script block in a VM over PowerShell Direct (VMBus: no network needed).
function Invoke-Guest {
    param([Parameter(Mandatory = $true)][scriptblock]$ScriptBlock, [object[]]$ArgumentList = @(), $Credential,
          [ValidateSet('DC', 'FS')][string]$Role = 'DC')
    if (-not $Credential) { $Credential = Get-LabAdmin }
    Invoke-Command -VMName $script:Lab.Vms[$Role].Name -Credential $Credential -ScriptBlock $ScriptBlock -ArgumentList $ArgumentList
}

# Waits until PowerShell Direct answers with this credential and $Ready returns true inside the VM.
function Wait-Guest {
    param($Credential, [scriptblock]$Ready = { $true }, [int]$Minutes = 20, [string]$What = 'the VM', [ValidateSet('DC', 'FS')][string]$Role = 'DC')
    if (-not $Credential) { $Credential = Get-LabAdmin }
    $name = $script:Lab.Vms[$Role].Name
    $deadline = (Get-Date).AddMinutes($Minutes); $last = ''
    while ((Get-Date) -lt $deadline) {
        try {
            $ok = Invoke-Command -VMName $name -Credential $Credential -ScriptBlock $Ready -ErrorAction Stop
            if ($ok) { return }
            $last = 'not ready yet'
        } catch { $last = $_.Exception.Message }
        Start-Sleep -Seconds 10
    }
    throw "Timed out after $Minutes minutes waiting for $What on $name (last: $last). Look at it: vmconnect localhost $name"
}

# The domain is usable: AD web services answer, SYSVOL is shared, the DC finds itself.
function Wait-Domain([int]$Minutes = 20) {
    Wait-Guest -Role DC -Minutes $Minutes -What 'Active Directory' -Ready {
        try {
            $null = Get-ADDomain -ErrorAction Stop
            $s = Get-SmbShare -Name SYSVOL, NETLOGON -ErrorAction Stop
            (@($s).Count -eq 2) -and ((nltest /dsgetdc:contoso.test 2>&1 | Out-String) -match 'DC1')
        } catch { $false }
    }
}

# The file server is in the domain, its secure channel to DC1 works, and (once built) its shares are up. If FS1 booted
# before its network was ready, its first try at the secure channel failed and Windows waits a long time before trying
# again: re-establish it (no credentials needed while the machine password is valid).
function Wait-FileServer([int]$Minutes = 15, [switch]$Shares) {
    $sb = {
        param($shares)
        try {
            $ok = Test-ComputerSecureChannel
            if (-not $ok) { nltest /sc_reset:contoso.test | Out-Null; $ok = Test-ComputerSecureChannel }
            $ok -and (-not $shares -or @(Get-SmbShare -Name Public -ErrorAction Stop).Count -eq 1)
        } catch { $false }
    }
    $deadline = (Get-Date).AddMinutes($Minutes); $last = ''
    while ((Get-Date) -lt $deadline) {
        try { if (Invoke-Command -VMName $script:Lab.Vms.FS.Name -Credential (Get-LabAdmin) -ScriptBlock $sb -ArgumentList ([bool]$Shares) -ErrorAction Stop) { return } ; $last = 'not ready yet' }
        catch { $last = $_.Exception.Message }
        Start-Sleep -Seconds 10
    }
    throw "Timed out after $Minutes minutes waiting for the file server (last: $last). Look at it: vmconnect localhost $($script:Lab.Vms.FS.Name)"
}

function Start-LabVm([ValidateSet('DC', 'FS')][string]$Role = 'DC') {
    $vm = Get-LabVm $Role
    if (-not $vm) { throw "No VM $($script:Lab.Vms[$Role].Name). Build it: lab\New-FileLab.ps1" }
    if ($vm.State -ne 'Running') { Start-VM -Name $vm.Name }
}

function Stop-LabVm([ValidateSet('DC', 'FS')][string]$Role = 'DC', [switch]$TurnOff) {
    $vm = Get-LabVm $Role
    if (-not $vm -or $vm.State -eq 'Off') { return }
    if ($TurnOff) { Stop-VM -Name $vm.Name -TurnOff -Force; return }
    try { Stop-VM -Name $vm.Name -Force -ErrorAction Stop }   # guest shutdown through the integration service
    catch { Say "Clean shutdown of $($vm.Name) failed ($($_.Exception.Message)); turning off." Yellow; Stop-VM -Name $vm.Name -TurnOff -Force }
}

# The whole lab: DC1 first (FS1 needs it at boot), FS1 last; the other way round when stopping.
function Start-Lab { Start-LabVm DC; Wait-Domain -Minutes 15; Start-LabVm FS; Wait-FileServer -Shares -Minutes 15 }
function Stop-Lab([switch]$TurnOff) { Stop-LabVm FS -TurnOff:$TurnOff; Stop-LabVm DC -TurnOff:$TurnOff }
function Restore-Lab {
    foreach ($r in 'FS', 'DC') {
        $vm = Get-LabVm $r; if (-not $vm) { throw "No VM $($script:Lab.Vms[$r].Name). Build it: lab\New-FileLab.ps1" }
        Assert-OurVm $vm
        Stop-LabVm $r -TurnOff
        Restore-VMSnapshot -VMName $vm.Name -Name $script:Lab.Checkpoint -Confirm:$false
    }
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

# Writes a folder into an ISO file with IMAPI2 (built into Windows, no admin rights).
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

# Presses the Down arrow on a VM's keyboard for a while: gets past "Press any key to boot from CD or DVD". Not Enter:
# when Setup starts quickly (the ISO already in the host's cache), a late Enter lands on Setup's Cancel button.
function Send-BootKeys([ValidateSet('DC', 'FS')][string]$Role = 'DC', [int]$Seconds = 10) {
    $cs = Get-CimInstance -Namespace root\virtualization\v2 -ClassName Msvm_ComputerSystem -Filter "ElementName='$($script:Lab.Vms[$Role].Name)'"
    $kb = Get-CimAssociatedInstance -InputObject $cs -ResultClassName Msvm_Keyboard
    for ($i = 0; $i -lt ($Seconds * 2); $i++) { Invoke-CimMethod -InputObject $kb -MethodName TypeKey -Arguments @{ keyCode = [uint32]0x28 } | Out-Null; Start-Sleep -Milliseconds 500 }
}

# This PC's address on the lab network ('' while it has none: it asks DC1's DHCP server every few minutes).
function Get-HostLabAddress {
    $a = Get-NetIPAddress -InterfaceAlias "vEthernet ($($script:Lab.Switch))" -AddressFamily IPv4 -ErrorAction SilentlyContinue | Where-Object { $_.IPAddress -notlike '169.254.*' } | Select-Object -First 1
    if ($a) { $a.IPAddress } else { '' }
}

function Save-LabScreen([ValidateSet('DC', 'FS')][string]$Role, [string]$Name) {
    $dir = Join-Path $script:Lab.CacheRoot 'screens'
    $path = Join-Path $dir ("{0:yyyyMMdd-HHmmss}-{1}.png" -f (Get-Date), $Name)
    try { & (Join-Path $script:LabDir 'tools\Save-VMScreen.ps1') -Vm $script:Lab.Vms[$Role].Name -Path $path; $path } catch { $null }
}

Export-ModuleMember -Function * -Variable @()
