<#
.SYNOPSIS
    The demo in one command: three employees at three PCs, at the same time, each with "Ask Contoso" signed in with
    their own Windows account, and the file server answering each one only from what they may open.
      1. DC1 and FS1 start (the lab); the file agent is installed on FS1 and runs there as SYSTEM;
      2. the GPU worker starts on this PC and connects out to the agent;
      3. CLIENT1, CLIENT2 and CLIENT3 start;
      4. Yousef signs in at CLIENT1, Mike at CLIENT2, Lina at CLIENT3 (typed through Hyper-V's virtual keyboard; the
         passwords never leave memory), and Ask Contoso opens on each;
      5. the three screens open side by side on this PC.
    Press Enter (or Ctrl+C) and everything goes back to "ready".

.EXAMPLE
    .\demo.ps1                                          # run it; Enter puts everything back
    .\demo.ps1 -People yousef.nasser, hana.rosen, lina.saleh   # who sits at CLIENT1, CLIENT2, CLIENT3
    .\demo.ps1 -Start                                   # start and return; later: .\demo.ps1 -Stop
    .\demo.ps1 -Tile                                    # lay the three screens out again
    .\demo\replay.ps1 -Task T3                          # the "before": a new employee's search, replayed in Explorer
#>
[CmdletBinding(DefaultParameterSetName = 'Run')]
param(
    [Parameter(ParameterSetName = 'Start')][switch]$Start,
    [Parameter(ParameterSetName = 'Stop')][switch]$Stop,
    [Parameter(ParameterSetName = 'Tile')][switch]$Tile,
    [Parameter(ParameterSetName = 'Revoke')][string]$Revoke,       # a person: an explicit deny on the speaker drawing (E-301), live
    [Parameter(ParameterSetName = 'Unrevoke')][string]$Unrevoke,   # the deny taken off again (Restore-Lab undoes it anyway)
    [Parameter(ParameterSetName = 'Run')][Parameter(ParameterSetName = 'Start')][string[]]$People = @('yousef.nasser', 'mike.turner', 'lina.saleh'),
    [Parameter(ParameterSetName = 'Run')][Parameter(ParameterSetName = 'Start')][string]$Model = 'gemma4:e4b-it-qat',
    [ValidateSet(25, 50, 75, 100)][int]$Zoom = 50,
    [switch]$NoConsole                     # no screen windows on this PC (filming records inside the PCs: demo\film.ps1)
)
$ErrorActionPreference = 'Stop'
Import-Module (Join-Path $PSScriptRoot 'lab\lib\FileLab.psm1') -Force -DisableNameChecking
$L = Get-LabConfig
$roles = 'CL', 'CL2', 'CL3'
$py = if ($env:FILEASK_PYTHON) { $env:FILEASK_PYTHON } else { Join-Path $L.CacheRoot 'venv\Scripts\python.exe' }
$pidFile = Join-Path $L.CacheRoot 'worker.pid'
$workerLog = Join-Path $L.CacheRoot 'worker.log'
$agentUrl = "http://$($L.Vms.FS.Ip):8080"

if (-not ('FileLabWindows' -as [type])) {
    Add-Type -TypeDefinition @'
using System; using System.Runtime.InteropServices;
public static class FileLabWindows {
    [DllImport("user32.dll")] public static extern bool SetWindowPos(IntPtr h, IntPtr after, int x, int y, int cx, int cy, uint flags);
    [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr h, out RECT r);
    [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr h, int cmd);
    [StructLayout(LayoutKind.Sequential)] public struct RECT { public int Left, Top, Right, Bottom; }
}
'@
}

function Stop-Worker {
    if (-not (Test-Path -LiteralPath $pidFile)) { return }
    $id = [int](Get-Content -LiteralPath $pidFile)
    $p = Get-Process -Id $id -ErrorAction SilentlyContinue
    if ($p -and $p.Path -eq $py) { Stop-Process -Id $id -Force; Say "GPU worker stopped (pid $id)." }
    [IO.File]::Delete($pidFile)
}

# VMConnect remembers one zoom level for all its windows; the demo sets it so three screens fit side by side.
function Set-VmConnectZoom([int]$Percent) {
    $f = Join-Path $env:APPDATA 'Microsoft\Windows\Hyper-V\Client\1.0\vmconnect.config'
    if (-not (Test-Path -LiteralPath $f)) { return }
    [xml]$x = Get-Content -LiteralPath $f -Raw
    $node = $x.SelectSingleNode("//setting[@name='ZoomLevel']/value")
    if ($node) { $node.InnerText = "$Percent"; $x.Save($f) }
}

function Get-ConsoleWindow([string]$VmName) {
    Get-Process vmconnect -ErrorAction SilentlyContinue | Where-Object { $_.MainWindowTitle -like "$VmName *" } | Select-Object -First 1
}

function Set-DemoLayout {
    Add-Type -AssemblyName System.Windows.Forms
    $wa = [System.Windows.Forms.Screen]::PrimaryScreen.WorkingArea
    $w = [int][math]::Floor($wa.Width / 3)
    $i = 0
    foreach ($r in $roles) {
        $p = Get-ConsoleWindow $L.Vms[$r].Name
        if ($p) {
            [void][FileLabWindows]::ShowWindow($p.MainWindowHandle, 9)          # restore, if it was maximised
            [void][FileLabWindows]::SetWindowPos($p.MainWindowHandle, [IntPtr]::Zero, $wa.Left + $i * $w, $wa.Top, $w, $wa.Height, 0x0040)
        }
        $i++
    }
}

function Open-Consoles {
    Set-VmConnectZoom $Zoom
    foreach ($r in $roles) {
        if (-not (Get-ConsoleWindow $L.Vms[$r].Name)) { Start-Process -FilePath vmconnect.exe -ArgumentList 'localhost', $L.Vms[$r].Name }
    }
    $deadline = (Get-Date).AddSeconds(40)
    while ((@($roles | Where-Object { Get-ConsoleWindow $L.Vms[$_].Name }).Count -lt $roles.Count) -and (Get-Date) -lt $deadline) { Start-Sleep -Seconds 1 }
    Start-Sleep -Seconds 2
    Set-DemoLayout
}

# Windows Server blanks an idle screen after 10 minutes and asks for the password again (a secure screen saver). A demo
# PC must stay signed in and visible: the display never sleeps, and the person's screen saver is off, set in their own
# session (a scheduled task that runs as them, hidden).
function Disable-ClientSleep([string]$Role, [string]$Sam) {
    Invoke-Guest -Role $Role -Credential (Get-LabAdmin -Local -Role $Role) -ArgumentList "CONTOSO\$Sam" -ScriptBlock {
        param($user)
        powercfg /change monitor-timeout-ac 0; powercfg /change monitor-timeout-dc 0; powercfg /change standby-timeout-ac 0
        New-Item -ItemType Directory -Force -Path C:\FileLab | Out-Null
        Set-Content -LiteralPath C:\FileLab\nosaver.ps1 -Encoding ASCII -Value @'
Add-Type -Name Spi -Namespace FileLab -MemberDefinition '[DllImport("user32.dll")] public static extern bool SystemParametersInfo(uint a, uint b, System.IntPtr c, uint d);'
[FileLab.Spi]::SystemParametersInfo(0x0011, 0, [System.IntPtr]::Zero, 3) | Out-Null
'@
        Set-Content -LiteralPath C:\FileLab\nosaver.vbs -Encoding ASCII -Value 'CreateObject("WScript.Shell").Run "powershell.exe -NoProfile -ExecutionPolicy Bypass -File C:\FileLab\nosaver.ps1", 0, True'
        $a = New-ScheduledTaskAction -Execute 'wscript.exe' -Argument 'C:\FileLab\nosaver.vbs'
        $p = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited
        Register-ScheduledTask -TaskName 'fileask-nosaver' -Action $a -Principal $p -Force | Out-Null
        Start-ScheduledTask -TaskName 'fileask-nosaver'
    }
}

function Stop-Demo {
    Stop-Worker
    foreach ($r in $roles) { if (Get-LabVm $r) { Restore-Client -Role $r } }
    Restore-Lab
    Say 'DC1, FS1 and the three PCs are off, back at "ready".' Green
}

function Start-Demo {
    $t0 = Get-Date
    if ($People.Count -ne 3) { throw 'Give three people: one for each PC.' }
    $known = @(Get-LabPeople | ForEach-Object { ($_.UserName -split '\\')[-1] })
    foreach ($sam in $People) { if ($known -notcontains $sam) { throw "No person $sam in the lab." } }
    foreach ($r in $roles) { if (-not (Get-LabVm $r)) { throw "No $($L.Vms[$r].Hostname): build it with lab\New-Client.ps1 -Role $r" } }

    Say 'DC1 and FS1 ...' Cyan
    Start-Lab
    Say 'The three PCs (their computer accounts on DC1, then boot) ...' Cyan
    foreach ($r in $roles) {
        Assert-OurVm (Get-LabVm $r)
        # A 1280x1024 screen: at half size, three fit side by side on a 2048-pixel display (the checkpoint keeps 1600x900).
        Set-VMVideo -VMName $L.Vms[$r].Name -ResolutionType Single -HorizontalResolution 1280 -VerticalResolution 1024
        Register-ClientAccount -Role $r | Out-Null
        Start-LabVm $r
    }
    Say 'The file agent on FS1 ...' Cyan
    & (Join-Path $PSScriptRoot 'lab\tools\Install-Agent.ps1')
    Say 'The GPU worker on this PC (pulls jobs from the agent) ...' Cyan
    Stop-Worker
    $env:PYTHONIOENCODING = 'utf-8'
    $env:FILEASK_KEEP_ALIVE = '90m'             # the models stay loaded through the demo (Ollama's default is 5 minutes)
    $w = Start-Process -FilePath $py -ArgumentList '-u', (Join-Path $PSScriptRoot 'agent\worker.py'), '--agent', $agentUrl, '--model', $Model `
        -RedirectStandardOutput $workerLog -RedirectStandardError "$workerLog.err" -WindowStyle Hidden -PassThru
    Set-Content -LiteralPath $pidFile -Value $w.Id
    Say 'The PCs joining the domain again (each one''s trust repaired, a domain sign-in proved) ...' Cyan
    foreach ($r in $roles) {
        Wait-Client -Role $r
        # The app's shortcut says which PC it is (the lab has no reverse DNS) and draws it 1.5 times larger, so the
        # names and answers stay readable when three screens share this one.
        Invoke-Guest -Role $r -Credential (Get-LabAdmin -Local -Role $r) -ArgumentList $L.Vms[$r].Hostname -ScriptBlock {
            param($pc)
            $lnk = (New-Object -ComObject WScript.Shell).CreateShortcut('C:\Users\Public\Desktop\Ask Contoso.lnk')
            $lnk.Arguments = "--app=http://fs1:8080/?pc=$pc --force-device-scale-factor=1.5 --start-maximized"
            $lnk.Save()
        }
        Say "  $($L.Vms[$r].Hostname) is in the domain."
    }
    $deadline = (Get-Date).AddMinutes(4)
    while (-not (Select-String -LiteralPath $workerLog -Pattern 'connected to the agent' -Quiet -ErrorAction SilentlyContinue)) {
        if ($w.HasExited) { throw "The GPU worker stopped: $(Get-Content -LiteralPath "$workerLog.err" -Tail 5 -ErrorAction SilentlyContinue)" }
        if ((Get-Date) -gt $deadline) { throw "The GPU worker did not connect to $agentUrl. See $workerLog." }
        Start-Sleep -Seconds 2
    }
    try {                                       # the embedding model loaded too, so the first question isn't the slow one
        $warm = @{ model = 'bge-m3'; input = @('warm up'); keep_alive = $env:FILEASK_KEEP_ALIVE } | ConvertTo-Json
        Invoke-RestMethod -Uri 'http://localhost:11434/api/embed' -Method Post -Body $warm -ContentType 'application/json' -TimeoutSec 120 | Out-Null
    } catch { Say "  (could not warm bge-m3: $($_.Exception.Message))" Yellow }
    if (-not $NoConsole) { Open-Consoles }
    Say 'Signing the three people in ...' Cyan
    Start-Sleep -Seconds 8                      # keys typed while a screen window is still connecting can be lost
    for ($i = 0; $i -lt 3; $i++) { Send-ClientSignIn -Sam $People[$i] -Role $roles[$i]; Start-Sleep -Seconds 3 }
    for ($i = 0; $i -lt 3; $i++) {
        $r = $roles[$i]; $sam = $People[$i]
        for ($try = 1; ; $try++) {
            $deadline = (Get-Date).AddSeconds(60)
            while ((Get-ClientSessions -Role $r) -notmatch [regex]::Escape($sam) -and (Get-Date) -lt $deadline) { Start-Sleep -Seconds 3 }
            if ((Get-ClientSessions -Role $r) -match [regex]::Escape($sam)) { break }
            if ($try -ge 3) { throw "CONTOSO\$sam is not signed in at $($L.Vms[$r].Hostname); look at its screen." }
            Say "  $sam is not signed in at $($L.Vms[$r].Hostname) yet; typing the sign-in again ..." Yellow
            Send-ClientKey 0x1B -Role $r; Start-Sleep -Seconds 2   # Esc: back to the lock screen, whatever state it was in
            Send-ClientSignIn -Sam $sam -Role $r
        }
    }
    for ($i = 0; $i -lt 3; $i++) {             # a first sign-in on a PC builds the profile: wait for the person's desktop
        $r = $roles[$i]; $sam = $People[$i]
        $deadline = (Get-Date).AddMinutes(4)
        while (-not (Invoke-Guest -Role $r -Credential (Get-LabAdmin -Local -Role $r) -ArgumentList $sam -ScriptBlock {
                    param($sam) [bool](Get-Process explorer -IncludeUserName -ErrorAction SilentlyContinue | Where-Object { $_.UserName -like "*\$sam" }) })) {
            if ((Get-Date) -gt $deadline) { throw "$sam's desktop did not appear on $($L.Vms[$r].Hostname)." }
            Start-Sleep -Seconds 3
        }
    }
    foreach ($r in $roles) { Disable-ClientSleep -Role $r -Sam $People[[array]::IndexOf($roles, $r)] }
    Start-Sleep -Seconds 12                     # the desktop settles before Win+R
    for ($i = 0; $i -lt 3; $i++) { Send-ClientRun 'C:\Users\Public\Desktop\Ask Contoso.lnk' -Role $roles[$i] }
    Say ("Ready in {0:N0} s: {1} at CLIENT1, {2} at CLIENT2, {3} at CLIENT3, each in Ask Contoso." -f ((Get-Date) - $t0).TotalSeconds, $People[0], $People[1], $People[2]) Green
    Say 'Ask the same question on all three, for example: "Hey, where is that blueprint that was referring to speakers?"'
    Say 'The before: .\demo\replay.ps1 -Task T3 (Yousef, CLIENT1) or -Task T6 (Lina, CLIENT3).'
}

if ($Tile) { Set-VmConnectZoom $Zoom; Set-DemoLayout; return }
if ($Revoke -or $Unrevoke) {
    # The live check, on screen: the index and the ACL snapshot still say the person may read E-301; Windows, asked at
    # question time as them, now refuses it, so it never reaches the model. Only in the running lab.
    $sam = if ($Revoke) { $Revoke } else { $Unrevoke }
    if ($sam -notmatch '^[a-z0-9._-]+$') { throw "Not a lab person: $sam" }
    $e301 = 'C:\Shares\Projects\PRJ-2052 Haifa Warehouse Fit-Out\Drawings\E-301 Public Address and Paging Layout - Rev A.pdf'
    Invoke-Guest -Role FS -ArgumentList $e301, "CONTOSO\$sam", [bool]$Revoke -ScriptBlock {
        param($p, $who, $deny)
        if ($deny) { icacls $p /deny "${who}:(R)" | Out-Null } else { icacls $p /remove:d $who | Out-Null }
    }
    Say $(if ($Revoke) { "On FS1: $sam may no longer read E-301 (an explicit deny). Ask the speaker question as $sam again." }
          else { "On FS1: the deny for $sam on E-301 is gone. Ask again: the drawing is back." }) Yellow
    return
}
if ($Stop) { Stop-Demo; return }
if ($Start) { Start-Demo; return }
try {
    Start-Demo
    Read-Host 'Press Enter to stop and put everything back at "ready"' | Out-Null
} finally {
    Stop-Demo
}
