<#
.SYNOPSIS
    The endpoint test in one command: the employee's PC, the file server and the GPU box, as in docs\DEPLOY.md.
      1. DC1 and FS1 start (the lab), then CLIENT1, the employee's PC;
      2. the file agent is installed on FS1 and runs there as SYSTEM (port 8080);
      3. the GPU worker starts on this PC and connects out to the agent (nothing listens here);
      4. CLIENT1's console opens (VMConnect). Sign in as one of Contoso's people and double-click "Ask Contoso".
    Press Enter (or Ctrl+C) and everything goes back to "ready": the worker stops, all three VMs are switched off at
    their checkpoints.

.EXAMPLE
    .\endpoint.ps1                        # run it; Enter puts everything back
    .\endpoint.ps1 -SignIn yousef.nasser  # (in another window) signs Yousef in at CLIENT1's console and opens the app
    .\endpoint.ps1 -Start                 # start everything and return; later: .\endpoint.ps1 -Stop
    .\endpoint.ps1 -Status
#>
[CmdletBinding(DefaultParameterSetName = 'Run')]
param(
    [Parameter(ParameterSetName = 'Start')][switch]$Start,
    [Parameter(ParameterSetName = 'Stop')][switch]$Stop,
    [Parameter(ParameterSetName = 'Status')][switch]$Status,
    [Parameter(ParameterSetName = 'SignIn')][string]$SignIn,
    [Parameter(ParameterSetName = 'Run')][Parameter(ParameterSetName = 'Start')][switch]$NoConsole,
    [Parameter(ParameterSetName = 'Run')][Parameter(ParameterSetName = 'Start')][string]$Model = 'gemma4:e4b-it-qat'
)
$ErrorActionPreference = 'Stop'
Import-Module (Join-Path $PSScriptRoot 'lab\lib\FileLab.psm1') -Force -DisableNameChecking
$L = Get-LabConfig
$py = if ($env:FILEASK_PYTHON) { $env:FILEASK_PYTHON } else { Join-Path $L.CacheRoot 'venv\Scripts\python.exe' }
$pidFile = Join-Path $L.CacheRoot 'worker.pid'
$workerLog = Join-Path $L.CacheRoot 'worker.log'
$agentUrl = "http://$($L.Vms.FS.Ip):8080"

function Stop-Worker {
    if (-not (Test-Path -LiteralPath $pidFile)) { return }
    $id = [int](Get-Content -LiteralPath $pidFile)
    $p = Get-Process -Id $id -ErrorAction SilentlyContinue
    if ($p -and $p.Path -eq $py) { Stop-Process -Id $id -Force; Say "GPU worker stopped (pid $id)." }
    [IO.File]::Delete($pidFile)
}

function Stop-Endpoint {
    Stop-Worker
    if (Get-LabVm CL) { Restore-Client }
    Restore-Lab
    Say 'DC1, FS1 and CLIENT1 are off, back at "ready".' Green
}

function Start-Endpoint {
    $t0 = Get-Date
    Say 'DC1 and FS1 ...' Cyan
    Start-Lab
    Say 'CLIENT1, the employee''s PC ...' Cyan
    Start-Client
    Say 'The file agent on FS1 ...' Cyan
    & (Join-Path $PSScriptRoot 'lab\tools\Install-Agent.ps1')
    Say 'The GPU worker on this PC (pulls jobs from the agent) ...' Cyan
    Stop-Worker
    $env:PYTHONIOENCODING = 'utf-8'
    $w = Start-Process -FilePath $py -ArgumentList '-u', (Join-Path $PSScriptRoot 'agent\worker.py'), '--agent', $agentUrl, '--model', $Model `
        -RedirectStandardOutput $workerLog -RedirectStandardError "$workerLog.err" -WindowStyle Hidden -PassThru
    Set-Content -LiteralPath $pidFile -Value $w.Id
    $deadline = (Get-Date).AddMinutes(4)
    while (-not (Select-String -LiteralPath $workerLog -Pattern 'connected to the agent' -Quiet -ErrorAction SilentlyContinue)) {
        if ($w.HasExited) { throw "The GPU worker stopped: $(Get-Content -LiteralPath "$workerLog.err" -Tail 5 -ErrorAction SilentlyContinue)" }
        if ((Get-Date) -gt $deadline) { throw "The GPU worker did not connect to $agentUrl. See $workerLog." }
        Start-Sleep -Seconds 2
    }
    Say ("Everything is up in {0:N0} s: CLIENT1 -> http://fs1:8080 (the agent on FS1, as SYSTEM) <- the GPU worker on this PC (pid {1})." -f ((Get-Date) - $t0).TotalSeconds, $w.Id) Green
    if (-not $NoConsole) { Start-Process -FilePath vmconnect.exe -ArgumentList 'localhost', $L.Vms.CL.Name }
    Say 'At CLIENT1''s console: Ctrl+Alt+Del, sign in as CONTOSO\<name> (yousef.nasser, lina.saleh, mike.turner, dana.levi, hana.rosen, ...), double-click "Ask Contoso".'
    Say 'Or let this script type it for you, from another window: .\endpoint.ps1 -SignIn yousef.nasser   (the password never leaves memory)'
}

if ($Status) {
    Get-VM -Name $L.Vms.DC.Name, $L.Vms.FS.Name, $L.Vms.CL.Name -ErrorAction SilentlyContinue | Select-Object Name, State, Uptime | Format-Table | Out-String | Write-Host
    try { $h = Invoke-RestMethod -Uri "$agentUrl/api/health" -TimeoutSec 3; Say "Agent: ready=$($h.ready), worker last seen $($h.worker_seen_s) s ago." } catch { Say 'Agent: not reachable.' Yellow }
    $id = if (Test-Path -LiteralPath $pidFile) { [int](Get-Content -LiteralPath $pidFile) } else { 0 }
    Say ("GPU worker: {0}" -f $(if ($id -and (Get-Process -Id $id -ErrorAction SilentlyContinue)) { "running (pid $id)" } else { 'not running' }))
    return
}
if ($SignIn) {
    Exit-ClientSessions | ForEach-Object { Say "  $_" }
    Start-Sleep -Seconds 8
    Send-ClientSignIn -Sam $SignIn
    Say "Signing in CONTOSO\$SignIn at CLIENT1's console ..."
    $deadline = (Get-Date).AddMinutes(2)
    while ((Get-ClientSessions) -notmatch [regex]::Escape($SignIn)) { if ((Get-Date) -gt $deadline) { throw "CONTOSO\$SignIn is not signed in; look at the console." }; Start-Sleep -Seconds 3 }
    Start-Sleep -Seconds 15
    Send-ClientRun 'C:\Users\Public\Desktop\Ask Contoso.lnk'
    Say "CONTOSO\$SignIn is signed in at CLIENT1; Ask Contoso is opening." Green
    return
}
if ($Stop) { Stop-Endpoint; return }
if ($Start) { Start-Endpoint; return }
try {
    Start-Endpoint
    Read-Host 'Press Enter to stop and put everything back at "ready"' | Out-Null
} finally {
    Stop-Endpoint
}
