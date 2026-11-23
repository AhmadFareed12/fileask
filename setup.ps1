<#
.SYNOPSIS
    Sets up the fileask prototype on this PC, the quick way, without the Hyper-V lab:
    a Python environment, the local models, Contoso's documents (about 500 files, in English, Hebrew and Arabic) and the
    search index. Then run .\play.ps1. Permissions come from the manifest until you build the lab (QUICKSTART.md).

.EXAMPLE
    .\setup.ps1                              # data in data\ inside the repo (or FILEASK_CACHE if set)
    .\setup.ps1 -Cache D:\fileask-data       # anywhere; then set FILEASK_CACHE=D:\fileask-data before play.ps1
    .\setup.ps1 -Big                         # also the better reader, Qwen3.6 35B (18 GB)
#>
param(
    [string]$Cache = $(if ($env:FILEASK_CACHE) { $env:FILEASK_CACHE } elseif (Test-Path 'G:\Lab\cache\fileask') { 'G:\Lab\cache\fileask' } else { Join-Path $PSScriptRoot 'data' }),
    [switch]$Big,
    [switch]$SkipIndex
)
$ErrorActionPreference = 'Stop'
$repo = $PSScriptRoot
$auto = $(if (Test-Path 'G:\Lab\cache\fileask') { 'G:\Lab\cache\fileask' } else { Join-Path $PSScriptRoot 'data' })   # where play.ps1 looks without FILEASK_CACHE
function Step([string]$t) { Write-Host "`n== $t" -ForegroundColor Cyan }
function Fail([string]$t) { Write-Host $t -ForegroundColor Red; exit 1 }
$t0 = Get-Date

Step 'Checking what this needs'
$base = $null
foreach ($c in @('py -3', 'python')) {
    try { $v = & ([scriptblock]::Create("$c -c `"import sys; print(sys.version_info[:2] >= (3, 11), sys.executable)`"")) 2>$null } catch { $v = $null }
    if ($v -and $v -match '^True (.+)$') { $base = $Matches[1].Trim(); break }
}
if (-not $base) { Fail 'Python 3.11 or newer is needed: https://www.python.org/downloads/ (tick "Add to PATH").' }
Write-Host "  Python: $base"
if (-not (Get-Command ollama -ErrorAction SilentlyContinue)) { Fail 'Ollama is needed: https://ollama.com/download' }
try { Invoke-RestMethod http://localhost:11434/api/tags -TimeoutSec 5 | Out-Null } catch { Fail 'Ollama is installed but not running: start the Ollama app, then run this again.' }
Write-Host "  Ollama: $(ollama --version)"
$soffice = if ($env:FILEASK_SOFFICE) { $env:FILEASK_SOFFICE } else { 'C:\Program Files\LibreOffice\program\soffice.exe' }
if (-not (Test-Path $soffice)) { Fail "LibreOffice is needed to build the PDFs: https://www.libreoffice.org/download/ (or set FILEASK_SOFFICE to soffice.exe)." }
Write-Host "  LibreOffice: $soffice"
$gpu = $null
try { $gpu = (nvidia-smi --query-gpu=name,memory.total --format=csv,noheader 2>$null | Select-Object -First 1) } catch {}
Write-Host ("  GPU: " + $(if ($gpu) { $gpu } else { 'none found; everything will run on the CPU, slowly (see QUICKSTART.md)' }))

Step "Python environment in $Cache\venv"
New-Item -ItemType Directory -Force $Cache | Out-Null
$env:FILEASK_CACHE = $Cache
$py = Join-Path $Cache 'venv\Scripts\python.exe'
if (-not (Test-Path $py)) { & $base -m venv (Join-Path $Cache 'venv'); if ($LASTEXITCODE) { Fail 'Could not create the Python environment.' } }
& $py -m pip install --quiet --disable-pip-version-check --upgrade pip
$torchIndex = if ($gpu) { 'https://download.pytorch.org/whl/cu128' } else { 'https://download.pytorch.org/whl/cpu' }
& $py -m pip install --quiet --disable-pip-version-check torch --index-url $torchIndex
& $py -m pip install --quiet --disable-pip-version-check -r (Join-Path $repo 'requirements.txt')
if ($LASTEXITCODE) { Fail 'Installing the Python packages failed (see above).' }

Step 'Local models (Ollama)'
$models = @('bge-m3', 'gemma4:e4b-it-qat', 'qwen3.5:2b-q4_K_M')
foreach ($m in $models) { Write-Host "  $m"; ollama pull $m | Out-Null; if ($LASTEXITCODE) { Fail "ollama pull $m failed." } }
if ($Big) {
    Write-Host '  Qwen3.6 35B (18 GB)'
    ollama pull hf.co/unsloth/Qwen3.6-35B-A3B-GGUF:UD-IQ4_XS | Out-Null
    ollama cp hf.co/unsloth/Qwen3.6-35B-A3B-GGUF:UD-IQ4_XS qwen3.6:35b-a3b-iq4xs | Out-Null
}

Step "Contoso's documents (public sources are downloaded once and cached)"
$env:PYTHONIOENCODING = 'utf-8'
& $py (Join-Path $repo 'lab\docs\build_corpus.py') --company (Join-Path $repo 'lab\company.json') --cache $Cache --manifest (Join-Path $repo 'lab\manifest')
if ($LASTEXITCODE) { Fail 'Building the documents failed (see above).' }

if (-not $SkipIndex) {
    Step 'The search index (pictures and scans are read by the local models; minutes with a GPU, hours without)'
    & $py (Join-Path $repo 'eval\run_retrieval.py') --rebuild --pipelines rerank-bge
    if ($LASTEXITCODE) { Fail 'Building the index failed (see above).' }
}

Step ("Done in {0:N0} minutes" -f ((Get-Date) - $t0).TotalMinutes)
if ($Cache -ne $auto) { Write-Host "Before each run, in this window or for good:`n  `$env:FILEASK_CACHE = '$Cache'`n  setx FILEASK_CACHE `"$Cache`"" }
Write-Host 'Now: .\play.ps1   (opens the playground in your browser)'
