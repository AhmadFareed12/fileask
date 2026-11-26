<#
.SYNOPSIS
    Films "inside Windows": Explorer's own search coming up empty, the right-click entry, the app answering in the
    folder, Show in folder, the search box through the connector, and Lina's search ending in "No items match". CLIENT1
    (Yousef) and CLIENT3 (Lina) record their own screens; a driver inside each PC does the clicking and typing and logs
    every step with the PC's own clock, so the editor (demo\edit-explorer.py) finds each moment in the recording.

.DESCRIPTION
    Needs the demo running (.\demo.ps1 -Start -NoConsole). About 4 minutes. Output: <cache>\film-explorer\raw\CL.ts,
    CL3.ts, steps-CL.jsonl, steps-CL3.jsonl and timeline.json.

.EXAMPLE
    .\demo.ps1 -Start -NoConsole; .\demo\film-explorer.ps1; python .\demo\edit-explorer.py
#>
[CmdletBinding()]
param([string]$Out)
$ErrorActionPreference = 'Stop'
$repo = Split-Path -Parent $PSScriptRoot
Import-Module (Join-Path $repo 'lab\lib\FileLab.psm1') -Force -DisableNameChecking
Import-Module (Join-Path $PSScriptRoot 'Recorder.psm1') -Force -DisableNameChecking
$L = Get-LabConfig
if (-not $Out) { $Out = Join-Path $L.CacheRoot 'film-explorer' }
$raw = Join-Path $Out 'raw'
New-Item -ItemType Directory -Force -Path $raw | Out-Null
$who = @{ CL = 'yousef.nasser'; CL2 = 'mike.turner'; CL3 = 'lina.saleh' }
$roles = 'CL', 'CL3'
$drawings = '\\fs1\Projects\PRJ-2052 Haifa Warehouse Fit-Out\Drawings'
$marks = New-Object System.Collections.ArrayList
function Mark([string]$Scene, [string]$Edge) { [void]$marks.Add([ordered]@{ scene = $Scene; edge = $Edge; utc = (Get-Date).ToUniversalTime().ToString('o') }); if ($Edge -eq 'start') { Say "  scene $Scene" Cyan } }

foreach ($r in $roles) {
    if ((Get-ClientSessions -Role $r) -notmatch [regex]::Escape($who[$r])) { throw "$($who[$r]) is not signed in at $($L.Vms[$r].Hostname): run .\demo.ps1 -Start -NoConsole first." }
    Send-ClientKey 0x10 -Role $r                        # Shift: wakes a sleeping screen
    $locked = Invoke-Guest -Role $r -Credential (Get-LabAdmin -Local -Role $r) -ScriptBlock { [bool](Get-Process LogonUI -ErrorAction SilentlyContinue) }
    if ($locked) { throw "$($L.Vms[$r].Hostname) is at its lock screen. Restart the demo (.\demo.ps1 -Stop, then -Start -NoConsole)." }
}
Say 'Warming the models, and a whole question on CLIENT2 (so the first filmed answer is the usual one) ...' Cyan
$ka = if ($env:FILEASK_KEEP_ALIVE) { $env:FILEASK_KEEP_ALIVE } else { '90m' }
try {
    Invoke-RestMethod -Uri 'http://localhost:11434/api/embed' -Method Post -ContentType 'application/json' -TimeoutSec 120 -Body (@{ model = 'bge-m3'; input = @('warm up'); keep_alive = $ka } | ConvertTo-Json) | Out-Null
    Invoke-RestMethod -Uri 'http://localhost:11434/api/chat' -Method Post -ContentType 'application/json' -TimeoutSec 180 -Body (@{ model = 'gemma4:e4b-it-qat'; stream = $false; keep_alive = $ka; options = @{ num_predict = 1 }; messages = @(@{ role = 'user'; content = 'ok' }) } | ConvertTo-Json -Depth 4) | Out-Null
} catch { Say "  (warm-up: $($_.Exception.Message))" Yellow }
Install-GuestDriver 'CL2' "CONTOSO\$($who.CL2)"
Start-GuestSteps 'CL2' @('warm Where is the drawing of the CCTV camera layout?', 'wait 20000') 60 | Out-Null

Say 'Recorders and drivers into CLIENT1 and CLIENT3 ...' Cyan
foreach ($r in $roles) { Install-Recorder $r "CONTOSO\$($who[$r])"; Install-GuestDriver $r "CONTOSO\$($who[$r])" }
# The first opening of the search connector in a brand-new profile has hung the driver's look at Explorer's windows
# once; it is opened once here, off camera, a driver still stuck is cleared, and the desktop is cleaned from inside
# the session (every Explorer window asked to quit: Explorer is one process, so closing "its main window" closes one).
foreach ($r in $roles) {
    Start-GuestSteps $r @('connector', 'wait 1000') 40 | Out-Null
    Invoke-Guest -Role $r -Credential (Get-LabAdmin -Local -Role $r) -ArgumentList "CONTOSO\$($who[$r])" -ScriptBlock {
        param($user)
        Get-Process powershell -IncludeUserName -ErrorAction SilentlyContinue | Where-Object { $_.UserName -eq $user } | Stop-Process -Force
    }
    Start-GuestSteps $r @('close-all') 30 | Out-Null
}
Start-Sleep -Seconds 2
Say 'Recording.' Green
$rec = Start-Recorders $roles
$t0 = Get-Date
$logs = @{}
try {
    # 1. Yousef: Explorer's own search by name finds nothing; the right-click; the app answers in the folder; Show in folder
    # (On the 8 GB card shared with a desktop, an idle model is moved out within a minute. A question on CLIENT2, unfilmed,
    # runs meanwhile, so every model is on the card when Yousef presses Enter about 20 seconds in.)
    Start-GuestSteps 'CL2' @('warm Where is the drawing of the CCTV camera layout?') -NoWait | Out-Null
    Mark 'yousef' 'start'
    $logs['CL-1'] = Start-GuestSteps 'CL' @(
        'note scene old-search',
        "open $drawings", 'wait 2500',
        'search CCTV', 'wait 4500',
        'note scene right-click',
        "open $drawings", 'wait 2000',
        'menu 1', 'wait 3500',
        'app',
        'note scene question',
        'type Where is the drawing of the CCTV camera layout?', 'wait 400', 'enter', 'wait 9000',
        'note scene show-in-folder',
        'tab 3', 'wait 300', 'space', 'wait 5000',
        'note scene connector',
        'connector', 'maximize', 'wait 2000',             # maximized: Explorer's search box is wide enough to show the whole question
        'search CCTV camera layout', 'wait 7000') 180
    Mark 'yousef' 'end'
    # 2. Lina: the same search in Explorer's box, then her own folder with the right-click
    Start-GuestSteps 'CL2' @('warm Can I fly business class?') -NoWait | Out-Null
    Mark 'lina' 'start'
    $logs['CL3-1'] = Start-GuestSteps 'CL3' @(
        'note scene connector',
        'connector', 'maximize', 'wait 2000',
        'search CCTV camera layout', 'wait 7000',
        'note scene right-click',
        'open \\fs1\Public\Policies', 'wait 2000',
        'menu 1', 'wait 3500',
        'app',
        'note scene question',
        'type Can I fly business class?', 'wait 400', 'enter', 'wait 9000') 150
    Mark 'lina' 'end'
} finally {
    Say 'Stopping the recorders, fetching the recordings ...' Cyan
    Stop-Recorders $rec $roles $raw
    foreach ($k in $logs.Keys) { [IO.File]::WriteAllLines((Join-Path $Out "steps-$k.jsonl"), [string[]]$logs[$k], (New-Object Text.UTF8Encoding($false))) }
    $timeline = [ordered]@{ made = (Get-Date).ToString('s'); host_start_utc = $t0.ToUniversalTime().ToString('o'); recordings = $rec; marks = @($marks); people = $who }
    [IO.File]::WriteAllText((Join-Path $Out 'timeline.json'), ($timeline | ConvertTo-Json -Depth 6), (New-Object Text.UTF8Encoding($false)))
    # the file server's own log of the questions: the editor takes the answer times from it, not from the pictures
    $agentLog = @(Invoke-Guest -Role FS -ScriptBlock { Get-Content C:\fileask\logs\agent.jsonl -Tail 80 -Encoding UTF8 })
    [IO.File]::WriteAllLines((Join-Path $Out 'agent-log.jsonl'), [string[]]$agentLog, (New-Object Text.UTF8Encoding($false)))
}
Say ("Filmed in {0:N0} s: {1}\raw\CL.ts, CL3.ts, the step logs and timeline.json. Next: python demo\edit-explorer.py" -f ((Get-Date) - $t0).TotalSeconds, $Out) Green
