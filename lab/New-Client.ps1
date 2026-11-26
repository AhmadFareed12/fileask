<#
.SYNOPSIS
    Builds an employee's PC for the endpoint test (CLIENT1, or CLIENT2 and CLIENT3 with -Role CL2 or CL3): Windows Server 2025 with the Desktop Experience (the same
    ISO and edition as the lab), 2 vCPU, 1-4 GB, 10.21.0.12 on the lab switch, a member of contoso.test. Domain users
    sign in at its console (VMConnect) and open "Ask Contoso" from the desktop. Ends at CLIENT1's own checkpoint "ready",
    switched off.

.DESCRIPTION
    Needs Hyper-V Administrators only, like New-FileLab.ps1, and the two-VM lab built (DC1 and FS1 at "ready").
    The two-VM lab is left alone: Start-Lab, Stop-Lab and Restore-Lab never start CLIENT1, and DC1's and FS1's
    checkpoints are never touched.

    CLIENT1 joins the domain without a domain password ever reaching it: an unsecured join to a computer account
    pre-created on DC1 with a one-time password (kept only in a DPAPI file under C:\Lab\vm\filelab-cl1). Automatic
    machine password changes are off, as on FS1.

    DC1's checkpoint predates CLIENT1, so every Restore-Lab forgets CLIENT1's account. Start-Client re-creates it, boots
    CLIENT1 and repairs the trust with the domain administrator's credential (Test-ComputerSecureChannel -Repair: a new
    machine password on both sides, no reboot), then proves a domain sign-in works. DC1's checkpoint is never touched.

    Stages (-From and -To pick a range):
      Windows     deletes an old CLIENT1, installs Windows Server 2025 Datacenter (Desktop Experience) from the ISO
      Domain      starts DC1 if needed, pre-creates CLIENT1's account, joins CLIENT1 to contoso.test
      Setup       Edge without its first-run screens, the "Ask Contoso" shortcut on every desktop, a sign-in screen that
                  always asks for a user name, Server Manager off at sign-in; checks that domain users may sign in here
      Checkpoint  shuts CLIENT1 down and takes its checkpoint "ready"; puts DC1 back at "ready" if this script started it

.EXAMPLE
    .\New-Client.ps1            # build (or rebuild) CLIENT1
    .\New-Client.ps1 -Role CL2  # CLIENT2 (10.21.0.13); CL3 is CLIENT3 (10.21.0.14): three PCs for the demo
    .\New-Client.ps1 -Reset     # CLIENT1 back to its checkpoint "ready"
#>
[CmdletBinding()]
param(
    [ValidateSet('CL', 'CL2', 'CL3')][string]$Role = 'CL',
    [switch]$Reset,
    [ValidateSet('Windows', 'Domain', 'Setup', 'Checkpoint')][string]$From = 'Windows',
    [ValidateSet('Windows', 'Domain', 'Setup', 'Checkpoint')][string]$To = 'Checkpoint',
    [int]$AgentPort = 8080,
    [switch]$NoActivate
)
$ErrorActionPreference = 'Stop'
Import-Module (Join-Path $PSScriptRoot 'lib\FileLab.psm1') -Force -DisableNameChecking
$L = Get-LabConfig
$spec = Get-LabVmSpec $Role
$ck = $Role.ToLower()                 # its DPAPI files: <ck>-local, <ck>-machine
$t0 = Get-Date

if ($Reset) { Restore-Client -Role $Role; Say "$($spec.Hostname) is back at '$($L.Checkpoint)' (switched off)." Green; return }

$stages = 'Windows', 'Domain', 'Setup', 'Checkpoint'
$run = $stages[([array]::IndexOf($stages, $From))..([array]::IndexOf($stages, $To))]
function Stage([string]$Name) { $script:run -contains $Name }

$me = [Security.Principal.WindowsIdentity]::GetCurrent()
if (-not (New-Object Security.Principal.WindowsPrincipal($me)).IsInRole([Security.Principal.SecurityIdentifier]'S-1-5-32-578')) {
    throw "$($me.Name) is not in Hyper-V Administrators."
}
foreach ($r in 'DC', 'FS') { if (-not (Get-LabVm $r)) { throw "No $($L.Vms[$r].Name): build the lab first (New-FileLab.ps1)." } }
$startedDc = $false

# --- Windows ------------------------------------------------------------------------------------------------------
function New-ClientAnswerIso([string]$AdminPlain, [int]$Index) {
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
      <OOBE><HideEULAPage>true</HideEULAPage><HideLocalAccountScreen>true</HideLocalAccountScreen><HideOnlineAccountScreens>true</HideOnlineAccountScreens><HideWirelessSetupInOOBE>true</HideWirelessSetupInOOBE><ProtectYourPC>3</ProtectYourPC></OOBE>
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
        # The same edition as the lab, but InstallationType 'Server' (the Desktop Experience), not 'Server Core'.
        $image = Get-WimImages "$($drive):\sources\install.wim" | Where-Object { $_.EditionId -eq $L.Edition -and $_.InstallationType -eq 'Server' } | Select-Object -First 1
    } finally { Dismount-DiskImage -ImagePath $L.IsoPath | Out-Null }
    if (-not $image) { throw "No $($L.Edition) Desktop Experience image in the ISO." }
    Say "ISO verified. Installing image $($image.Index): $($image.Name), build $($image.Build)."

    $vm = Get-LabVm $Role
    if ($vm) { Assert-OurVm $vm; Say "Deleting the old $($spec.Name) ..."; Stop-LabVm $Role -TurnOff; Remove-VM -Name $spec.Name -Force }
    $dir = Join-Path $L.VmRoot $spec.Name
    if (Test-Path -LiteralPath $dir) {
        if ($dir -ne (Join-Path $L.VmRoot $spec.Name) -or $spec.Name -notlike 'filelab-cl*') { throw "Refusing to delete $dir." }
        for ($i = 1; ; $i++) {
            try { Remove-Item -LiteralPath $dir -Recurse -Force -ErrorAction Stop; break }
            catch { if ($i -ge 6) { throw }; Start-Sleep -Seconds 5 }
        }
    }
    New-Item -ItemType Directory -Path $dir -Force | Out-Null

    # Fresh passwords, DPAPI only: the PC's local Administrator, and its machine account's fixed password.
    $plain = New-LabPassword
    Save-LabCredential "$ck-local" (New-Object PSCredential('Administrator', (ConvertTo-SecureString $plain -AsPlainText -Force)))
    Save-LabCredential "$ck-machine" (New-Object PSCredential("$($spec.Hostname)$", (ConvertTo-SecureString (New-LabPassword 32) -AsPlainText -Force)))

    $answer = New-ClientAnswerIso -AdminPlain $plain -Index $image.Index
    $plain = $null
    New-VM -Name $spec.Name -Generation 2 -MemoryStartupBytes 2GB -NewVHDPath (Join-Path $dir "$($spec.Name).vhdx") -NewVHDSizeBytes 127GB -Path $L.VmRoot -SwitchName $L.Switch | Out-Null
    Set-VM -Name $spec.Name -AutomaticCheckpointsEnabled $false -CheckpointType Standard -AutomaticStartAction Nothing -AutomaticStopAction ShutDown `
        -Notes "$($L.Marker): Contoso test company, $($spec.Hostname) ($($spec.Role)), $($spec.Ip). Built $(Get-Date -Format 'yyyy-MM-dd HH:mm') by $(Join-Path $PSScriptRoot 'New-Client.ps1'). Passwords: DPAPI files in $($L.SecretRoot)."
    Set-VMMemory -VMName $spec.Name -DynamicMemoryEnabled $true -MinimumBytes 1GB -StartupBytes 2GB -MaximumBytes $spec.MemMax
    Set-VMProcessor -VMName $spec.Name -Count $spec.Cpu
    Set-VMFirmware -VMName $spec.Name -EnableSecureBoot On -SecureBootTemplate MicrosoftWindows
    Set-VMVideo -VMName $spec.Name -ResolutionType Single -HorizontalResolution 1600 -VerticalResolution 900   # for VMConnect and the screenshots
    $dvd = Add-VMDvdDrive -VMName $spec.Name -Path $L.IsoPath -Passthru
    Add-VMDvdDrive -VMName $spec.Name -Path $answer | Out-Null
    Set-VMFirmware -VMName $spec.Name -FirstBootDevice $dvd
    Start-VM -Name $spec.Name
    Send-BootKeys -Role $Role
    Say "$($spec.Name) ($($spec.Hostname)): $($spec.Cpu) vCPU, 1-$($spec.MemMax / 1GB) GB, Windows Setup running."

    $local = Get-LabAdmin -Local -Role $Role
    try {
        Wait-Guest -Role $Role -Credential $local -Minutes 40 -What 'Windows Setup to finish' -Ready {
            $s = Get-ItemProperty 'HKLM:\SYSTEM\Setup'
            ($s.SystemSetupInProgress -eq 0) -and ($s.OOBEInProgress -eq 0)
        }
    } catch { $shot = Save-LabScreen -Role $Role -Name 'client-setup-timeout'; if ($shot) { Say "Screen: $shot" Yellow }; throw }
    Get-VMDvdDrive -VMName $spec.Name | Set-VMDvdDrive -Path $null
    Remove-Item -LiteralPath $answer -Force
    $info = Invoke-Guest -Role $Role -Credential $local -ScriptBlock {
        New-Item 'HKLM:\SOFTWARE\Policies\Microsoft\Windows\WindowsUpdate\AU' -Force | Out-Null   # an offline lab
        Set-ItemProperty 'HKLM:\SOFTWARE\Policies\Microsoft\Windows\WindowsUpdate\AU' -Name NoAutoUpdate -Value 1 -Type DWord
        Remove-Item C:\Windows\Panther\unattend.xml, C:\Windows\Panther\autounattend.xml -Force -ErrorAction SilentlyContinue
        $cv = Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion'
        "{0}.{1} {2} ({3})" -f $cv.CurrentBuild, $cv.UBR, $cv.EditionID, $cv.InstallationType
    }
    Say "$($spec.Hostname) is installed: $info, $([int]((Get-Date) - $t0).TotalMinutes) min so far."

    if (-not $NoActivate -and (Get-VMSwitch -Name 'Default Switch' -ErrorAction SilentlyContinue)) {
        Add-VMNetworkAdapter -VMName $spec.Name -SwitchName 'Default Switch' -Name 'Activation'
        try {
            $act = Invoke-Guest -Role $Role -Credential $local -ScriptBlock {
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

    $mac = (Get-VMNetworkAdapter -VMName $spec.Name | Where-Object SwitchName -eq $L.Switch).MacAddress
    Invoke-Guest -Role $Role -Credential $local -ArgumentList $mac, $spec.Ip, $L.Prefix, $L.Vms.DC.Ip -ScriptBlock {
        param($mac, $ip, $prefix, $dns)
        $nic = Get-NetAdapter | Where-Object { ($_.MacAddress -replace '-', '') -eq $mac }
        if (-not $nic) { throw "No adapter with MAC $mac." }
        Rename-NetAdapter -InputObject $nic -NewName 'FileLab'
        Get-NetIPAddress -InterfaceAlias 'FileLab' -AddressFamily IPv4 -ErrorAction SilentlyContinue | Remove-NetIPAddress -Confirm:$false -ErrorAction SilentlyContinue
        Set-NetIPInterface -InterfaceAlias 'FileLab' -Dhcp Disabled
        New-NetIPAddress -InterfaceAlias 'FileLab' -IPAddress $ip -PrefixLength $prefix | Out-Null
        Set-DnsClientServerAddress -InterfaceAlias 'FileLab' -ServerAddresses $dns
    }
    Say "  network: $($spec.Ip)/$($L.Prefix), DNS $($L.Vms.DC.Ip)."
}

# --- Domain -------------------------------------------------------------------------------------------------------
if (Stage 'Domain') {
    Say "Stage Domain: joining $($spec.Hostname) to $($L.Domain) ..." Cyan
    $dc = Get-LabVm DC
    if ($dc.State -ne 'Running') { $script:startedDc = $true; Start-LabVm DC; Wait-Domain -Minutes 15 }
    Say "  $($spec.Hostname)'s computer account on DC1: $(Register-ClientAccount -Role $Role)"
    $m = Get-LabCredential "$ck-machine"
    Invoke-Guest -Role $Role -Credential (Get-LabAdmin -Local -Role $Role) -ArgumentList $L.Domain, $m.GetNetworkCredential().Password -ScriptBlock {
        param($domain, $pw)
        if ((Get-CimInstance Win32_ComputerSystem).PartOfDomain) { return }
        Add-Type -TypeDefinition @'
using System; using System.Runtime.InteropServices;
public static class FileLabJoin {
    [DllImport("netapi32.dll", CharSet = CharSet.Unicode)]
    public static extern int NetJoinDomain(string server, string domain, string ou, string account, string password, int options);
}
'@
        # NETSETUP_JOIN_DOMAIN | NETSETUP_JOIN_UNSECURE | NETSETUP_MACHINE_PWD_PASSED: join the pre-created account, and keep
        # the password given as the machine password. [NullString]::Value, not $null: PowerShell passes $null to a string
        # parameter as "", and an empty account name counts as "a user account was passed" (error 87).
        $none = [NullString]::Value
        $rc = [FileLabJoin]::NetJoinDomain($none, $domain, $none, $none, $pw, 0x1 -bor 0x40 -bor 0x80)
        if ($rc -ne 0) { throw "NetJoinDomain failed: $rc" }
        Set-ItemProperty 'HKLM:\SYSTEM\CurrentControlSet\Services\Netlogon\Parameters' -Name DisablePasswordChange -Value 1 -Type DWord
        shutdown.exe /r /t 3 /c 'fileask lab: joined the domain' | Out-Null
    }
    Start-Sleep -Seconds 30
    Wait-Client -Minutes 15 -Role $Role
    Say "$($spec.Hostname) is a member of $($L.Domain)." Green
}

# --- Setup --------------------------------------------------------------------------------------------------------
if (Stage 'Setup') {
    Say 'Stage Setup: Edge, the shortcut, the sign-in screen ...' Cyan
    if ((Get-LabVm $Role).State -ne 'Running') {
        if ((Get-LabVm DC).State -ne 'Running') { $script:startedDc = $true }
        Start-Client -Role $Role
    }
    $out = Invoke-Guest -Role $Role -Credential (Get-LabAdmin -Local -Role $Role) -ArgumentList $AgentPort -ScriptBlock {
        param($port)
        # Server Manager and its Windows Admin Center prompt stay closed at sign-in.
        Set-ItemProperty 'HKLM:\SOFTWARE\Microsoft\ServerManager' -Name DoNotOpenServerManagerAtLogon -Value 1 -Type DWord
        Set-ItemProperty 'HKLM:\SOFTWARE\Microsoft\ServerManager' -Name DoNotPopWACConsoleAtSMLaunch -Value 1 -Type DWord
        Get-ScheduledTask -TaskPath '\Microsoft\Windows\Server Manager\' -TaskName ServerManager -ErrorAction SilentlyContinue | Disable-ScheduledTask | Out-Null
        # The sign-in screen always asks for a user name (several people use this PC), no first sign-in animation.
        $sys = 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Policies\System'
        Set-ItemProperty $sys -Name DontDisplayLastUserName -Value 1 -Type DWord
        Set-ItemProperty $sys -Name EnableFirstLogonAnimation -Value 0 -Type DWord
        # Edge without its first-run screens and sign-in prompts (an offline PC).
        $edge = 'HKLM:\SOFTWARE\Policies\Microsoft\Edge'
        New-Item $edge -Force | Out-Null
        foreach ($kv in @{ HideFirstRunExperience = 1; AutoImportAtFirstRun = 4; BrowserSignin = 0; SyncDisabled = 1; DefaultBrowserSettingEnabled = 0;
                           ShowRecommendationsEnabled = 0; StartupBoostEnabled = 0; BackgroundModeEnabled = 0; PersonalizationReportingEnabled = 0;
                           UserFeedbackAllowed = 0; DiagnosticData = 0; PromotionalTabsEnabled = 0 }.GetEnumerator()) {
            Set-ItemProperty $edge -Name $kv.Key -Value $kv.Value -Type DWord
        }
        # Windows sign-in to the file agent, automatic: Edge's AuthServerAllowlist (what a GPO sets for Edge). Without it,
        # Edge asked for a password: on this PC fs1 maps to the Internet zone (the lab network is classified Public).
        Set-ItemProperty $edge -Name AuthServerAllowlist -Value 'fs1,fs1.contoso.test' -Type String
        # Windows' own HTTP stack (Explorer's search connector, lab\tools\Install-ClientApp.ps1) wants fs1 in the Local
        # intranet zone, and Windows Server's IE Enhanced Security Configuration overrides any zone list with "Internet".
        # A Windows 11 PC has no ESC; this PC stands in for one, so ESC goes off (Server Manager's switch does the same).
        foreach ($k in '{A509B1A7-37EF-4b3f-8CFC-4F3A74704073}', '{A509B1A8-37EF-4b3f-8CFC-4F3A74704073}') {
            Set-ItemProperty -Path "HKLM:\SOFTWARE\Microsoft\Active Setup\Installed Components\$k" -Name IsInstalled -Value 0 -Type DWord
        }
        & rundll32.exe iesetup.dll, IEHardenLMSettings
        $zone = 'HKLM:\SOFTWARE\Policies\Microsoft\Windows\CurrentVersion\Internet Settings'
        New-Item -Path "$zone\ZoneMapKey" -Force | Out-Null
        Set-ItemProperty -Path $zone -Name ListBox_Support_ZoneMapKey -Value 1 -Type DWord
        foreach ($site in 'http://fs1', 'http://fs1.contoso.test', 'fs1.contoso.test', '*.contoso.test') { Set-ItemProperty -Path "$zone\ZoneMapKey" -Name $site -Value '1' -Type String }
        # The app: an Edge app window on the file agent's page. Nothing else is installed.
        $msedge = @("${env:ProgramFiles(x86)}\Microsoft\Edge\Application\msedge.exe", "$env:ProgramFiles\Microsoft\Edge\Application\msedge.exe") | Where-Object { Test-Path $_ } | Select-Object -First 1
        if (-not $msedge) { throw 'Microsoft Edge is not installed on this PC.' }
        $ws = New-Object -ComObject WScript.Shell
        $lnk = $ws.CreateShortcut('C:\Users\Public\Desktop\Ask Contoso.lnk')
        $lnk.TargetPath = $msedge
        $lnk.Arguments = "--app=http://fs1:$port/"
        $lnk.Description = "Ask Contoso's file server"
        $lnk.IconLocation = "$msedge,0"
        $lnk.Save()
        # Hebrew and Arabic keyboards for new users, English first (Alt+Shift switches).
        try {
            $list = New-WinUserLanguageList en-US; $list.Add('he-IL'); $list.Add('ar-SA')
            Set-WinUserLanguageList $list -Force -WarningAction SilentlyContinue
            Copy-UserInternationalSettingsToSystem -WelcomeScreen $false -NewUser $true
            $kb = 'Hebrew and Arabic keyboards for new users'
        } catch { $kb = "keyboards not set: $($_.Exception.Message)" }
        # Who may sign in at this console: Users, which holds CONTOSO\Domain Users (a member server's default).
        secedit /export /areas USER_RIGHTS /cfg C:\Windows\Temp\rights.inf | Out-Null
        $line = (Get-Content C:\Windows\Temp\rights.inf | Select-String '^SeInteractiveLogonRight').ToString()
        Remove-Item C:\Windows\Temp\rights.inf -Force
        $users = @(Get-LocalGroupMember -SID S-1-5-32-545 | ForEach-Object { $_.Name })
        [pscustomobject]@{ Edge = $msedge; Keyboards = $kb; LogOnLocally = $line; Users = ($users -join ', ') }
    }
    Say "  Edge: $($out.Edge)"
    Say "  $($out.Keyboards)"
    Say "  Allow log on locally: $($out.LogOnLocally)"
    Say "  BUILTIN\Users: $($out.Users)"
    if ($out.LogOnLocally -notmatch 'S-1-5-32-545') { throw 'Users may not sign in at the console.' }
    if ($out.Users -notmatch 'Domain Users') { throw 'CONTOSO\Domain Users is not in BUILTIN\Users.' }
}

# --- Checkpoint ---------------------------------------------------------------------------------------------------
if (Stage 'Checkpoint') {
    Say "Stage Checkpoint: shutting $($spec.Hostname) down and saving its '$($L.Checkpoint)' ..." Cyan
    Stop-Client -Role $Role
    Get-VMDvdDrive -VMName $spec.Name | Set-VMDvdDrive -Path $null
    Get-VMSnapshot -VMName $spec.Name -ErrorAction SilentlyContinue | Remove-VMSnapshot      # CLIENT1's own, never DC1's or FS1's
    Checkpoint-VM -Name $spec.Name -SnapshotName $L.Checkpoint
    if ($startedDc) { Restore-Lab; Say 'DC1 is back at its "ready" (this script had started it).' }
    Say ("{2} ready in {0} min: off, checkpoint '{1}'. Run it with the lab: Start-Lab; Start-Client -Role {3} (or ..\endpoint.ps1, ..\demo.ps1)." -f [int]((Get-Date) - $t0).TotalMinutes, $L.Checkpoint, $spec.Hostname, $Role) Green
}
