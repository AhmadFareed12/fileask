<#
.SYNOPSIS
    Opens the fileask playground in your browser: ask the lab's file server questions as any of Contoso's people,
    side by side, in English, Hebrew or Arabic. Ctrl+C in this window stops it.

.EXAMPLE
    .\play.ps1            # permissions from FS1's exported ACLs (the lab can stay off)
    .\play.ps1 -Live      # also opens every result over SMB as the person: starts the lab (~2 min), and puts it back at the end
#>
param([switch]$Live, [int]$Port = 8765)
$py = 'G:\Lab\cache\fileask\venv\Scripts\python.exe'
$env:PYTHONIOENCODING = 'utf-8'
$args2 = @('--port', $Port)
if ($Live) {
    Import-Module (Join-Path $PSScriptRoot 'lab\lib\FileLab.psm1') -DisableNameChecking -Force
    Start-Lab
    $args2 += '--live'
}
try {
    & $py (Join-Path $PSScriptRoot 'app\server.py') @args2
} finally {
    if ($Live) { Restore-Lab }
}
