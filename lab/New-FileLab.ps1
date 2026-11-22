<#
.SYNOPSIS
    Builds the fileask test company in one command: a Windows Server 2025 VM from the ISO, unattended, as the domain
    controller and file server of contoso.test, with its people, groups, shares, traps and documents, and a
    checkpoint "ready". The VM is left switched off.

.DESCRIPTION
    Needs Hyper-V Administrators membership only (no admin rights on the host): Windows Setup applies the Server Core
    image from install.wim to the VM's disk, driven by an answer file on a second virtual DVD.

    Stages, in order (-From and -To pick a range; the default is everything):
      Corpus      builds the documents on the host (downloads cached under G:\Lab\cache\fileask) and the manifest
      Windows     deletes the old VM, installs Windows Server from the ISO, activates the evaluation if it can
      Domain      promotes the server to the first domain controller of contoso.test
      Company     OUs, people, AGDLP groups, shares (share + NTFS permissions, access-based enumeration), traps
      Documents   copies the documents into the shares and sets the per-file permissions
      Checkpoint  shuts down and takes the checkpoint "ready"

    Running it again rebuilds from scratch. -Reset goes back to "ready" instead.
    Passwords are random, made at build time, and kept only in DPAPI files under C:\Lab\vm\filelab-dc1\.

.EXAMPLE
    .\New-FileLab.ps1            # build (or rebuild) everything
    .\New-FileLab.ps1 -Reset     # back to the checkpoint "ready"
#>
[CmdletBinding()]
param(
    [switch]$Reset,
    [ValidateSet('Corpus', 'Windows', 'Domain', 'Company', 'Documents', 'Checkpoint')][string]$From = 'Corpus',
    [ValidateSet('Corpus', 'Windows', 'Domain', 'Company', 'Documents', 'Checkpoint')][string]$To = 'Checkpoint',
    [switch]$NoActivate
)
$ErrorActionPreference = 'Stop'
Import-Module (Join-Path $PSScriptRoot 'lib\FileLab.psm1') -Force -DisableNameChecking
$L = Get-LabConfig
$labDir = $PSScriptRoot
$vmDir = Join-Path $L.VmRoot $L.VmName
$t0 = Get-Date

if ($Reset) {
    $vm = Get-LabVm; if (-not $vm) { throw "No VM $($L.VmName) to reset. Build it: .\New-FileLab.ps1" }
    Assert-OurVm $vm
    Stop-LabVm -TurnOff
    Restore-VMSnapshot -VMName $L.VmName -Name $L.Checkpoint -Confirm:$false
    Say "$($L.VmName) is back at '$($L.Checkpoint)' (switched off)." Green
    return
}

$stages = 'Corpus', 'Windows', 'Domain', 'Company', 'Documents', 'Checkpoint'
$run = $stages[([array]::IndexOf($stages, $From))..([array]::IndexOf($stages, $To))]
function Stage([string]$Name) { $script:run -contains $Name }

# --- Preflight ----------------------------------------------------------------------------------------------------
$me = [Security.Principal.WindowsIdentity]::GetCurrent()
if (-not (New-Object Security.Principal.WindowsPrincipal($me)).IsInRole([Security.Principal.SecurityIdentifier]'S-1-5-32-578')) {
    throw "$($me.Name) is not in Hyper-V Administrators."
}

# --- Corpus -------------------------------------------------------------------------------------------------------
if (Stage 'Corpus') {
    Say 'Stage Corpus: building the documents and the manifest ...' Cyan
    if (-not (Test-Path 'C:\Program Files\LibreOffice\program\soffice.exe')) { throw 'LibreOffice is needed to make the PDFs: winget install TheDocumentFoundation.LibreOffice' }
    if (-not (Get-Command py -ErrorAction SilentlyContinue)) { throw 'Python 3 is needed for the documents: winget install Python.PythonInstallManager' }
    $env:PYTHONIOENCODING = 'utf-8'
    $venv = Join-Path $L.CacheRoot 'venv'
    $py = Join-Path $venv 'Scripts\python.exe'
    if (-not (Test-Path -LiteralPath $py)) {
        Say "Creating the Python environment in $venv ..."
        & py -3 -m venv $venv; if ($LASTEXITCODE) { throw 'Could not create the Python environment (is Python 3 installed?).' }
    }
    & $py -m pip install --quiet --disable-pip-version-check -r (Join-Path $labDir 'docs\requirements.txt')
    if ($LASTEXITCODE) { throw 'pip install failed.' }
    & $py (Join-Path $labDir 'docs\build_corpus.py') --company (Join-Path $labDir 'company.json') --cache $L.CacheRoot --manifest (Join-Path $labDir 'manifest')
    if ($LASTEXITCODE) { throw 'The corpus build failed.' }
}

# --- Windows ------------------------------------------------------------------------------------------------------
if (Stage 'Windows') {
    Say 'Stage Windows: checking the ISO ...' Cyan
    $iso = Get-Item -LiteralPath $L.IsoPath
    if ($iso.Length -ne $L.IsoBytes) { throw "$($L.IsoPath) is $($iso.Length) bytes, expected $($L.IsoBytes)." }
    $hash = (Get-FileHash -LiteralPath $L.IsoPath -Algorithm SHA256).Hash
    if ($hash -ne $L.IsoSha256) { throw "$($L.IsoPath) has SHA-256 $hash, expected $($L.IsoSha256)." }
    $mount = Mount-DiskImage -ImagePath $L.IsoPath -PassThru
    try {
        $drive = ($mount | Get-Volume).DriveLetter
        $image = Get-WimImages "$($drive):\sources\install.wim" | Where-Object { $_.EditionId -eq $L.Edition -and $_.InstallationType -eq 'Server Core' } | Select-Object -First 1
    } finally { Dismount-DiskImage -ImagePath $L.IsoPath | Out-Null }
    if (-not $image) { throw "No $($L.Edition) Server Core image in the ISO." }
    Say "ISO verified (SHA-256 matches). Installing image $($image.Index): $($image.Name), build $($image.Build)."

    # The old VM goes, with its checkpoints and disks.
    $vm = Get-LabVm
    if ($vm) {
        Assert-OurVm $vm
        Say "Deleting the old $($L.VmName) ..."
        Stop-LabVm -TurnOff
        Remove-VM -Name $L.VmName -Force
    }
    if (Test-Path -LiteralPath $vmDir) {
        if ($vmDir -notlike 'G:\Lab\vm\filelab-*') { throw "Refusing to delete $vmDir." }
        for ($i = 1; ; $i++) {   # Hyper-V can hold the old disk for a few seconds after the VM is removed
            try { Remove-Item -LiteralPath $vmDir -Recurse -Force -ErrorAction Stop; break }
            catch { if ($i -ge 6) { throw }; Start-Sleep -Seconds 5 }
        }
    }
    New-Item -ItemType Directory -Path $vmDir -Force | Out-Null
    # The lab's own network, shared with this PC (an internal switch) so the tool here can reach the shares later.
    # Nothing routes between it and the internet or the home network.
    $sw = Get-VMSwitch -Name $L.Switch -ErrorAction SilentlyContinue
    if (-not $sw) { New-VMSwitch -Name $L.Switch -SwitchType Internal -Notes "fileask lab: $($L.VmName) and this PC, 10.21.0.0/24" | Out-Null }
    elseif ($sw.SwitchType -ne 'Internal') { Set-VMSwitch -Name $L.Switch -SwitchType Internal }

    # Fresh passwords, DPAPI only. The administrator's travels once in plain text, inside the answer ISO, deleted after setup.
    $adminPlain = New-LabPassword
    Save-LabCredential 'admin' (New-Object PSCredential("$($L.NetBios)\Administrator", (ConvertTo-SecureString $adminPlain -AsPlainText -Force)))
    Save-LabCredential 'dsrm' (New-LabCredential 'DSRM')
    $company = Get-Content -LiteralPath (Join-Path $labDir 'company.json') -Raw -Encoding UTF8 | ConvertFrom-Json
    Save-LabCredential 'people' @($company.people | ForEach-Object { New-LabCredential "$($L.NetBios)\$($_.sam)" })

    $comp = 'processorArchitecture="amd64" publicKeyToken="31bf3856ad364e35" language="neutral" versionScope="nonSxS"'
    $xml = @"
<?xml version="1.0" encoding="utf-8"?>
<unattend xmlns="urn:schemas-microsoft-com:unattend" xmlns:wcm="http://schemas.microsoft.com/WMIConfig/2002/State">
  <settings pass="windowsPE">
    <component name="Microsoft-Windows-International-Core-WinPE" $comp>
      <SetupUILanguage><UILanguage>en-US</UILanguage></SetupUILanguage>
      <InputLocale>en-US</InputLocale><SystemLocale>en-US</SystemLocale><UILanguage>en-US</UILanguage><UserLocale>en-US</UserLocale>
    </component>
    <component name="Microsoft-Windows-Setup" $comp>
      <DiskConfiguration>
        <Disk wcm:action="add">
          <DiskID>0</DiskID><WillWipeDisk>true</WillWipeDisk>
          <CreatePartitions>
            <CreatePartition wcm:action="add"><Order>1</Order><Type>EFI</Type><Size>260</Size></CreatePartition>
            <CreatePartition wcm:action="add"><Order>2</Order><Type>MSR</Type><Size>16</Size></CreatePartition>
            <CreatePartition wcm:action="add"><Order>3</Order><Type>Primary</Type><Extend>true</Extend></CreatePartition>
          </CreatePartitions>
          <ModifyPartitions>
            <ModifyPartition wcm:action="add"><Order>1</Order><PartitionID>1</PartitionID><Format>FAT32</Format><Label>System</Label></ModifyPartition>
            <ModifyPartition wcm:action="add"><Order>2</Order><PartitionID>2</PartitionID></ModifyPartition>
            <ModifyPartition wcm:action="add"><Order>3</Order><PartitionID>3</PartitionID><Format>NTFS</Format><Label>Windows</Label><Letter>C</Letter></ModifyPartition>
          </ModifyPartitions>
        </Disk>
      </DiskConfiguration>
      <ImageInstall><OSImage>
        <InstallFrom><MetaData wcm:action="add"><Key>/IMAGE/INDEX</Key><Value>$($image.Index)</Value></MetaData></InstallFrom>
        <InstallTo><DiskID>0</DiskID><PartitionID>3</PartitionID></InstallTo>
      </OSImage></ImageInstall>
      <UserData><AcceptEula>true</AcceptEula><FullName>Contoso IT</FullName><Organization>Contoso Ltd</Organization></UserData>
    </component>
  </settings>
  <settings pass="specialize">
    <component name="Microsoft-Windows-Shell-Setup" $comp>
      <ComputerName>$($L.Hostname)</ComputerName><TimeZone>Israel Standard Time</TimeZone>
      <RegisteredOrganization>Contoso Ltd</RegisteredOrganization><RegisteredOwner>Contoso IT</RegisteredOwner>
    </component>
  </settings>
  <settings pass="oobeSystem">
    <component name="Microsoft-Windows-International-Core" $comp>
      <InputLocale>en-US</InputLocale><SystemLocale>en-US</SystemLocale><UILanguage>en-US</UILanguage><UserLocale>en-US</UserLocale>
    </component>
    <component name="Microsoft-Windows-Shell-Setup" $comp>
      <OOBE><HideEULAPage>true</HideEULAPage></OOBE>
      <UserAccounts><AdministratorPassword><Value>$adminPlain</Value><PlainText>true</PlainText></AdministratorPassword></UserAccounts>
    </component>
  </settings>
</unattend>
"@
    $answerDir = Join-Path $vmDir 'answer'
    New-Item -ItemType Directory -Path $answerDir -Force | Out-Null
    [IO.File]::WriteAllText((Join-Path $answerDir 'autounattend.xml'), $xml, (New-Object Text.UTF8Encoding($false)))
    $adminPlain = $null; $xml = $null
    $answerIso = Join-Path $vmDir 'answer.iso'
    New-IsoFromFolder -Folder $answerDir -Path $answerIso -Label 'ANSWER'
    Remove-Item -LiteralPath $answerDir -Recurse -Force

    # Generation 2, Secure Boot, 2 vCPU, dynamic memory up to 4 GB, dynamic VHDX, on the lab's private switch.
    $vhd = Join-Path $vmDir "$($L.VmName).vhdx"
    New-VM -Name $L.VmName -Generation 2 -MemoryStartupBytes 2GB -NewVHDPath $vhd -NewVHDSizeBytes 127GB -Path $L.VmRoot -SwitchName $L.Switch | Out-Null
    Set-VM -Name $L.VmName -AutomaticCheckpointsEnabled $false -CheckpointType Standard -AutomaticStartAction Nothing -AutomaticStopAction ShutDown `
        -Notes "$($L.Marker): Contoso test company (DC1, contoso.test). Built $(Get-Date -Format 'yyyy-MM-dd HH:mm') by C:\Products\fileask\lab\New-FileLab.ps1. Passwords: DPAPI files in $($L.CredRoot)."
    Set-VMMemory -VMName $L.VmName -DynamicMemoryEnabled $true -MinimumBytes 1GB -StartupBytes 2GB -MaximumBytes 4GB
    Set-VMProcessor -VMName $L.VmName -Count 2
    Set-VMFirmware -VMName $L.VmName -EnableSecureBoot On -SecureBootTemplate MicrosoftWindows
    $dvd = Add-VMDvdDrive -VMName $L.VmName -Path $L.IsoPath -Passthru
    Add-VMDvdDrive -VMName $L.VmName -Path $answerIso | Out-Null
    Set-VMFirmware -VMName $L.VmName -FirstBootDevice $dvd
    Say "VM $($L.VmName) created (2 vCPU, 1-4 GB dynamic memory, 127 GB dynamic disk, switch $($L.Switch))."

    Start-VM -Name $L.VmName
    Send-BootKeys -Seconds 12
    Say 'Windows Setup is installing Server Core (unattended) ...'
    $local = Get-LabAdmin -Local
    try {
        Wait-Guest -Credential $local -Minutes 25 -What 'Windows Setup to finish' -Ready {
            $s = Get-ItemProperty 'HKLM:\SYSTEM\Setup'
            ($s.SystemSetupInProgress -eq 0) -and ($s.OOBEInProgress -eq 0)
        }
    } catch { $shot = Save-LabScreen 'setup-timeout'; if ($shot) { Say "Screen: $shot" Yellow }; throw }
    Get-VMDvdDrive -VMName $L.VmName | Set-VMDvdDrive -Path $null
    Remove-Item -LiteralPath $answerIso -Force
    $info = Invoke-Guest -Credential $local -ScriptBlock {
        # An offline lab: no automatic updates. The cached answer file goes too.
        New-Item 'HKLM:\SOFTWARE\Policies\Microsoft\Windows\WindowsUpdate\AU' -Force | Out-Null
        Set-ItemProperty 'HKLM:\SOFTWARE\Policies\Microsoft\Windows\WindowsUpdate\AU' -Name NoAutoUpdate -Value 1 -Type DWord
        Remove-Item C:\Windows\Panther\unattend.xml, C:\Windows\Panther\autounattend.xml -Force -ErrorAction SilentlyContinue
        $cv = Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion'
        "{0}.{1} {2} ({3})" -f $cv.CurrentBuild, $cv.UBR, $cv.EditionID, $cv.InstallationType
    }
    Say "Windows is installed: $info, $([int]((Get-Date) - $t0).TotalMinutes) min so far."

    # The evaluation must be activated within 10 days. Best effort, through the Default Switch (internet), then unplugged.
    if (-not $NoActivate -and (Get-VMSwitch -Name 'Default Switch' -ErrorAction SilentlyContinue)) {
        Say 'Activating the evaluation through the Default Switch ...'
        Add-VMNetworkAdapter -VMName $L.VmName -SwitchName 'Default Switch' -Name 'Activation'
        try {
            $act = Invoke-Guest -Credential $local -ScriptBlock {
                $deadline = (Get-Date).AddMinutes(3)
                while ((Get-Date) -lt $deadline) {
                    $ip = Get-NetIPAddress -AddressFamily IPv4 -ErrorAction SilentlyContinue | Where-Object { $_.PrefixOrigin -eq 'Dhcp' -and $_.IPAddress -notlike '169.254.*' }
                    if ($ip) { break }; Start-Sleep -Seconds 5
                }
                if (-not $ip) { return 'no DHCP address on the Default Switch' }
                Start-Sleep -Seconds 5
                $out = cscript.exe //nologo C:\Windows\System32\slmgr.vbs /ato 2>&1 | Out-String
                $p = Get-CimInstance SoftwareLicensingProduct -Filter "PartialProductKey IS NOT NULL AND ApplicationId='55c92734-d682-4d71-983e-d6ec3f16059f'" | Select-Object -First 1
                if ($p.LicenseStatus -eq 1) { "activated; evaluation ends in {0} days" -f [int]($p.GracePeriodRemaining / 1440) } else { "not activated: $($out.Trim())" }
            }
        } catch { $act = "failed: $($_.Exception.Message)" }
        Get-VMNetworkAdapter -VMName $L.VmName -Name 'Activation' | Remove-VMNetworkAdapter
        Say "Activation: $act" $(if ($act -like 'activated*') { 'Green' } else { 'Yellow' })
        if ($act -notlike 'activated*') { Say "Not activated: it runs until $((Get-Date).AddDays(10).ToString('yyyy-MM-dd')). After that, rebuild (one command) or activate it online." Yellow }
    }

    # A static address on the lab's own network, itself as DNS (it becomes the DNS server).
    $mac = (Get-VMNetworkAdapter -VMName $L.VmName | Where-Object SwitchName -eq $L.Switch).MacAddress
    Invoke-Guest -Credential $local -ArgumentList $mac, $L.IpAddress, $L.Prefix -ScriptBlock {
        param($mac, $ip, $prefix)
        $nic = Get-NetAdapter | Where-Object { ($_.MacAddress -replace '-', '') -eq $mac }
        if (-not $nic) { throw "No adapter with MAC $mac." }
        Rename-NetAdapter -InputObject $nic -NewName 'FileLab'
        Get-NetIPAddress -InterfaceAlias 'FileLab' -AddressFamily IPv4 -ErrorAction SilentlyContinue | Remove-NetIPAddress -Confirm:$false -ErrorAction SilentlyContinue
        Set-NetIPInterface -InterfaceAlias 'FileLab' -Dhcp Disabled
        New-NetIPAddress -InterfaceAlias 'FileLab' -IPAddress $ip -PrefixLength $prefix | Out-Null
        Set-DnsClientServerAddress -InterfaceAlias 'FileLab' -ServerAddresses '127.0.0.1'
    }
    Say "Network: $($L.IpAddress)/$($L.Prefix) on $($L.Switch)."
}

# --- Domain -------------------------------------------------------------------------------------------------------
if (Stage 'Domain') {
    Say "Stage Domain: promoting $($L.Hostname) to the first domain controller of $($L.Domain) ..." Cyan
    $local = Get-LabAdmin -Local
    $dsrm = Get-LabCredential 'dsrm'
    Invoke-Guest -Credential $local -ArgumentList $dsrm.GetNetworkCredential().Password, $L.Domain, $L.NetBios -ScriptBlock {
        param($dsrmPlain, $domain, $netbios)
        $r = Install-WindowsFeature AD-Domain-Services, DNS, FS-FileServer -IncludeManagementTools
        if (-not $r.Success) { throw "Install-WindowsFeature failed: $($r.ExitCode)" }
        Import-Module ADDSDeployment
        $res = Install-ADDSForest -DomainName $domain -DomainNetbiosName $netbios -InstallDns -NoRebootOnCompletion -Force `
            -SafeModeAdministratorPassword (ConvertTo-SecureString $dsrmPlain -AsPlainText -Force) -WarningAction SilentlyContinue
        if ($res.Status -ne 'Success') { throw "Install-ADDSForest: $($res.Status) $($res.Message)" }
        shutdown.exe /r /t 3 /c 'fileask lab: promoted to domain controller' | Out-Null
    }
    Say 'Promoted; restarting ...'
    Start-Sleep -Seconds 30
    Wait-Domain -Minutes 25
    Invoke-Guest -ScriptBlock { Set-ADUser -Identity Administrator -PasswordNeverExpires $true }
    Say "Domain $($L.Domain) is up." Green

    # DHCP for this PC: one address, no gateway, no DNS server, so the PC's internet and name lookups stay as they
    # are. That way this PC needs no admin rights to join the lab network: it just asks for an address.
    Say "DHCP: one address ($($L.HostIp)) for this PC on the lab network ..."
    Invoke-Guest -ArgumentList $L.HostIp, $L.IpAddress, "$($L.Hostname).$($L.Domain)" -ScriptBlock {
        param($hostIp, $dcIp, $fqdn)
        $r = Install-WindowsFeature DHCP -IncludeManagementTools
        if (-not $r.Success) { throw "Install-WindowsFeature DHCP failed: $($r.ExitCode)" }
        try { Add-DhcpServerSecurityGroup } catch { }
        Add-DhcpServerInDC -DnsName $fqdn -IPAddress $dcIp
        Set-ItemProperty 'HKLM:\SOFTWARE\Microsoft\ServerManager\Roles\12' -Name ConfigurationState -Value 2 -ErrorAction SilentlyContinue
        $scope = $hostIp -replace '\.\d+$', '.0'
        if (-not (Get-DhcpServerv4Scope -ScopeId $scope -ErrorAction SilentlyContinue)) {
            Add-DhcpServerv4Scope -Name 'FileLab: the Hyper-V host' -StartRange $hostIp -EndRange $hostIp -SubnetMask 255.255.255.0 `
                -LeaseDuration (New-TimeSpan -Days 30) -State Active -Description 'One address, for the PC that runs the lab'
        }
        Restart-Service DHCPServer
    }
}

# --- Company and Documents ----------------------------------------------------------------------------------------
if ((Stage 'Company') -or (Stage 'Documents')) {
    $s = New-PSSession -VMName $L.VmName -Credential (Get-LabAdmin)
    try {
        Invoke-Command -Session $s -ArgumentList $L.GuestDir -ScriptBlock {
            param($d) Remove-Item $d -Recurse -Force -ErrorAction SilentlyContinue; New-Item -ItemType Directory -Path $d | Out-Null
        }
        Copy-Item -LiteralPath (Join-Path $labDir 'company.json') -Destination $L.GuestDir -ToSession $s
        Copy-Item -Path (Join-Path $labDir 'guest\*') -Destination $L.GuestDir -ToSession $s -Recurse
        if (Stage 'Company') {
            Say 'Stage Company: OUs, people, groups, shares, permissions, traps ...' Cyan
            $people = @(Get-LabPeople | ForEach-Object { [pscustomobject]@{ Sam = ($_.UserName -split '\\')[-1]; Password = $_.GetNetworkCredential().Password } })
            $out = Invoke-Command -Session $s -ArgumentList $L.GuestDir, $people -ScriptBlock {
                param($d, $people) & (Join-Path $d 'Set-Company.ps1') -Design (Join-Path $d 'company.json') -People $people
            }
            $out | ForEach-Object { Say "  $_" }
        }
        if (Stage 'Documents') {
            Say 'Stage Documents: copying the documents into the shares ...' Cyan
            $zip = Join-Path $L.CacheRoot 'corpus.zip'
            if (-not (Test-Path -LiteralPath $zip)) { throw "No $zip. Run the Corpus stage first." }
            Copy-Item -LiteralPath $zip -Destination $L.GuestDir -ToSession $s
            Copy-Item -LiteralPath (Join-Path $labDir 'manifest\files.csv') -Destination $L.GuestDir -ToSession $s
            $out = Invoke-Command -Session $s -ArgumentList $L.GuestDir -ScriptBlock {
                param($d) & (Join-Path $d 'Add-Documents.ps1') -Design (Join-Path $d 'company.json') -Zip (Join-Path $d 'corpus.zip') -Manifest (Join-Path $d 'files.csv')
            }
            $out | ForEach-Object { Say "  $_" }
        }
        Invoke-Command -Session $s -ArgumentList $L.GuestDir -ScriptBlock { param($d) Remove-Item (Join-Path $d 'corpus.zip') -Force -ErrorAction SilentlyContinue }
    } finally { Remove-PSSession $s }
}

# --- Checkpoint ---------------------------------------------------------------------------------------------------
if (Stage 'Checkpoint') {
    Say "Stage Checkpoint: shutting down and saving '$($L.Checkpoint)' ..." Cyan
    Stop-LabVm
    Get-VMDvdDrive -VMName $L.VmName | Set-VMDvdDrive -Path $null
    Get-VMSnapshot -VMName $L.VmName -ErrorAction SilentlyContinue | Remove-VMSnapshot
    Checkpoint-VM -Name $L.VmName -SnapshotName $L.Checkpoint
    Say ("Lab ready in {0} min: {1} is off, checkpoint '{2}'. Test it: .\Test-Access.ps1" -f [int]((Get-Date) - $t0).TotalMinutes, $L.VmName, $L.Checkpoint) Green
    $ip = Get-HostLabAddress
    if ($ip) { Say "This PC is $ip on the lab network; the shares are at \\$($L.IpAddress) (\\$($L.Hostname)) while the VM runs." }
    else { Say "This PC gets $($L.HostIp) on the lab network within about 5 minutes of the VM starting; the shares are at \\$($L.IpAddress)." }
}
