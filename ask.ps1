<#
.SYNOPSIS
    Ask the lab's file server a question, as one (or several) of Contoso's people.

.EXAMPLE
    .\ask.ps1 "Where is that blueprint that was referring to speakers?" yousef.nasser,lina.saleh
    .\ask.ps1 "Is there a picture of the horn speakers?" mike.turner
    .\ask.ps1 "איפה אישור ההעסקה של חנה רוזן?" dana.levi,hana.rosen
    .\ask.ps1 "What does Omar earn?" lina.saleh -Live      # also opens every result over SMB as the person (starts the lab, ~2 min)

.NOTES
    The people:
      dana.levi      HR manager               omar.haddad    finance controller
      noa.cohen      legal counsel            sami.khoury    account executive (sales)
      rachel.adler   CEO                      yousef.nasser  project manager
      mike.turner    site engineer, outside contractor
      lina.saleh     marketing intern (Public and her own folder, almost nothing else)
      avi.mizrahi    IT helpdesk (sees more than he should: a trap)
      hana.rosen     account manager, Haifa branch (Hebrew, Arabic, English)
    Without -Live, who may read what comes from FS1's real permissions (the exported snapshot); -Live adds the check
    that opens each file as the person. Questions in English, Hebrew or Arabic.
#>
param(
    [Parameter(Mandatory = $true, Position = 0)][string]$Question,
    [Parameter(Position = 1)][string[]]$People = @('yousef.nasser'),
    [switch]$Live,
    [string]$Model = 'gemma4:e4b-it-qat'
)
$cache = $(if ($env:FILEASK_CACHE) { $env:FILEASK_CACHE } elseif (Test-Path 'G:\Lab\cache\fileask') { 'G:\Lab\cache\fileask' } else { Join-Path $PSScriptRoot 'data' })
$py = if ($env:FILEASK_PYTHON) { $env:FILEASK_PYTHON } else { Join-Path $cache 'venv\Scripts\python.exe' }
$env:PYTHONIOENCODING = 'utf-8'
$extra = @()
if ($Live) {
    Import-Module (Join-Path $PSScriptRoot 'lab\lib\FileLab.psm1') -DisableNameChecking -Force
    Start-Lab
    $extra = @('--live')
}
try {
    & $py (Join-Path $PSScriptRoot 'eval\demo.py') $Question ($People -join ',') --model $Model @extra 2>&1 |
        Where-Object { $_ -notmatch 'Loading weights|HF_TOKEN|Redirects are currently' }
} finally {
    if ($Live) { Restore-Lab }
}
