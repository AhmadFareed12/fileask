<#
.SYNOPSIS
    Installs the Ask Contoso Windows app on the lab PCs: the program, the entries in Explorer's right-click menu, the
    desktop and Start menu shortcuts with a hotkey, and the file agent's address. Idempotent; demo.ps1 runs it at every
    start, because the PCs go back to "ready" at the end of a demo. In a company, a Group Policy or an MSI would do the same.

.DESCRIPTION
    On each PC (over PowerShell Direct, as its local administrator):
      C:\Program Files\Ask Contoso\AskContoso.exe      the app (client\build.ps1 builds it on this PC with Windows' own C# compiler)
      HKLM\SOFTWARE\Contoso\Ask Contoso                Url (the file agent), Zoom (bigger text for the filmed demo)
      HKLM\SOFTWARE\Classes\...\shell\AskContoso       Explorer's right-click: a folder, the background of a folder, a drive, a file
      Ask Contoso.lnk                                  on every desktop and in the Start menu, hotkey Ctrl+Alt+A: asks about the
                                                       folder of the Explorer window in front (--here)
    Windows 11's right-click menu shows third-party entries under "Show more options" unless the program is packaged and
    signed. For the lab, the full menu is put back (the usual registry setting that many companies deploy by policy),
    for the profiles on the PC and for every profile created later. -KeepNewMenu leaves Windows 11's menu as it is.

.EXAMPLE
    .\Install-ClientApp.ps1                         # all three PCs
    .\Install-ClientApp.ps1 -Role CL -Zoom 1.3
#>
[CmdletBinding()]
param(
    [ValidateSet('CL', 'CL2', 'CL3')][string[]]$Role = @('CL', 'CL2', 'CL3'),
    [string]$Url = 'http://fs1:8080',
    [double]$Zoom = 1.0,
    [switch]$KeepNewMenu,
    [switch]$RestartExplorer,                       # people already signed in: their Explorer restarted, so it reads the menu setting
    [switch]$NoBuild
)
$ErrorActionPreference = 'Stop'
Import-Module (Join-Path $PSScriptRoot '..\lib\FileLab.psm1') -Force -DisableNameChecking
$L = Get-LabConfig
$repo = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$dist = Join-Path $L.CacheRoot 'client-dist'
$exe = Join-Path $dist 'AskContoso.exe'
$src = Join-Path $repo 'client\AskContoso.cs'
if (-not $NoBuild -and (-not (Test-Path -LiteralPath $exe) -or (Get-Item -LiteralPath $exe).LastWriteTime -lt (Get-Item -LiteralPath $src).LastWriteTime)) {
    & (Join-Path $repo 'client\build.ps1') -Out $dist | Out-Null
}
if (-not (Test-Path -LiteralPath $exe)) { throw "No ${exe}: run client\build.ps1" }

$install = {
    param($url, $zoom, $classicMenu)
    $dir = 'C:\Program Files\Ask Contoso'
    $exe = "$dir\AskContoso.exe"
    # the file agent's address, and the demo's zoom
    New-Item -Path 'HKLM:\SOFTWARE\Contoso\Ask Contoso' -Force | Out-Null
    Set-ItemProperty -Path 'HKLM:\SOFTWARE\Contoso\Ask Contoso' -Name Url -Value $url
    Set-ItemProperty -Path 'HKLM:\SOFTWARE\Contoso\Ask Contoso' -Name Zoom -Value ([string]$zoom)
    # Explorer's right-click menu (.NET's Registry: a key named * is a wildcard to PowerShell's registry provider)
    $entries = @(@{ key = 'Directory\shell\AskContoso'; text = 'Ask Contoso about this folder'; arg = '%1' },
                 @{ key = 'Directory\Background\shell\AskContoso'; text = 'Ask Contoso about this folder'; arg = '%V' },
                 @{ key = 'Drive\shell\AskContoso'; text = 'Ask Contoso about this drive'; arg = '%1' },
                 @{ key = '*\shell\AskContoso'; text = 'Ask Contoso about this file'; arg = '%1' })
    foreach ($e in $entries) {
        $k = "HKEY_LOCAL_MACHINE\SOFTWARE\Classes\$($e.key)"
        [Microsoft.Win32.Registry]::SetValue($k, '', $e.text)
        [Microsoft.Win32.Registry]::SetValue($k, 'Icon', "$exe,0")
        [Microsoft.Win32.Registry]::SetValue($k, 'Position', 'Top')
        [Microsoft.Win32.Registry]::SetValue("$k\command", '', "`"$exe`" `"$($e.arg)`"")
    }
    # Explorer's search box: an OpenSearch description Windows turns into a search connector (a location in Explorer
    # whose search box asks the agent, results shown as the files they are)
    $osdx = @"
<?xml version="1.0" encoding="UTF-8"?>
<OpenSearchDescription xmlns="http://a9.com/-/spec/opensearch/1.1/" xmlns:ms-ose="http://schemas.microsoft.com/opensearchext/2009/">
  <ShortName>Ask Contoso</ShortName>
  <Description>Contoso's file server, searched by meaning. Only the files you may open.</Description>
  <Url type="application/rss+xml" template="$url/search?q={searchTerms}&amp;count={count}&amp;start={startIndex}"/>
  <Url type="text/html" template="$url/?q={searchTerms}"/>
  <ms-ose:ResultsProcessing format="application/rss+xml">
    <ms-ose:MaximumResultCount>50</ms-ose:MaximumResultCount>
  </ms-ose:ResultsProcessing>
</OpenSearchDescription>
"@
    [IO.File]::WriteAllText("$dir\Ask Contoso.osdx", $osdx, (New-Object Text.UTF8Encoding($false)))
    # ... and the connector itself, as Windows writes it when someone opens the .osdx and clicks Add (the OpenSearch
    # location provider's CLSID is Windows' own), with the app's icon. One file for every user, in Program Files; a
    # shortcut to it in each profile's Links folder puts "Ask Contoso" under Favourites in Explorer's sidebar.
    $connector = @"
<?xml version="1.0" encoding="UTF-8"?>
<searchConnectorDescription xmlns="http://schemas.microsoft.com/windows/2009/searchConnector">
  <description>Contoso's file server, searched by meaning. Only the files you may open.</description>
  <isSearchOnlyItem>true</isSearchOnlyItem>
  <includeInStartMenuScope>false</includeInStartMenuScope>
  <iconReference>$exe,0</iconReference>
  <domain>$url</domain>
  <supportsAdvancedQuerySyntax>false</supportsAdvancedQuerySyntax>
  <templateInfo>
    <folderType>{8FAF9629-1980-46FF-8023-9DCEAB9C3EE3}</folderType>
  </templateInfo>
  <propertyStore>
    <property name="OpenSearchHTMLRolloverTemplate"><![CDATA[$url/?q={searchTerms}]]></property>
  </propertyStore>
  <locationProvider clsid="{48E277F6-4E74-4cd6-BA6F-FA4F42898223}">
    <propertyBag>
      <property name="OpenSearchShortName"><![CDATA[Ask Contoso]]></property>
      <property name="OpenSearchQueryTemplate"><![CDATA[$url/search?q={searchTerms}&count={count}&start={startIndex}]]></property>
      <property name="MaximumResultCount" type="uint32"><![CDATA[50]]></property>
    </propertyBag>
  </locationProvider>
</searchConnectorDescription>
"@
    $connFile = "$dir\Ask Contoso.searchConnector-ms"
    [IO.File]::WriteAllText($connFile, $connector, (New-Object Text.UTF8Encoding($false)))
    $profiles = @('C:\Users\Default') + @(Get-ChildItem C:\Users -Directory | Where-Object { $_.Name -notin 'Default', 'Public', 'Default User', 'All Users' } | ForEach-Object { $_.FullName })
    $ws0 = New-Object -ComObject WScript.Shell
    foreach ($prof in $profiles) {
        if (-not (Test-Path "$prof\NTUSER.DAT")) { continue }
        New-Item -ItemType Directory -Force -Path "$prof\Links" | Out-Null
        $l = $ws0.CreateShortcut("$prof\Links\Ask Contoso.lnk")
        $l.TargetPath = $connFile
        $l.IconLocation = "$exe,0"
        $l.Description = 'Search the file server by meaning, from Explorer'
        $l.Save()
    }
    # Windows' own HTTP stack (Explorer's search connector) sends the Windows sign-in only to the Local intranet zone,
    # and this lab's network counts as Public, so the file server is assigned to that zone the way a Group Policy does
    # ("Site to Zone Assignment List": 1 = Local intranet). Edge has its own policy for the same thing (New-Client.ps1).
    $host1 = ([Uri]$url).Host
    $zone = 'HKLM:\SOFTWARE\Policies\Microsoft\Windows\CurrentVersion\Internet Settings'
    New-Item -Path "$zone\ZoneMapKey" -Force | Out-Null
    Set-ItemProperty -Path $zone -Name ListBox_Support_ZoneMapKey -Value 1 -Type DWord
    $dnsDomain = (Get-CimInstance Win32_ComputerSystem).Domain
    foreach ($site in @("http://$host1", "http://$host1.$dnsDomain".ToLower(), "$host1.$dnsDomain".ToLower(), "*.$dnsDomain".ToLower()) | Select-Object -Unique) {
        Set-ItemProperty -Path "$zone\ZoneMapKey" -Name $site -Value '1' -Type String
    }
    Remove-ItemProperty -Path "$zone\ZoneMapKey" -Name "http://$host1." -ErrorAction SilentlyContinue
    # Windows Server's "IE Enhanced Security Configuration" puts every site in the Internet zone whatever the list says.
    # A Windows 11 PC has no such thing; these PCs are Server 2025 standing in for Windows 11, so it goes off here
    # (what Server Manager's switch does), for administrators and users.
    $esc = 0
    foreach ($k in '{A509B1A7-37EF-4b3f-8CFC-4F3A74704073}', '{A509B1A8-37EF-4b3f-8CFC-4F3A74704073}') {
        $p = "HKLM:\SOFTWARE\Microsoft\Active Setup\Installed Components\$k"
        if ((Get-ItemProperty $p -Name IsInstalled -ErrorAction SilentlyContinue).IsInstalled -eq 1) {
            Set-ItemProperty -Path $p -Name IsInstalled -Value 0 -Type DWord; $esc++
        }
    }
    if ($esc) { & rundll32.exe iesetup.dll, IEHardenLMSettings; Start-Sleep -Seconds 2 }
    # the shortcuts: the desktop (every user) and the Start menu, Ctrl+Alt+A
    $ws = New-Object -ComObject WScript.Shell
    foreach ($p in 'C:\Users\Public\Desktop\Ask Contoso.lnk', 'C:\ProgramData\Microsoft\Windows\Start Menu\Programs\Ask Contoso.lnk') {
        $lnk = $ws.CreateShortcut($p)
        $lnk.TargetPath = $exe
        $lnk.Arguments = '--here'
        $lnk.WorkingDirectory = $dir
        $lnk.IconLocation = "$exe,0"
        $lnk.Description = "Ask Contoso's file server in plain words"
        if ($p -like 'C:\Users\Public\Desktop\*') { $lnk.Hotkey = 'CTRL+ALT+A' }
        $lnk.Save()
    }
    # Windows 11's menu: the full right-click menu, so the entry is one click away
    $newMenu = [Environment]::OSVersion.Version.Build -ge 22000
    $menu = 'not changed'
    if ($newMenu -and $classicMenu) {
        $sub = 'Software\Classes\CLSID\{86ca1aa0-34aa-4e8b-a509-50c905bae2a2}\InprocServer32'
        $done = 0
        foreach ($h in Get-ChildItem Registry::HKEY_USERS | Where-Object { $_.PSChildName -match '^S-1-5-21-\d+-\d+-\d+-\d+$' }) {
            [Microsoft.Win32.Registry]::SetValue("HKEY_USERS\$($h.PSChildName)\$sub", '', ''); $done++
        }
        # Profiles not signed in, and the Default profile every new profile is copied from: HKCU\Software\Classes is the
        # profile's own Classes hive (AppData\Local\Microsoft\Windows\UsrClass.dat), not NTUSER.DAT, so that is the
        # file to load and write.
        $loaded = @(Get-ChildItem Registry::HKEY_USERS | ForEach-Object { $_.PSChildName })
        $clsSub = $sub -replace '^Software\\Classes\\', ''
        foreach ($prof in @('C:\Users\Default') + @(Get-ChildItem C:\Users -Directory | Where-Object { $_.Name -notin 'Default', 'Public', 'Default User', 'All Users' } | ForEach-Object FullName)) {
            $f = Join-Path $prof 'AppData\Local\Microsoft\Windows\UsrClass.dat'
            if (-not (Test-Path -LiteralPath $f)) { continue }
            $sid = $null
            try { $sid = (New-Object Security.Principal.NTAccount((Split-Path -Leaf $prof))).Translate([Security.Principal.SecurityIdentifier]).Value } catch { }
            if ($sid -and $loaded -contains $sid) { continue }      # signed in: done above
            & reg.exe load HKU\AskContosoCls $f *> $null
            if ($LASTEXITCODE -eq 0) {
                [Microsoft.Win32.Registry]::SetValue("HKEY_USERS\AskContosoCls\$clsSub", '', '')
                [GC]::Collect(); & reg.exe unload HKU\AskContosoCls *> $null
                $done++
            }
        }
        # ... and for every profile created later, and every person at their next sign-in: an Active Setup component,
        # which Windows runs once per user at logon, before Explorer starts (the usual way to seed a per-user setting).
        $as = 'HKLM:\SOFTWARE\Microsoft\Active Setup\Installed Components\{6a2c2d55-3b0e-4c7a-9f0e-5a1b2c3d4e01}'
        New-Item -Path $as -Force | Out-Null
        Set-ItemProperty -Path $as -Name '(default)' -Value 'Ask Contoso: the full right-click menu'
        # (and Windows' Sticky Keys offer off, which five taps of Shift bring up in a demo driven by the keyboard)
        Set-ItemProperty -Path $as -Name StubPath -Value "cmd.exe /c reg.exe add `"HKCU\$sub`" /ve /f & reg.exe add `"HKCU\Control Panel\Accessibility\StickyKeys`" /v Flags /t REG_SZ /d 506 /f" -Type String
        Set-ItemProperty -Path $as -Name Version -Value '1,0,0,0' -Type String
        Set-ItemProperty -Path $as -Name IsInstalled -Value 1 -Type DWord
        $menu = "the full menu for $done profiles now, every profile at its next sign-in"
    } elseif ($newMenu) { $menu = "Windows 11's menu kept: the entry is under 'Show more options'" }
    [pscustomobject]@{ Exe = $exe; Build = [Environment]::OSVersion.Version.Build; Menu = $menu }
}

# Explorer restarted in each signed-in person's own session (a scheduled task that runs as them, hidden)
$restart = {
    $users = @(quser 2>$null | Select-Object -Skip 1 | ForEach-Object { (($_.Trim() -replace '^>', '') -split '\s+')[0] })
    New-Item -ItemType Directory -Force -Path C:\FileLab | Out-Null
    # (IEHardenUser first: the person's own zone settings follow the machine's ESC switch, as they would at the next sign-in)
    Set-Content -LiteralPath C:\FileLab\restart-explorer.vbs -Encoding ASCII -Value 'CreateObject("WScript.Shell").Run "cmd /c rundll32.exe iesetup.dll,IEHardenUser & taskkill /f /im explorer.exe & start explorer.exe", 0, False'
    foreach ($u in $users) {
        $a = New-ScheduledTaskAction -Execute 'wscript.exe' -Argument 'C:\FileLab\restart-explorer.vbs'
        $p = New-ScheduledTaskPrincipal -UserId "CONTOSO\$u" -LogonType Interactive -RunLevel Limited
        Register-ScheduledTask -TaskName 'fileask-restart-explorer' -Action $a -Principal $p -Force | Out-Null
        Start-ScheduledTask -TaskName 'fileask-restart-explorer'
        Start-Sleep -Seconds 4
    }
    $users -join ', '
}

foreach ($r in $Role) {
    $vm = Get-LabVm $r
    if (-not $vm) { throw "No $($L.Vms[$r].Hostname): build it with lab\New-Client.ps1 -Role $r" }
    $s = New-PSSession -VMName $vm.Name -Credential (Get-LabAdmin -Local -Role $r)
    try {
        Invoke-Command -Session $s -ScriptBlock {
            Get-Process AskContoso -ErrorAction SilentlyContinue | Stop-Process -Force      # a window left open holds the old program
            New-Item -ItemType Directory -Force -Path 'C:\Program Files\Ask Contoso' | Out-Null
        }
        Copy-Item -LiteralPath $exe -Destination 'C:\Program Files\Ask Contoso\AskContoso.exe' -ToSession $s -Force
        Copy-Item -LiteralPath (Join-Path $dist 'AskContoso.ico') -Destination 'C:\Program Files\Ask Contoso\AskContoso.ico' -ToSession $s -Force
        $out = Invoke-Command -Session $s -ScriptBlock $install -ArgumentList $Url, $Zoom, (-not $KeepNewMenu)
        Say "  $($L.Vms[$r].Hostname): Ask Contoso installed (Windows build $($out.Build); right-click menu: $($out.Menu))"
        if ($RestartExplorer) { $who = Invoke-Command -Session $s -ScriptBlock $restart; if ($who) { Say "    Explorer restarted for $who" } }
    } finally { Remove-PSSession $s }
}
