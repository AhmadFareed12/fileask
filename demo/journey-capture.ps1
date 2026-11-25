<#
.SYNOPSIS
    Captures one question's real journey for the explainer film (demo\journey.py): the file agent's trace of Yousef's
    question on CLIENT1, the same question from Lina on CLIENT3, and each PC's own screen (through Hyper-V, never this
    PC's desktop).

.DESCRIPTION
    Needs the demo running: .\demo.ps1 -Start -NoConsole. Then:
      1. the models are warmed up;
      2. the agent on FS1 is restarted, so Yousef's question arrives on a new connection and the trace shows the whole
         Windows sign-in (401, then the Kerberos ticket); a question on CLIENT2 then brings every model back onto the
         card, so the traced answer is the usual one, not the first;
      3. the trace is switched on (C:\fileask\logs\trace-on on FS1);
      4. Yousef asks on CLIENT1, typed through Hyper-V's virtual keyboard. If the file server took more than
         -MaxSeconds (the shared graphics card had a slow moment), steps 2-4 run again, up to three times;
      5. Lina asks the same question on CLIENT3;
      6. the trace is switched off; the traces, the agent's and the worker's log lines and the screens come back here.
    With -Record, CLIENT1 and CLIENT3 also record their own screens meanwhile (ffmpeg inside each PC, in the person's
    session, as demo\film.ps1 does), into <Out>\rec with a timeline.json: footage of the two answers.

.EXAMPLE
    .\demo.ps1 -Start -NoConsole; .\demo\journey-capture.ps1; .\demo.ps1 -Stop
#>
[CmdletBinding()]
param(
    [string]$Out,
    [string]$Question = 'What minimum margin did the board approve for the Ashdod bid?',
    [double]$MaxSeconds = 2.2,
    [switch]$Record,                                # also film CLIENT1's and CLIENT3's screens while they ask
    [string[]]$Warm = @('What does the welcome note on the Public share say?', 'What are the new parking rules from January?')
)
$ErrorActionPreference = 'Stop'
$repo = Split-Path -Parent $PSScriptRoot
Import-Module (Join-Path $repo 'lab\lib\FileLab.psm1') -Force -DisableNameChecking
$L = Get-LabConfig
if (-not $Out) { $Out = Join-Path $L.CacheRoot 'journey' }
New-Item -ItemType Directory -Force -Path $Out | Out-Null
$who = @{ CL = 'yousef.nasser'; CL2 = 'mike.turner'; CL3 = 'lina.saleh' }
$workerLog = Join-Path $L.CacheRoot 'worker.log'
$agentUrl = "http://$($L.Vms.FS.Ip):8080"
$utf8 = New-Object Text.UTF8Encoding($false)

$kb = @{}
foreach ($r in $who.Keys) { $kb[$r] = Get-LabKeyboard $r }
function Key([string]$Role, [uint32]$Code, [uint32[]]$Hold = @()) {
    foreach ($h in $Hold) { Invoke-CimMethod -InputObject $kb[$Role] -MethodName PressKey -Arguments @{ keyCode = $h } | Out-Null }
    Invoke-CimMethod -InputObject $kb[$Role] -MethodName TypeKey -Arguments @{ keyCode = $Code } | Out-Null
    foreach ($h in $Hold) { Invoke-CimMethod -InputObject $kb[$Role] -MethodName ReleaseKey -Arguments @{ keyCode = $h } | Out-Null }
}
function Type-Question([string]$Role, [string]$Text) {
    Key $Role 0x41 @(0x11)                         # Ctrl+A: replaces the last question
    foreach ($w in [regex]::Split($Text, '(?<= )')) {
        Invoke-CimMethod -InputObject $kb[$Role] -MethodName TypeText -Arguments @{ asciiText = $w } | Out-Null
        Start-Sleep -Milliseconds 110
    }
}
function Get-AnswerCount { @(Select-String -LiteralPath $workerLog -Pattern ' answer ' -ErrorAction SilentlyContinue).Count }
function Wait-NewAnswer([int]$Since, [int]$Seconds = 60) {
    $deadline = (Get-Date).AddSeconds($Seconds)
    while ((Get-AnswerCount) -le $Since -and (Get-Date) -lt $deadline) { Start-Sleep -Milliseconds 300 }
    if ((Get-AnswerCount) -le $Since) { throw "No answer within $Seconds s: see $workerLog." }
    $script:answeredAt = Get-Date
    Start-Sleep -Seconds 3                          # the reply reaches the screen, the trace is written
}
function Save-Screen([string]$Role, [string]$Name) {
    & (Join-Path $repo 'lab\tools\Save-VMScreen.ps1') -Vm $L.Vms[$Role].Name -Path (Join-Path $Out $Name)
}
function Get-Traces {
    @(Invoke-Guest -Role FS -ScriptBlock {
        Get-ChildItem C:\fileask\logs -Filter 'trace-*.json' | Sort-Object Name |
            ForEach-Object { [pscustomobject]@{ Name = $_.Name; Text = [IO.File]::ReadAllText($_.FullName) } }
    })
}
function Wait-Agent {
    $deadline = (Get-Date).AddMinutes(3)
    while ((Get-Date) -lt $deadline) {
        try {
            $h = Invoke-RestMethod -Uri "$agentUrl/api/health" -TimeoutSec 5
            if ($h.ready -and $null -ne $h.worker_seen_s -and $h.worker_seen_s -lt 25) { return }
        } catch { }
        Start-Sleep -Seconds 2
    }
    throw 'The agent did not come back ready, with the worker connected.'
}

# --- -Record: each PC films its own screen (ffmpeg inside the PC, in the person's session; nothing on this PC) -------
$recRoles = @('CL', 'CL3')
$marks = New-Object System.Collections.ArrayList
function Mark([string]$Name, [string]$Edge, [datetime]$At = (Get-Date)) {
    [void]$marks.Add([ordered]@{ scene = $Name; edge = $Edge; utc = $At.ToUniversalTime().ToString('o') })
}
function Install-Recorder([string]$Role, [string]$Ffmpeg) {
    $s = New-PSSession -VMName $L.Vms[$Role].Name -Credential (Get-LabAdmin -Local -Role $Role)
    try {
        Invoke-Command -Session $s -ScriptBlock {
            New-Item -ItemType Directory -Force -Path C:\FileLab\rec | Out-Null
            Get-ChildItem C:\FileLab\rec -File | ForEach-Object { [IO.File]::Delete($_.FullName) }
        }
        if (-not (Invoke-Command -Session $s -ScriptBlock { Test-Path C:\FileLab\ffmpeg.exe })) {
            Copy-Item -LiteralPath $Ffmpeg -Destination C:\FileLab\ffmpeg.exe -ToSession $s
        }
        $cmd = 'cmd /c C:\FileLab\ffmpeg.exe -hide_banner -y -f gdigrab -framerate 15 -draw_mouse 0 -i desktop -c:v libx264 -preset ultrafast -tune zerolatency -crf 18 -g 30 -pix_fmt yuv420p -flush_packets 1 -f mpegts C:\FileLab\rec\screen.ts 2> C:\FileLab\rec\ffmpeg.log'
        Invoke-Command -Session $s -ArgumentList $cmd, "CONTOSO\$($who[$Role])" -ScriptBlock {
            param($cmd, $user)
            Set-Content -LiteralPath C:\FileLab\rec\rec.vbs -Value "CreateObject(""WScript.Shell"").Run ""$cmd"", 0, False" -Encoding ASCII
            $a = New-ScheduledTaskAction -Execute 'wscript.exe' -Argument 'C:\FileLab\rec\rec.vbs'
            $p = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited
            Register-ScheduledTask -TaskName 'fileask-record' -Action $a -Principal $p -Force | Out-Null
        }
    } finally { Remove-PSSession $s }
}
function Start-Recorders {
    $info = @{}
    foreach ($r in $recRoles) {       # this PC's clock against the PC's, so a moment here maps to a frame there
        $h1 = (Get-Date).ToUniversalTime()
        $g = Invoke-Guest -Role $r -Credential (Get-LabAdmin -Local -Role $r) -ScriptBlock { [DateTime]::UtcNow }
        $h2 = (Get-Date).ToUniversalTime()
        $info[$r] = @{ offset_s = ($g - $h1.AddTicks(($h2 - $h1).Ticks / 2)).TotalSeconds }
    }
    foreach ($r in $recRoles) { Invoke-Guest -Role $r -Credential (Get-LabAdmin -Local -Role $r) -ScriptBlock { Start-ScheduledTask -TaskName 'fileask-record' } }
    Start-Sleep -Seconds 3
    $info
}
function Stop-Recorders([hashtable]$Info, [string]$Raw) {
    New-Item -ItemType Directory -Force -Path $Raw | Out-Null
    foreach ($r in $recRoles) {
        $log = Invoke-Guest -Role $r -Credential (Get-LabAdmin -Local -Role $r) -ScriptBlock {
            Get-Process ffmpeg -ErrorAction SilentlyContinue | Stop-Process -Force
            Start-Sleep -Seconds 2
            Get-Content C:\FileLab\rec\ffmpeg.log -Raw -ErrorAction SilentlyContinue
        }
        if ($log -match 'start:\s*([0-9]+\.[0-9]+)') { $Info[$r].first_frame_unix = [double]$Matches[1] } else { Say "  no start time in $r's ffmpeg log" Yellow }
        $s = New-PSSession -VMName $L.Vms[$r].Name -Credential (Get-LabAdmin -Local -Role $r)
        try { Copy-Item -Path C:\FileLab\rec\screen.ts -Destination (Join-Path $Raw "$r.ts") -FromSession $s -Force } finally { Remove-PSSession $s }
        $Info[$r].file = "$r.ts"
        Say ("  {0}: {1:N0} MB of its own screen" -f $L.Vms[$r].Hostname, ((Get-Item (Join-Path $Raw "$r.ts")).Length / 1MB))
    }
}

foreach ($r in $who.Keys) {
    if ((Get-ClientSessions -Role $r) -notmatch [regex]::Escape($who[$r])) { throw "$($who[$r]) is not signed in at $($L.Vms[$r].Hostname): run .\demo.ps1 -Start -NoConsole first." }
    Key $r 0x10                                     # Shift: wakes a sleeping screen
    $locked = Invoke-Guest -Role $r -Credential (Get-LabAdmin -Local -Role $r) -ScriptBlock { [bool](Get-Process LogonUI -ErrorAction SilentlyContinue) }
    if ($locked) { throw "$($L.Vms[$r].Hostname) is at its lock screen. Restart the demo (.\demo.ps1 -Stop, then -Start -NoConsole)." }
}
Say 'Warming the models ...' Cyan
$ka = if ($env:FILEASK_KEEP_ALIVE) { $env:FILEASK_KEEP_ALIVE } else { '90m' }
try {
    Invoke-RestMethod -Uri 'http://localhost:11434/api/embed' -Method Post -ContentType 'application/json' -TimeoutSec 120 `
        -Body (@{ model = 'bge-m3'; input = @('warm up'); keep_alive = $ka } | ConvertTo-Json) | Out-Null
    Invoke-RestMethod -Uri 'http://localhost:11434/api/chat' -Method Post -ContentType 'application/json' -TimeoutSec 180 `
        -Body (@{ model = 'gemma4:e4b-it-qat'; stream = $false; keep_alive = $ka; options = @{ num_predict = 1 }; messages = @(@{ role = 'user'; content = 'ok' }) } | ConvertTo-Json -Depth 4) | Out-Null
} catch { Say "  (warm-up: $($_.Exception.Message))" Yellow }

$rec = $null
if ($Record) {
    Say 'Recorders into CLIENT1 and CLIENT3 ...' Cyan
    $py = if ($env:FILEASK_PYTHON) { $env:FILEASK_PYTHON } else { Join-Path $L.CacheRoot 'venv\Scripts\python.exe' }
    $ffmpeg = & $py -c "import imageio_ffmpeg; print(imageio_ffmpeg.get_ffmpeg_exe())"
    foreach ($r in $recRoles) { Install-Recorder $r $ffmpeg }
    $rec = Start-Recorders
    Say 'Recording.' Green
}
$yousef = $null
for ($attempt = 1; $attempt -le 3 -and -not $yousef; $attempt++) {
    Say "Attempt $($attempt): the agent restarted, so Yousef's question comes on a new connection ..." Cyan
    Invoke-Guest -Role FS -ScriptBlock {
        [IO.File]::Delete('C:\fileask\logs\trace-on')
        Get-ChildItem C:\fileask\logs -Filter 'trace-*.json' | ForEach-Object { [IO.File]::Delete($_.FullName) }
        Get-Process python -ErrorAction SilentlyContinue | Where-Object { $_.Path -like 'C:\fileask\python\*' } | Stop-Process -Force
    }
    Start-Sleep -Seconds 5
    Wait-Agent
    Say '  two whole questions on CLIENT2 first: every model back on the card ...'
    foreach ($warm in $Warm) {                      # a 'where' question warms the reranker's bigger batch
        $n0 = Get-AnswerCount
        Type-Question 'CL2' $warm
        Key 'CL2' 0x0D
        Wait-NewAnswer $n0 90
    }
    Invoke-Guest -Role FS -ScriptBlock { [IO.File]::WriteAllText('C:\fileask\logs\trace-on', '') }
    Say "  Yousef asks on CLIENT1: $Question"
    Mark 'yousef' 'typing'
    Type-Question 'CL' $Question
    Start-Sleep -Milliseconds 800
    Save-Screen 'CL' 'cl1-typed.png'
    $n0 = Get-AnswerCount
    Mark 'yousef' 'asked'
    Key 'CL' 0x0D
    Wait-NewAnswer $n0
    Mark 'yousef' 'answered' $script:answeredAt
    Save-Screen 'CL' 'cl1-answer.png'
    $t = Get-Traces | Where-Object { $_.Name -like '*-yousef.nasser.json' } | Select-Object -Last 1
    if (-not $t) { throw 'No trace of Yousef''s question on FS1: see C:\fileask\logs\agent.jsonl there.' }
    $total = ($t.Text | ConvertFrom-Json).reply.timings.server_total_s
    Say ("  on the file server: {0:N2} s" -f $total)
    if ($total -le $MaxSeconds -or $attempt -eq 3) { $yousef = $t } else { Say "  slower than $MaxSeconds s: once more." Yellow }
}
[IO.File]::WriteAllText((Join-Path $Out 'trace-yousef.json'), $yousef.Text, $utf8)

Say "Lina asks the same question on CLIENT3 ..." Cyan
$n0 = Get-AnswerCount
Mark 'lina' 'typing'
Type-Question 'CL3' $Question
Start-Sleep -Milliseconds 800
Mark 'lina' 'asked'
Key 'CL3' 0x0D
Wait-NewAnswer $n0
Mark 'lina' 'answered' $script:answeredAt
Save-Screen 'CL3' 'cl3-answer.png'
if ($Record) {
    Start-Sleep -Seconds 2
    Say 'Stopping the recorders, fetching the footage ...' Cyan
    Stop-Recorders $rec (Join-Path $Out 'rec')
    $timeline = [ordered]@{ made = (Get-Date).ToString('s'); question = $Question; recordings = $rec; marks = @($marks); people = $who }
    [IO.File]::WriteAllText((Join-Path $Out 'rec\timeline.json'), ($timeline | ConvertTo-Json -Depth 6), $utf8)
}
$lina = Get-Traces | Where-Object { $_.Name -like '*-lina.saleh.json' } | Select-Object -Last 1
if ($lina) { [IO.File]::WriteAllText((Join-Path $Out 'trace-lina.json'), $lina.Text, $utf8) } else { Say '  no trace of Lina''s question' Yellow }

Invoke-Guest -Role FS -ScriptBlock { [IO.File]::Delete('C:\fileask\logs\trace-on') }
$agentLog = Invoke-Guest -Role FS -ScriptBlock { Get-Content C:\fileask\logs\agent.jsonl -Tail 40 -Encoding UTF8 }
[IO.File]::WriteAllLines((Join-Path $Out 'agent-log.jsonl'), [string[]]$agentLog, $utf8)
[IO.File]::WriteAllLines((Join-Path $Out 'worker-log.txt'), [string[]](Get-Content -LiteralPath $workerLog -Tail 40), $utf8)
Say "Captured into $($Out): trace-yousef.json, trace-lina.json, the screens and the logs. Next: .\demo.ps1 -Stop" Green
