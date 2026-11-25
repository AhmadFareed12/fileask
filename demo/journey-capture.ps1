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

.EXAMPLE
    .\demo.ps1 -Start -NoConsole; .\demo\journey-capture.ps1; .\demo.ps1 -Stop
#>
[CmdletBinding()]
param(
    [string]$Out,
    [string]$Question = 'What minimum margin did the board approve for the Ashdod bid?',
    [double]$MaxSeconds = 2.2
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
    foreach ($warm in 'What does the welcome note on the Public share say?', 'What are the new parking rules from January?') {
        $n0 = Get-AnswerCount
        Type-Question 'CL2' $warm
        Key 'CL2' 0x0D
        Wait-NewAnswer $n0 90
    }
    Invoke-Guest -Role FS -ScriptBlock { [IO.File]::WriteAllText('C:\fileask\logs\trace-on', '') }
    Say "  Yousef asks on CLIENT1: $Question"
    Type-Question 'CL' $Question
    Start-Sleep -Milliseconds 800
    Save-Screen 'CL' 'cl1-typed.png'
    $n0 = Get-AnswerCount
    Key 'CL' 0x0D
    Wait-NewAnswer $n0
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
Type-Question 'CL3' $Question
Key 'CL3' 0x0D
Wait-NewAnswer $n0
Save-Screen 'CL3' 'cl3-answer.png'
$lina = Get-Traces | Where-Object { $_.Name -like '*-lina.saleh.json' } | Select-Object -Last 1
if ($lina) { [IO.File]::WriteAllText((Join-Path $Out 'trace-lina.json'), $lina.Text, $utf8) } else { Say '  no trace of Lina''s question' Yellow }

Invoke-Guest -Role FS -ScriptBlock { [IO.File]::Delete('C:\fileask\logs\trace-on') }
$agentLog = Invoke-Guest -Role FS -ScriptBlock { Get-Content C:\fileask\logs\agent.jsonl -Tail 40 -Encoding UTF8 }
[IO.File]::WriteAllLines((Join-Path $Out 'agent-log.jsonl'), [string[]]$agentLog, $utf8)
[IO.File]::WriteAllLines((Join-Path $Out 'worker-log.txt'), [string[]](Get-Content -LiteralPath $workerLog -Tail 40), $utf8)
Say "Captured into $($Out): trace-yousef.json, trace-lina.json, the screens and the logs. Next: .\demo.ps1 -Stop" Green
