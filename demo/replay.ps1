<#
.SYNOPSIS
    The "before" footage: replays a new-employee run (demo\newcomer\runs\<task>) on that person's PC, in the real File
    Explorer, at the pace the time model gives a person, with a clock in the corner. Then shows what the tool took.

.DESCRIPTION
    Needs the demo running (.\demo.ps1) with the person signed in at the PC's console. Copies replay-guest.ps1 and the
    steps into the PC (PowerShell Direct, as the PC's local administrator) and starts it in the person's own session (a
    scheduled task that runs only while they are signed in). Explorer and Edge open the files as the person, so what
    Windows refuses is refused on screen too.

    Which runs make honest footage: T3 (the CCTV scan: name searches find nothing, the scans must be opened) and T6
    (Lina, who may not open the drawing). Not T2: the agent saw names only, while Explorer shows a photo folder as
    thumbnails, so a person would likely have spotted the horn speakers sooner (RESULTS.md).

.EXAMPLE
    .\demo\replay.ps1 -Task T3                 # Yousef's CCTV hunt on CLIENT1, at a person's pace (about a minute)
    .\demo\replay.ps1 -Task T6 -Speed 4        # Lina's search on CLIENT3, four times faster (the clock still shows a person's time)
#>
[CmdletBinding()]
param(
    [ValidateSet('T1', 'T2', 'T3', 'T4', 'T5', 'T6')][string]$Task = 'T3',
    [ValidateSet('CL', 'CL2', 'CL3')][string]$Role,
    [double]$Speed = 1.0,
    [int]$Hold = 90                                  # seconds the ending stays on screen
)
$ErrorActionPreference = 'Stop'
$repo = Split-Path -Parent $PSScriptRoot
Import-Module (Join-Path $repo 'lab\lib\FileLab.psm1') -Force -DisableNameChecking
$L = Get-LabConfig
$dir = Join-Path $PSScriptRoot 'newcomer'
$tasks = Get-Content (Join-Path $dir 'tasks.json') -Raw -Encoding UTF8 | ConvertFrom-Json
$t = $tasks.$Task
$sam = $t.person
if (-not $Role) { $Role = @{ 'yousef.nasser' = 'CL'; 'mike.turner' = 'CL2'; 'lina.saleh' = 'CL3' }[$sam]; if (-not $Role) { $Role = 'CL' } }
$company = Get-Content (Join-Path $repo 'lab\company.json') -Raw -Encoding UTF8 | ConvertFrom-Json
$p = $company.people | Where-Object sam -eq $sam
$summary = (Get-Content (Join-Path $dir 'runs\summary.json') -Raw -Encoding UTF8 | ConvertFrom-Json) | Where-Object task -eq $Task   # (): one row per task, not the whole list

function Short([string]$rel) { if (-not $rel) { "\\$($L.Vms.FS.Hostname)" } else { ($rel -split '\\')[-1] } }
function Clock([double]$s) { '{0}:{1:00}' -f [int][math]::Floor($s / 60), [int][math]::Floor($s % 60) }
$viewable = '.pdf', '.jpg', '.jpeg', '.png', '.txt', '.md'
$steps = foreach ($line in Get-Content (Join-Path $dir "runs\$Task\actions.jsonl") -Encoding UTF8) {
    $r = $line | ConvertFrom-Json
    if ($r.action -notin 'open', 'search', 'view', 'find') { continue }
    $rel = [string]$r.path
    $unc = "\\$($L.Vms.FS.Hostname)" + $(if ($rel) { "\$rel" } else { '' })
    $folder = if ($rel -match '\\') { "\\$($L.Vms.FS.Hostname)\" + ($rel -replace '\\[^\\]+$', '') } else { $unc }
    $name = Short $rel
    $caption = switch ($r.action) {
        'open'   { if ($r.ok) { "Opening $name" } else { "Opening ${name}: $($r.error -replace ' You don.t currently.*$', '')" } }
        'search' { "Searching file names for `"$($r.query)`" in ${name}: " + $(if ($r.items) { "$($r.items) results" } else { 'no results' }) }
        'view'   { if ($r.ok) { "Opening $name" + $(if ($r.page -gt 1) { ", page $($r.page)" } else { '' }) } else { "Opening ${name}: Access is denied" } }
        'find'   { if ($r.ok) { "Ctrl+F `"$($r.query)`" in ${name}: on page $($r.page)" } elseif ($r.error) { "Opening ${name}: Access is denied" } else { "Ctrl+F `"$($r.query)`" in ${name}: no results" } }
    }
    [ordered]@{ kind = $r.action; path = $unc; folder = $folder; query = [string]$r.query; ok = [bool]$r.ok
                viewable = ($viewable -contains [IO.Path]::GetExtension($rel).ToLower()); caption = $caption; seconds = [double]$r.est.typical }
}
$after = $summary.after
$ending = if ($summary.outcome -eq 'found') { "Found it: $(Short $summary.path)," } else { 'Gave up,' }    # the PC adds "after <its clock>"
$cfg = [ordered]@{
    title = 'THE OLD WAY: FILE EXPLORER ONLY'; who = "$($p.given) $($p.surname)`n$($p.title), first week"
    server = $L.Vms.FS.Hostname; speed = $Speed; steps = @($steps); ending = $ending; min_search_real = 5; hold = $Hold
    found = $(if ($summary.outcome -eq 'found' -and $viewable -contains [IO.Path]::GetExtension($summary.path).ToLower()) { "\\$($L.Vms.FS.Hostname)\$($summary.path)" } else { '' })
    after = "Ask Contoso, the same question: $([math]::Round([double]$after.seconds, 1)) s"
}
$tmp = Join-Path $env:TEMP 'fileask-replay'
New-Item -ItemType Directory -Force -Path $tmp | Out-Null
[IO.File]::WriteAllText((Join-Path $tmp 'steps.json'), ($cfg | ConvertTo-Json -Depth 5), (New-Object Text.UTF8Encoding($false)))
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'replay-guest.ps1') -Destination $tmp -Force

$vm = $L.Vms[$Role].Name
$s = New-PSSession -VMName $vm -Credential (Get-LabAdmin -Local -Role $Role)
try {
    Invoke-Command -Session $s -ScriptBlock { New-Item -ItemType Directory -Force -Path C:\FileLab\replay | Out-Null }
    Copy-Item -Path (Join-Path $tmp '*') -Destination C:\FileLab\replay -ToSession $s -Force
    $res = Invoke-Command -Session $s -ArgumentList "CONTOSO\$sam" -ScriptBlock {
        param($user)
        $signedIn = @(quser 2>$null) -join "`n"
        if ($signedIn -notmatch [regex]::Escape($user.Split('\')[1])) { return "not signed in: $user" }
        Stop-ScheduledTask -TaskName 'fileask-replay' -ErrorAction SilentlyContinue      # a replay still running: stop it first
        $a = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument '-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File C:\FileLab\replay\replay-guest.ps1'
        $pr = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited
        Register-ScheduledTask -TaskName 'fileask-replay' -Action $a -Principal $pr -Force | Out-Null
        Start-ScheduledTask -TaskName 'fileask-replay'
        'started'
    }
} finally { Remove-PSSession $s }
if ($res -ne 'started') { throw "$($L.Vms[$Role].Hostname): $res. Sign the person in first: .\demo.ps1 (or .\endpoint.ps1 -SignIn $sam for CLIENT1)." }
Say ("Replaying {0} on {1} as {2}: {3} steps, about {4} at a person's pace{5}." -f $Task, $L.Vms[$Role].Hostname, $sam, @($steps).Count,
     (Clock $summary.est_typical), $(if ($Speed -ne 1) { ", shown $Speed times faster" } else { '' })) Green
