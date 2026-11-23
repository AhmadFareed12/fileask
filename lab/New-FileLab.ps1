<#
.SYNOPSIS
    Builds the fileask test company in one command: two Windows Server 2025 VMs from the ISO, unattended. DC1 is the
    domain controller of contoso.test (and the lab network's DHCP server); FS1 is a member file server holding the
    shares, permissions, traps and documents. Each gets a checkpoint "ready", and both are left switched off.

.DESCRIPTION
    Needs Hyper-V Administrators membership only (no admin rights on the host): Windows Setup applies the Server Core
    image from install.wim to each VM's disk, driven by an answer file on a second virtual DVD.

    Stages, in order (-From and -To pick a range; the default is everything):
      Corpus      builds the documents on the host (downloads cached under G:\Lab\cache\fileask) and the manifest
      Windows     deletes the old VMs, installs Windows Server on both from the ISO, activates the evaluations if it can
      Domain      promotes DC1 to the first domain controller of contoso.test, joins FS1 to the domain
      Company     on DC1: OUs, people, AGDLP groups. On FS1: folders, NTFS and share permissions, access-based enumeration
      Documents   copies the documents into FS1's shares and sets the per-file permissions
      Checkpoint  shuts both down and takes the checkpoint "ready" on each

    Running it again rebuilds from scratch. -Reset puts both back at "ready" instead.
    Passwords are random, made at build time, and kept only in DPAPI files under C:\Lab\vm\.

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
$t0 = Get-Date

if ($Reset) {
    Restore-Lab
    Say "Both VMs are back at '$($L.Checkpoint)' (switched off)." Green
    return
}

$stages = 'Corpus', 'Windows', 'Domain', 'Company', 'Documents', 'Checkpoint'
$run = $stages[([array]::IndexOf($stages, $From))..([array]::IndexOf($stages, $To))]
function Stage([string]$Name) { $script:run -contains $Name }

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
function New-AnswerIso([string]$Role, [string]$AdminPlain, [int]$Index) {
    $spec = Get-LabVmSpec $Role
    $vmDir = Join-Path $L.VmRoot $spec.Name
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
        <InstallFrom><MetaData wcm:action="add"><Key>/IMAGE/INDEX</Key><Value>$Index</Value></MetaData></InstallFrom>
        <InstallTo><DiskID>0</DiskID><PartitionID>3</PartitionID></InstallTo>
      </OSImage></ImageInstall>
      <UserData><AcceptEula>true</AcceptEula><FullName>Contoso IT</FullName><Organization>Contoso Ltd</Organization></UserData>
    </component>
  </settings>
  <settings pass="specialize">
    <component name="Microsoft-Windows-Shell-Setup" $comp>
      <ComputerName>$($spec.Hostname)</ComputerName><TimeZone>Israel Standard Time</TimeZone>
      <RegisteredOrganization>Contoso Ltd</RegisteredOrganization><RegisteredOwner>Contoso IT</RegisteredOwner>
    </component>
  </settings>
  <settings pass="oobeSystem">
    <component name="Microsoft-Windows-International-Core" $comp>
      <InputLocale>en-US</InputLocale><SystemLocale>en-US</SystemLocale><UILanguage>en-US</UILanguage><UserLocale>en-US</UserLocale>
    </component>
    <component name="Microsoft-Windows-Shell-Setup" $comp>
      <OOBE><HideEULAPage>true</HideEULAPage></OOBE>
      <UserAccounts><AdministratorPassword><Value>$AdminPlain</Value><PlainText>true</PlainText></AdministratorPassword></UserAccounts>
    </component>
  </settings>
</unattend>
"@
    $answerDir = Join-Path $vmDir 'answer'
    New-Item -ItemType Directory -Path $answerDir -Force | Out-Null
    [IO.File]::WriteAllText((Join-Path $answerDir 'autounattend.xml'), $xml, (New-Object Text.UTF8Encoding($false)))
    $iso = Join-Path $vmDir 'answer.iso'
    New-IsoFromFolder -Folder $answerDir -Path $iso -Label 'ANSWER'
    Remove-Item -LiteralPath $answerDir -Recurse -Force
    $iso
}

if (Stage 'Windows') {
    Say 'Stage Windows: checking the ISO ...' Cyan
    $iso = Get-Item -LiteralPath $L.IsoPath
    if ($L.IsoBytes -and $iso.Length -ne $L.IsoBytes) { throw "$($L.IsoPath) is $($iso.Length) bytes, expected $($L.IsoBytes)." }
    $hash = (Get-FileHash -LiteralPath $L.IsoPath -Algorithm SHA256).Hash
    if ($L.IsoSha256 -and $hash -ne $L.IsoSha256) { throw "$($L.IsoPath) has SHA-256 $hash, expected $($L.IsoSha256)." }
    $mount = Mount-DiskImage -ImagePath $L.IsoPath -PassThru
    try {
        $drive = ($mount | Get-Volume).DriveLetter
        $image = Get-WimImages "$($drive):\sources\install.wim" | Where-Object { $_.EditionId -eq $L.Edition -and $_.InstallationType -eq 'Server Core' } | Select-Object -First 1
    } finally { Dismount-DiskImage -ImagePath $L.IsoPath | Out-Null }
    if (-not $image) { throw "No $($L.Edition) Server Core image in the ISO." }
    Say "ISO verified (SHA-256 matches). Installing image $($image.Index): $($image.Name), build $($image.Build)."

    # The old VMs go, with their checkpoints and disks.
    foreach ($r in 'FS', 'DC') {
        $spec = Get-LabVmSpec $r
        $vm = Get-LabVm $r
        if ($vm) { Assert-OurVm $vm; Say "Deleting the old $($spec.Name) ..."; Stop-LabVm $r -TurnOff; Remove-VM -Name $spec.Name -Force }
        $dir = Join-Path $L.VmRoot $spec.Name
        if (Test-Path -LiteralPath $dir) {
            if ($dir -notlike (Join-Path $L.VmRoot 'filelab-*')) { throw "Refusing to delete $dir." }
            for ($i = 1; ; $i++) {   # Hyper-V can hold the old disk for a few seconds after the VM is removed
                try { Remove-Item -LiteralPath $dir -Recurse -Force -ErrorAction Stop; break }
                catch { if ($i -ge 6) { throw }; Start-Sleep -Seconds 5 }
            }
        }
        New-Item -ItemType Directory -Path $dir -Force | Out-Null
    }
    # The lab's own network, shared with this PC (an internal switch) so the tool here can reach the shares.
    # Nothing routes between it and the internet or the home network.
    $sw = Get-VMSwitch -Name $L.Switch -ErrorAction SilentlyContinue
    if (-not $sw) { New-VMSwitch -Name $L.Switch -SwitchType Internal -Notes "fileask lab: DC1, FS1 and this PC, 10.21.0.0/24" | Out-Null }
    elseif ($sw.SwitchType -ne 'Internal') { Set-VMSwitch -Name $L.Switch -SwitchType Internal }

    # Fresh passwords, DPAPI only. Each administrator's travels once in plain text, inside its answer ISO, deleted after setup.
    $plain = @{ DC = New-LabPassword; FS = New-LabPassword }
    Save-LabCredential 'admin' (New-Object PSCredential("$($L.NetBios)\Administrator", (ConvertTo-SecureString $plain.DC -AsPlainText -Force)))
    Save-LabCredential 'fs-local' (New-Object PSCredential('Administrator', (ConvertTo-SecureString $plain.FS -AsPlainText -Force)))
    Save-LabCredential 'dsrm' (New-LabCredential 'DSRM')
    $company = Get-Content -LiteralPath (Join-Path $labDir 'company.json') -Raw -Encoding UTF8 | ConvertFrom-Json
    Save-LabCredential 'people' @($company.people | ForEach-Object { New-LabCredential "$($L.NetBios)\$($_.sam)" })

    # Both VMs: generation 2, Secure Boot, dynamic memory and disk, on the lab switch. They install side by side.
    $answer = @{}
    foreach ($r in 'DC', 'FS') {
        $spec = Get-LabVmSpec $r
        $vmDir = Join-Path $L.VmRoot $spec.Name
        $answer[$r] = New-AnswerIso -Role $r -AdminPlain $plain[$r] -Index $image.Index
        New-VM -Name $spec.Name -Generation 2 -MemoryStartupBytes 2GB -NewVHDPath (Join-Path $vmDir "$($spec.Name).vhdx") -NewVHDSizeBytes 127GB -Path $L.VmRoot -SwitchName $L.Switch | Out-Null
        Set-VM -Name $spec.Name -AutomaticCheckpointsEnabled $false -CheckpointType Standard -AutomaticStartAction Nothing -AutomaticStopAction ShutDown `
            -Notes "$($L.Marker): Contoso test company, $($spec.Hostname) ($($spec.Role)), $($spec.Ip). Built $(Get-Date -Format 'yyyy-MM-dd HH:mm') by $(Join-Path $PSScriptRoot 'New-FileLab.ps1'). Passwords: DPAPI files in $($L.SecretRoot)."
        Set-VMMemory -VMName $spec.Name -DynamicMemoryEnabled $true -MinimumBytes 1GB -StartupBytes 2GB -MaximumBytes $spec.MemMax
        Set-VMProcessor -VMName $spec.Name -Count $spec.Cpu
        Set-VMFirmware -VMName $spec.Name -EnableSecureBoot On -SecureBootTemplate MicrosoftWindows
        $dvd = Add-VMDvdDrive -VMName $spec.Name -Path $L.IsoPath -Passthru
        Add-VMDvdDrive -VMName $spec.Name -Path $answer[$r] | Out-Null
        Set-VMFirmware -VMName $spec.Name -FirstBootDevice $dvd
        Start-VM -Name $spec.Name
        Send-BootKeys -Role $r
        Say "$($spec.Name) ($($spec.Hostname)): $($spec.Cpu) vCPU, 1-$($spec.MemMax / 1GB) GB, Windows Setup running."
    }
    $plain = $null
    foreach ($r in 'DC', 'FS') {
        $spec = Get-LabVmSpec $r
        $local = Get-LabAdmin -Local -Role $r
        try {
            Wait-Guest -Role $r -Credential $local -Minutes 25 -What 'Windows Setup to finish' -Ready {
                $s = Get-ItemProperty 'HKLM:\SYSTEM\Setup'
                ($s.SystemSetupInProgress -eq 0) -and ($s.OOBEInProgress -eq 0)
            }
        } catch { $shot = Save-LabScreen -Role $r -Name 'setup-timeout'; if ($shot) { Say "Screen: $shot" Yellow }; throw }
        Get-VMDvdDrive -VMName $spec.Name | Set-VMDvdDrive -Path $null
        Remove-Item -LiteralPath $answer[$r] -Force
        $info = Invoke-Guest -Role $r -Credential $local -ScriptBlock {
            New-Item 'HKLM:\SOFTWARE\Policies\Microsoft\Windows\WindowsUpdate\AU' -Force | Out-Null   # an offline lab
            Set-ItemProperty 'HKLM:\SOFTWARE\Policies\Microsoft\Windows\WindowsUpdate\AU' -Name NoAutoUpdate -Value 1 -Type DWord
            Remove-Item C:\Windows\Panther\unattend.xml, C:\Windows\Panther\autounattend.xml -Force -ErrorAction SilentlyContinue
            $cv = Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion'
            "{0}.{1} {2} ({3})" -f $cv.CurrentBuild, $cv.UBR, $cv.EditionID, $cv.InstallationType
        }
        Say "$($spec.Hostname) is installed: $info, $([int]((Get-Date) - $t0).TotalMinutes) min so far."

        # The evaluation must be activated within 10 days. Best effort, through the Default Switch, then unplugged.
        if (-not $NoActivate -and (Get-VMSwitch -Name 'Default Switch' -ErrorAction SilentlyContinue)) {
            Add-VMNetworkAdapter -VMName $spec.Name -SwitchName 'Default Switch' -Name 'Activation'
            try {
                $act = Invoke-Guest -Role $r -Credential $local -ScriptBlock {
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
            Get-VMNetworkAdapter -VMName $spec.Name -Name 'Activation' | Remove-VMNetworkAdapter
            Say "  activation: $act" $(if ($act -like 'activated*') { 'Green' } else { 'Yellow' })
        }

        # A static address on the lab network. DC1 is its own DNS server; FS1 uses DC1.
        $mac = (Get-VMNetworkAdapter -VMName $spec.Name | Where-Object SwitchName -eq $L.Switch).MacAddress
        $dns = if ($r -eq 'DC') { '127.0.0.1' } else { $L.Vms.DC.Ip }
        Invoke-Guest -Role $r -Credential $local -ArgumentList $mac, $spec.Ip, $L.Prefix, $dns -ScriptBlock {
            param($mac, $ip, $prefix, $dns)
            $nic = Get-NetAdapter | Where-Object { ($_.MacAddress -replace '-', '') -eq $mac }
            if (-not $nic) { throw "No adapter with MAC $mac." }
            Rename-NetAdapter -InputObject $nic -NewName 'FileLab'
            Get-NetIPAddress -InterfaceAlias 'FileLab' -AddressFamily IPv4 -ErrorAction SilentlyContinue | Remove-NetIPAddress -Confirm:$false -ErrorAction SilentlyContinue
            Set-NetIPInterface -InterfaceAlias 'FileLab' -Dhcp Disabled
            New-NetIPAddress -InterfaceAlias 'FileLab' -IPAddress $ip -PrefixLength $prefix | Out-Null
            Set-DnsClientServerAddress -InterfaceAlias 'FileLab' -ServerAddresses $dns
        }
        Say "  network: $($spec.Ip)/$($L.Prefix), DNS $dns."
    }
}

# --- Domain -------------------------------------------------------------------------------------------------------
if (Stage 'Domain') {
    Say "Stage Domain: promoting DC1 to the first domain controller of $($L.Domain) ..." Cyan
    $dsrm = Get-LabCredential 'dsrm'
    Invoke-Guest -Role DC -Credential (Get-LabAdmin -Local -Role DC) -ArgumentList $dsrm.GetNetworkCredential().Password, $L.Domain, $L.NetBios -ScriptBlock {
        param($dsrmPlain, $domain, $netbios)
        $r = Install-WindowsFeature AD-Domain-Services, DNS -IncludeManagementTools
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
    Invoke-Guest -Role DC -ScriptBlock { Set-ADUser -Identity Administrator -PasswordNeverExpires $true }
    Say "Domain $($L.Domain) is up." Green

    # DHCP for this PC: one address, no gateway, no DNS server, so the PC's internet and name lookups stay as they
    # are. That way this PC needs no admin rights to join the lab network: it just asks for an address.
    Say "DHCP on DC1: one address ($($L.HostIp)) for this PC ..."
    Invoke-Guest -Role DC -ArgumentList $L.HostIp, $L.Vms.DC.Ip, "$($L.Vms.DC.Hostname).$($L.Domain)" -ScriptBlock {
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

    Say 'FS1: file server role, joining the domain ...'
    $admin = Get-LabAdmin
    Invoke-Guest -Role FS -Credential (Get-LabAdmin -Local -Role FS) -ArgumentList $L.Domain, $admin.UserName, $admin.GetNetworkCredential().Password -ScriptBlock {
        param($domain, $user, $pw)
        $r = Install-WindowsFeature FS-FileServer
        if (-not $r.Success) { throw "Install-WindowsFeature FS-FileServer failed: $($r.ExitCode)" }
        Add-Computer -DomainName $domain -Credential (New-Object PSCredential($user, (ConvertTo-SecureString $pw -AsPlainText -Force))) -Force -WarningAction SilentlyContinue
        # A lab that is reverted to checkpoints: keep the machine password fixed, so DC1 and FS1 can never drift apart.
        Set-ItemProperty 'HKLM:\SYSTEM\CurrentControlSet\Services\Netlogon\Parameters' -Name DisablePasswordChange -Value 1 -Type DWord
        shutdown.exe /r /t 3 /c 'fileask lab: joined the domain' | Out-Null
    }
    Start-Sleep -Seconds 30
    Wait-FileServer -Minutes 15
    Say "FS1 is a member of $($L.Domain)." Green
}

# --- Company and Documents ----------------------------------------------------------------------------------------
function Copy-GuestFiles($Session) {
    Invoke-Command -Session $Session -ArgumentList $L.GuestDir -ScriptBlock {
        param($d) Remove-Item $d -Recurse -Force -ErrorAction SilentlyContinue; New-Item -ItemType Directory -Path $d | Out-Null
    }
    Copy-Item -LiteralPath (Join-Path $labDir 'company.json') -Destination $L.GuestDir -ToSession $Session
    Copy-Item -Path (Join-Path $labDir 'guest\*') -Destination $L.GuestDir -ToSession $Session -Recurse
}
if (Stage 'Company') {
    Say 'Stage Company: OUs, people and groups on DC1 ...' Cyan
    $people = @(Get-LabPeople | ForEach-Object { [pscustomobject]@{ Sam = ($_.UserName -split '\\')[-1]; Password = $_.GetNetworkCredential().Password } })
    $s = New-PSSession -VMName $L.Vms.DC.Name -Credential (Get-LabAdmin)
    try {
        Copy-GuestFiles $s
        Invoke-Command -Session $s -ArgumentList $L.GuestDir, $people -ScriptBlock {
            param($d, $people) & (Join-Path $d 'Set-Company.ps1') -Part Directory -Design (Join-Path $d 'company.json') -People $people
        } | ForEach-Object { Say "  $_" }
    } finally { Remove-PSSession $s }
    Say 'Stage Company: folders, permissions and shares on FS1 ...' Cyan
    $s = New-PSSession -VMName $L.Vms.FS.Name -Credential (Get-LabAdmin)
    try {
        Copy-GuestFiles $s
        Invoke-Command -Session $s -ArgumentList $L.GuestDir -ScriptBlock {
            param($d) & (Join-Path $d 'Set-Company.ps1') -Part Files -Design (Join-Path $d 'company.json')
        } | ForEach-Object { Say "  $_" }
    } finally { Remove-PSSession $s }
}
if (Stage 'Documents') {
    Say 'Stage Documents: copying the documents into the shares on FS1 ...' Cyan
    $zip = Join-Path $L.CacheRoot 'corpus.zip'
    if (-not (Test-Path -LiteralPath $zip)) { throw "No $zip. Run the Corpus stage first." }
    if ($From -eq 'Documents') { Restore-Lab; Start-Lab }        # a documents refresh: from 'ready', both running
    $s = New-PSSession -VMName $L.Vms.FS.Name -Credential (Get-LabAdmin)
    try {
        Copy-GuestFiles $s
        Copy-Item -LiteralPath $zip -Destination $L.GuestDir -ToSession $s
        Copy-Item -LiteralPath (Join-Path $labDir 'manifest\files.csv') -Destination $L.GuestDir -ToSession $s
        Invoke-Command -Session $s -ArgumentList $L.GuestDir -ScriptBlock {
            param($d)
            & (Join-Path $d 'Add-Documents.ps1') -Design (Join-Path $d 'company.json') -Zip (Join-Path $d 'corpus.zip') -Manifest (Join-Path $d 'files.csv')
            Remove-Item (Join-Path $d 'corpus.zip') -Force -ErrorAction SilentlyContinue
        } | ForEach-Object { Say "  $_" }
    } finally { Remove-PSSession $s }
}

# --- Checkpoint ---------------------------------------------------------------------------------------------------
if (Stage 'Checkpoint') {
    Say "Stage Checkpoint: shutting down and saving '$($L.Checkpoint)' ..." Cyan
    Stop-Lab
    foreach ($r in 'DC', 'FS') {
        $name = $L.Vms[$r].Name
        Get-VMDvdDrive -VMName $name | Set-VMDvdDrive -Path $null
        Get-VMSnapshot -VMName $name -ErrorAction SilentlyContinue | Remove-VMSnapshot
        Checkpoint-VM -Name $name -SnapshotName $L.Checkpoint
    }
    Say ("Lab ready in {0} min: DC1 and FS1 are off, checkpoint '{1}' on each. Test it: .\Test-Access.ps1" -f [int]((Get-Date) - $t0).TotalMinutes, $L.Checkpoint) Green
    $ip = Get-HostLabAddress
    if ($ip) { Say "This PC is $ip on the lab network; the shares are at \\$($L.Vms.FS.Ip) (\\FS1) while the VMs run." }
    else { Say "This PC gets $($L.HostIp) on the lab network within about 5 minutes of DC1 starting; the shares are at \\$($L.Vms.FS.Ip)." }
}
