<#
.SYNOPSIS
    Installs the fileask file agent on FS1 and starts it, as SYSTEM, on port 8080. Idempotent: run it after Start-Lab
    (Restore-Lab returns FS1 to "ready", which has no agent).

.DESCRIPTION
    What goes to FS1 (Server Core, no internet), over PowerShell Direct, into C:\fileask (SYSTEM and Administrators only):
      python\   the embeddable CPython 3.14.4 from python.org, with the numpy, pillow and pypdfium2 wheels unpacked
      app\      agent\ (the agent, its Windows sign-in code, the page) and the four fileask modules it uses
      data\     the index, copied from this PC (G:\Lab\cache\fileask\index-bge-m3), and the ACL snapshot. In production
                the agent would build the index on the file server itself, with the GPU box's help.
      secret\   the GPU worker's shared secret (the copy on this PC is a DPAPI file under C:\Lab\vm\fileask-agent)
    Then: a firewall rule for the port, and a scheduled task that runs the agent as SYSTEM at startup (SYSTEM can accept
    Kerberos for HTTP/fs1 with the computer account's key, impersonate people and read the shares).

    The bundles are built once under G:\Lab\cache\fileask\agent-dist and copied only when FS1 lacks them.

.EXAMPLE
    Start-Lab; .\Install-Agent.ps1
#>
[CmdletBinding()]
param([int]$Port = 8080)
$ErrorActionPreference = 'Stop'
Import-Module (Join-Path $PSScriptRoot '..\lib\FileLab.psm1') -Force -DisableNameChecking
Add-Type -AssemblyName System.IO.Compression.FileSystem
$L = Get-LabConfig
$repo = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$dist = Join-Path $L.CacheRoot 'agent-dist'
$pyVer = '3.14.4'
$wheels = 'numpy==2.5.5', 'pillow==13.0.0', 'pypdfium2==5.15.2'      # the versions in this PC's venv
$index = Join-Path $L.CacheRoot 'index-bge-m3'
$snapshot = Join-Path $L.CacheRoot 'acl-snapshot.json'
$keyFile = Join-Path $L.SecretRoot 'fileask-agent\worker-key.xml'
$t0 = Get-Date
New-Item -ItemType Directory -Force -Path $dist | Out-Null

function Get-Sha([string]$Path) { (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.Substring(0, 16) }
function New-Zip([string]$Folder, [string]$Zip) {
    if (Test-Path -LiteralPath $Zip) { [IO.File]::Delete($Zip) }
    [IO.Compression.ZipFile]::CreateFromDirectory($Folder, $Zip, [IO.Compression.CompressionLevel]::Fastest, $false)
}
function Reset-Dir([string]$Path) {
    if (Test-Path -LiteralPath $Path) { [IO.Directory]::Delete($Path, $true) }
    New-Item -ItemType Directory -Force -Path $Path | Out-Null
}

# --- 1. The runtime: embeddable Python + wheels -------------------------------------------------------------------
$runtime = Join-Path $dist "runtime-$pyVer.zip"
if (-not (Test-Path -LiteralPath $runtime)) {
    Say "Building the Python runtime for FS1 ($pyVer, embeddable) ..." Cyan
    $pyZip = Join-Path $dist "python-$pyVer-embed-amd64.zip"
    if (-not (Test-Path -LiteralPath $pyZip)) { Invoke-WebRequest -UseBasicParsing "https://www.python.org/ftp/python/$pyVer/python-$pyVer-embed-amd64.zip" -OutFile $pyZip }
    $whl = Join-Path $dist 'wheels'
    if (@(Get-ChildItem -LiteralPath $whl -Filter *.whl -ErrorAction SilentlyContinue).Count -lt $wheels.Count) {
        & (Join-Path $L.CacheRoot 'venv\Scripts\python.exe') -m pip download --disable-pip-version-check --only-binary=:all: --platform win_amd64 `
            --python-version 3.14 --implementation cp --abi cp314 --abi abi3 --abi none @wheels -d $whl
        if ($LASTEXITCODE) { throw 'pip download failed.' }
    }
    $stage = Join-Path $dist 'stage-runtime'
    Reset-Dir $stage
    [IO.Compression.ZipFile]::ExtractToDirectory($pyZip, $stage)
    $site = Join-Path $stage 'Lib\site-packages'
    New-Item -ItemType Directory -Force -Path $site | Out-Null
    foreach ($w in Get-ChildItem -LiteralPath $whl -Filter *.whl) { [IO.Compression.ZipFile]::ExtractToDirectory($w.FullName, $site) }
    # sys.path for the embeddable Python: its own zip, site-packages, the agent's code
    [IO.File]::WriteAllLines((Join-Path $stage 'python314._pth'), [string[]]@('python314.zip', '.', 'Lib\site-packages', 'C:\fileask\app', 'import site'))
    New-Zip $stage $runtime
    [IO.Directory]::Delete($stage, $true)
}

# --- 2. The app: the agent and the fileask modules it uses --------------------------------------------------------
$stage = Join-Path $dist 'stage-app'
Reset-Dir $stage
New-Item -ItemType Directory -Force -Path "$stage\agent", "$stage\fileask" | Out-Null
foreach ($f in 'fileagent.py', 'winauth.py', 'app.html') { Copy-Item -LiteralPath (Join-Path $repo "agent\$f") -Destination "$stage\agent\" }
foreach ($f in '__init__.py', 'acl.py', 'search.py', 'textnorm.py') { Copy-Item -LiteralPath (Join-Path $repo "fileask\$f") -Destination "$stage\fileask\" }
$app = Join-Path $dist 'app.zip'
New-Zip $stage $app
[IO.Directory]::Delete($stage, $true)

# --- 3. The data: the index and the ACL snapshot ------------------------------------------------------------------
$data = Join-Path $dist 'data.zip'
$newest = @(Get-ChildItem -LiteralPath $index -File) + @(Get-Item -LiteralPath $snapshot) | Sort-Object LastWriteTime | Select-Object -Last 1
if (-not (Test-Path -LiteralPath $data) -or (Get-Item -LiteralPath $data).LastWriteTime -lt $newest.LastWriteTime) {
    Say 'Bundling the index and the ACL snapshot ...' Cyan
    $stage = Join-Path $dist 'stage-data'
    Reset-Dir $stage
    New-Item -ItemType Directory -Force -Path "$stage\index" | Out-Null
    Copy-Item -Path (Join-Path $index '*') -Destination "$stage\index\"
    Copy-Item -LiteralPath $snapshot -Destination "$stage\acl-snapshot.json"
    New-Zip $stage $data
    [IO.Directory]::Delete($stage, $true)
}

# --- 4. The worker's secret: DPAPI on this PC ---------------------------------------------------------------------
if (-not (Test-Path -LiteralPath $keyFile)) {
    $bytes = New-Object byte[] 32
    [Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
    $hex = -join ($bytes | ForEach-Object { $_.ToString('x2') })
    New-Item -ItemType Directory -Force -Path (Split-Path -Parent $keyFile) | Out-Null
    New-Object PSCredential('fileask-worker', (ConvertTo-SecureString $hex -AsPlainText -Force)) | Export-Clixml -LiteralPath $keyFile
    $hex = $null
    Say "New worker secret (DPAPI): $keyFile"
}
$secret = (Import-Clixml -LiteralPath $keyFile).GetNetworkCredential().Password

# --- 5. Onto FS1 --------------------------------------------------------------------------------------------------
$want = [ordered]@{ runtime = Get-Sha $runtime; app = Get-Sha $app; data = Get-Sha $data }
$s = New-PSSession -VMName $L.Vms.FS.Name -Credential (Get-LabAdmin)
try {
    $have = Invoke-Command -Session $s -ScriptBlock {
        # stop a running agent first; C:\fileask is SYSTEM and Administrators only (the index is as sensitive as the shares)
        Get-ScheduledTask -TaskName 'fileask agent' -ErrorAction SilentlyContinue | Stop-ScheduledTask -ErrorAction SilentlyContinue
        Get-Process python -ErrorAction SilentlyContinue | Where-Object { $_.Path -like 'C:\fileask\*' } | Stop-Process -Force
        Start-Sleep -Milliseconds 500
        if (-not (Test-Path C:\fileask)) {
            New-Item -ItemType Directory -Path C:\fileask | Out-Null
            icacls C:\fileask /inheritance:r /grant:r '*S-1-5-18:(OI)(CI)F' '*S-1-5-32-544:(OI)(CI)F' | Out-Null
        }
        New-Item -ItemType Directory -Force -Path C:\fileask\inbox, C:\fileask\logs, C:\fileask\secret | Out-Null
        $h = @{}
        foreach ($n in 'runtime', 'app', 'data') { $m = "C:\fileask\$n.sha"; $h[$n] = if (Test-Path $m) { (Get-Content $m -Raw).Trim() } else { '' } }
        $h
    }
    $copied = @()
    foreach ($n in 'runtime', 'app', 'data') {
        if ($have[$n] -eq $want[$n]) { continue }
        $zip = @{ runtime = $runtime; app = $app; data = $data }[$n]
        $dir = @{ runtime = 'python'; app = 'app'; data = 'data' }[$n]
        Copy-Item -LiteralPath $zip -Destination "C:\fileask\inbox\$n.zip" -ToSession $s
        Invoke-Command -Session $s -ArgumentList $n, $dir, $want[$n] -ScriptBlock {
            param($n, $dir, $sha)
            Add-Type -AssemblyName System.IO.Compression.FileSystem
            $target = "C:\fileask\$dir"
            if (Test-Path $target) { [IO.Directory]::Delete($target, $true) }
            [IO.Compression.ZipFile]::ExtractToDirectory("C:\fileask\inbox\$n.zip", $target)
            Remove-Item "C:\fileask\inbox\$n.zip" -Force
            Set-Content "C:\fileask\$n.sha" $sha
        }
        $copied += "$n ($([math]::Round((Get-Item -LiteralPath $zip).Length / 1MB, 1)) MB)"
    }
    Say "Copied to FS1: $(if ($copied) { $copied -join ', ' } else { 'nothing, all current' })."

    $out = Invoke-Command -Session $s -ArgumentList $Port, $secret -ScriptBlock {
        param($port, $secret)
        # the secret: a file only SYSTEM and Administrators may read
        icacls C:\fileask\secret /inheritance:r /grant:r '*S-1-5-18:(OI)(CI)F' '*S-1-5-32-544:(OI)(CI)F' | Out-Null
        [IO.File]::WriteAllText('C:\fileask\secret\worker.key', $secret)
        $cfg = [ordered]@{ port = $port; server = 'FS1'; index = 'C:\fileask\data\index'; snapshot = 'C:\fileask\data\acl-snapshot.json'
                           worker_key = 'C:\fileask\secret\worker.key'; logs = 'C:\fileask\logs' }
        [IO.File]::WriteAllText('C:\fileask\agent.json', ($cfg | ConvertTo-Json))
        # the port, open on FS1 only
        Get-NetFirewallRule -DisplayName 'fileask agent' -ErrorAction SilentlyContinue | Remove-NetFirewallRule
        New-NetFirewallRule -DisplayName 'fileask agent' -Direction Inbound -Protocol TCP -LocalPort $port -Action Allow -Profile Any | Out-Null
        # the agent, as SYSTEM, at startup and now; started again within 3 s if it ever exits (a service would do the same)
        $cmd = "/c set PYTHONIOENCODING=utf-8&& for /l %i in (0,0,1) do (C:\fileask\python\python.exe -u C:\fileask\app\agent\fileagent.py --config C:\fileask\agent.json >> C:\fileask\logs\console.log 2>&1 & ping -n 4 127.0.0.1 >nul)"
        $action = New-ScheduledTaskAction -Execute 'cmd.exe' -Argument $cmd -WorkingDirectory 'C:\fileask'
        $principal = New-ScheduledTaskPrincipal -UserId 'SYSTEM' -LogonType ServiceAccount -RunLevel Highest
        $settings = New-ScheduledTaskSettingsSet -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1) -Priority 4 -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
        Register-ScheduledTask -TaskName 'fileask agent' -Action $action -Trigger (New-ScheduledTaskTrigger -AtStartup) -Principal $principal -Settings $settings -Force | Out-Null
        Start-ScheduledTask -TaskName 'fileask agent'
        $deadline = (Get-Date).AddMinutes(3); $h = $null
        while ((Get-Date) -lt $deadline) {
            try { $h = Invoke-RestMethod -Uri "http://localhost:$port/api/health" -TimeoutSec 5; if ($h.ready) { break } } catch { }
            Start-Sleep -Milliseconds 500
        }
        $py = & C:\fileask\python\python.exe -c "import sys, numpy, PIL, pypdfium2, importlib.metadata as m; print('Python', sys.version.split()[0], *[f'{p} {m.version(p)}' for p in ('numpy', 'pillow', 'pypdfium2')])" 2>&1
        [pscustomobject]@{ Health = $h; Python = "$py"; Console = (Get-Content C:\fileask\logs\console.log -Tail 5 -ErrorAction SilentlyContinue) -join "`n" }
    }
} finally { Remove-PSSession $s; $secret = $null }
if (-not $out.Health -or -not $out.Health.ready) { throw "The agent did not come up on FS1. Its console: $($out.Console)" }
Say "FS1: $($out.Python)"
Say ("The file agent runs on FS1 as SYSTEM: http://fs1:{0}/ (from the lab network: http://{1}:{0}/), in {2:N0} s." -f $Port, $L.Vms.FS.Ip, ((Get-Date) - $t0).TotalSeconds) Green
