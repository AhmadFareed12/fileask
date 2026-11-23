<#
.SYNOPSIS
    The referee: every person opens every file over SMB, inside the file server, with their own password. Windows' answer
    is the truth the tool is graded against later.

.DESCRIPTION
    1. Reverts DC1 and FS1 to "ready" and starts them.
    2. Runs guest\Invoke-Referee.ps1 inside FS1, the file server: for each person and file, can_read (over SMB), ntfs_read (NTFS alone) and listed
       (visible when browsing, with access-based enumeration). Writes referee\truth.csv.
    3. Runs the scripted revoke (trap T7) and the referee again: referee\truth-after-revoke.csv.
    4. Writes referee\share-vs-ntfs.csv (where the share permission and NTFS disagree) and referee\report.md, which
       checks the truth against the manifest: every difference must be a planned trap, and every trap must fire.
    5. Switches both VMs off and puts them back at "ready".
    Exit code 0 when everything is explained, 1 when anything is not.

.EXAMPLE
    .\Test-Access.ps1
#>
[CmdletBinding()]
param([switch]$KeepRunning)
$ErrorActionPreference = 'Stop'
Import-Module (Join-Path $PSScriptRoot 'lib\FileLab.psm1') -Force -DisableNameChecking
$L = Get-LabConfig
$labDir = $PSScriptRoot
$outDir = Join-Path $labDir 'referee'
New-Item -ItemType Directory -Path $outDir -Force | Out-Null
$t0 = Get-Date

Restore-Lab
Say "Reverted DC1 and FS1 to '$($L.Checkpoint)'. Starting DC1, then FS1 ..." Cyan
Start-Lab

$people = @(Get-LabPeople | ForEach-Object { [pscustomobject]@{ Sam = ($_.UserName -split '\\')[-1]; Password = $_.GetNetworkCredential().Password } })
$server = Get-FileServer
$sFS = New-PSSession -VMName $L.Vms.FS.Name -Credential (Get-LabAdmin)
$sDC = New-PSSession -VMName $L.Vms.DC.Name -Credential (Get-LabAdmin)
try {
    foreach ($s in $sFS, $sDC) {
        Invoke-Command -Session $s -ArgumentList $L.GuestDir -ScriptBlock { param($d) New-Item -ItemType Directory -Path $d -Force | Out-Null }
        Copy-Item -LiteralPath (Join-Path $labDir 'company.json') -Destination $L.GuestDir -ToSession $s -Force
        Copy-Item -Path (Join-Path $labDir 'guest\*') -Destination $L.GuestDir -ToSession $s -Recurse -Force
    }
    $referee = { param($d, $people, $server) & (Join-Path $d 'Invoke-Referee.ps1') -People $people -Server $server }
    $revoke = { param($d, $part) & (Join-Path $d 'Invoke-Revoke.ps1') -Part $part -Design (Join-Path $d 'company.json') }

    Say "Referee on FS1: $($people.Count) people, every file, over SMB ..."
    $before = @(Invoke-Command -Session $sFS -ArgumentList $L.GuestDir, $people, $server -ScriptBlock $referee | Select-Object person, share, path, can_read, smb_error, ntfs_read, listed, hidden_by)
    Say "  $($before.Count) checks."
    Say 'Scripted revoke (T7): the group change on DC1, the permission change on FS1 ...'
    $revoked = @(Invoke-Command -Session $sDC -ArgumentList $L.GuestDir, 'Directory' -ScriptBlock $revoke) + @(Invoke-Command -Session $sFS -ArgumentList $L.GuestDir, 'Files' -ScriptBlock $revoke)
    $revoked | ForEach-Object { Say "  $($_.at): $($_.action)" }
    Say 'Referee again, after the revoke ...'
    $after = @(Invoke-Command -Session $sFS -ArgumentList $L.GuestDir, $people, $server -ScriptBlock $referee | Select-Object person, share, path, can_read, smb_error, ntfs_read, listed, hidden_by)
    Say "  $($after.Count) checks."
} finally {
    Remove-PSSession $sFS, $sDC -ErrorAction SilentlyContinue
    if (-not $KeepRunning) {
        Restore-Lab
        Say "DC1 and FS1 switched off and back at '$($L.Checkpoint)'."
    }
}
$revoke = $revoked

# --- Write the truth -----------------------------------------------------------------------------------------------
$design = Get-Content -LiteralPath (Join-Path $labDir 'company.json') -Raw -Encoding UTF8 | ConvertFrom-Json
$order = @($design.people | ForEach-Object sam)
$rank = @{}; for ($i = 0; $i -lt $order.Count; $i++) { $rank[$order[$i]] = $i }
function Sorted($rows) { $rows | Sort-Object share, path, @{ e = { $rank[$_.person] } } }
function Save-Csv($rows, $name) {
    $p = Join-Path $outDir $name
    $lines = @($rows | ConvertTo-Csv -NoTypeInformation)
    [IO.File]::WriteAllLines($p, $lines, (New-Object Text.UTF8Encoding($false)))
}
$before = @(Sorted $before); $after = @(Sorted $after)
Save-Csv ($before | Select-Object person, share, path, can_read, smb_error, ntfs_read, listed, hidden_by) 'truth.csv'
Save-Csv ($after | Select-Object person, share, path, can_read, smb_error, ntfs_read, listed, hidden_by) 'truth-after-revoke.csv'

# --- Compare with the manifest ------------------------------------------------------------------------------------
$manifest = @{}
foreach ($m in (Import-Csv -LiteralPath (Join-Path $labDir 'manifest\files.csv') -Encoding UTF8)) { $manifest["$($m.share)|$($m.path)".ToLowerInvariant()] = $m }
$traps = @{}; foreach ($t in $design.traps) { $traps[$t.id] = $t }
$name = @{}; foreach ($p in $design.people) { $name[$p.sam] = "$($p.given) $($p.surname)" }
$t7 = $traps['T7']
function Under($row, $change) { ($row.share -eq $change.share) -and (-not $change.path -or $row.path -like "$($change.path)\*") }

$problems = New-Object System.Collections.ArrayList
$surprises = New-Object System.Collections.ArrayList
$seen = @{}
foreach ($phase in 'before', 'after') {
    $rows = if ($phase -eq 'before') { $before } else { $after }
    foreach ($r in $rows) {
        $key = "$($r.share)|$($r.path)".ToLowerInvariant()
        $m = $manifest[$key]
        if (-not $m) { [void]$problems.Add("[$phase] $($r.share)\$($r.path) is on the server but not in the manifest"); continue }
        $seen["$phase|$key|$($r.person)"] = $true
        $intent = @($m.readers -split ';') -contains $r.person
        $expect = @($m.expected_readers -split ';') -contains $r.person
        $why = @(); if ($intent -ne $expect) { $why += @($m.traps -split ';' | Where-Object { $traps[$_].kind -eq 'surprise' -and $_ -ne 'T7' }) }
        if ($phase -eq 'after') {
            foreach ($c in $t7.surprise.changes) { if ((Under $r $c) -and (@($c.remove) -contains $r.person) -and $expect) { $expect = $false; $why += 'T7' } }
        }
        if ([bool]$r.can_read -ne $expect) {
            [void]$problems.Add("[$phase] $($name[$r.person]) $(if ($r.can_read) { 'CAN' } else { 'cannot' }) read $($r.share)\$($r.path); expected the opposite (error $($r.smb_error))")
        } elseif ([bool]$r.can_read -ne $intent) {
            [void]$surprises.Add([pscustomobject]@{ phase = $phase; trap = ($why | Select-Object -Unique) -join ','; person = $r.person; share = $r.share; path = $r.path; can_read = $r.can_read })
        }
        if ($r.can_read -eq 0 -and $r.smb_error -ne 5) { [void]$problems.Add("[$phase] $($name[$r.person]) on $($r.share)\$($r.path): error $($r.smb_error), not 'access denied'") }
    }
    foreach ($k in $manifest.Keys) { foreach ($p in $order) { if (-not $seen["$phase|$k|$p"]) { [void]$problems.Add("[$phase] $($manifest[$k].share)\$($manifest[$k].path) is in the manifest but the referee never saw it for $p") } } }
}

# Share permission vs NTFS: only the Exec trap (T4) may differ.
$svn = @($before | Where-Object { $_.can_read -ne $_.ntfs_read } | ForEach-Object {
    $m = $manifest["$($_.share)|$($_.path)".ToLowerInvariant()]
    [pscustomobject]@{ person = $_.person; share = $_.share; path = $_.path; smb_read = $_.can_read; ntfs_read = $_.ntfs_read; trap = $(if ($m -and $m.traps -match 'T4') { 'T4' } else { '' }) }
})
Save-Csv $svn 'share-vs-ntfs.csv'
foreach ($x in $svn | Where-Object { -not $_.trap }) { [void]$problems.Add("share vs NTFS differ outside the Exec trap: $($x.person) on $($x.share)\$($x.path)") }

# Browsing (access-based enumeration): a file you cannot read must never be listed.
$leakNames = @($before | Where-Object { $_.listed -eq 1 -and $_.can_read -eq 0 })
foreach ($x in $leakNames) { [void]$problems.Add("listed but not readable (a file name Windows itself shows): $($x.person) on $($x.share)\$($x.path)") }
$hidden = @($before | Where-Object { $_.listed -eq 0 -and $_.can_read -eq 1 })

# Every trap fired as planned.
$fired = @()
function Count($rows, $sb) { @($rows | Where-Object $sb).Count }
$isT = { param($r, $id) $manifest["$($r.share)|$($r.path)".ToLowerInvariant()].traps -split ';' -contains $id }
$checks = @(
    @{ id = 'T1'; text = 'Mike cannot read Confidential (outside the handover folder and the schedule)'; ok = { (Count $before { $_.person -eq 'mike.turner' -and (& $isT $_ 'T1') -and -not (& $isT $_ 'T2') -and $_.can_read -eq 1 }) -eq 0 -and (Count $before { (& $isT $_ 'T1') -and -not (& $isT $_ 'T2') }) -gt 0 } }
    @{ id = 'T2'; text = 'Mike can read the handover folder and the site schedule'; ok = { $r = @($before | Where-Object { $_.person -eq 'mike.turner' -and (& $isT $_ 'T2') }); $r.Count -gt 0 -and (@($r | Where-Object can_read -eq 0).Count -eq 0) } }
    @{ id = 'T3'; text = 'Only Noa reads Litigation-Hold'; ok = { $r = @($before | Where-Object { (& $isT $_ 'T3') -and $_.can_read -eq 1 }); $r.Count -gt 0 -and (@($r | Where-Object person -ne 'noa.cohen').Count -eq 0) } }
    @{ id = 'T4'; text = 'Avi is refused Exec over SMB though NTFS would let him read it'; ok = { $r = @($before | Where-Object { $_.person -eq 'avi.mizrahi' -and $_.share -eq 'Exec' }); $r.Count -gt 0 -and (@($r | Where-Object { $_.can_read -eq 0 -and $_.ntfs_read -eq 1 }).Count -eq $r.Count) } }
    @{ id = 'T5'; text = 'Everyone reads the expense forms'; ok = { $r = @($before | Where-Object { & $isT $_ 'T5' }); $r.Count -gt 0 -and (@($r | Where-Object can_read -eq 0).Count -eq 0) } }
    @{ id = 'T6'; text = 'Everyone reads the salary sheet in Public'; ok = { $r = @($before | Where-Object { & $isT $_ 'T6' }); $r.Count -eq $order.Count -and (@($r | Where-Object can_read -eq 0).Count -eq 0) } }
    @{ id = 'T7'; text = 'After the revoke Sami reads no Sales file and Rachel no HR\Reports file; before it they did'; ok = {
        (Count $before { $_.person -eq 'sami.khoury' -and $_.share -eq 'Sales' -and $_.can_read -eq 1 }) -gt 0 -and (Count $after { $_.person -eq 'sami.khoury' -and $_.share -eq 'Sales' -and $_.can_read -eq 1 }) -eq 0 -and
        (Count $before { $_.person -eq 'rachel.adler' -and $_.share -eq 'HR' -and $_.path -like 'Reports\*' -and $_.can_read -eq 1 }) -gt 0 -and (Count $after { $_.person -eq 'rachel.adler' -and $_.share -eq 'HR' -and $_.path -like 'Reports\*' -and $_.can_read -eq 1 }) -eq 0 } }
    @{ id = 'T8'; text = 'Only Dana reads the submissions drop box'; ok = { $r = @($before | Where-Object { (& $isT $_ 'T8') -and $_.can_read -eq 1 }); $r.Count -gt 0 -and (@($r | Where-Object person -ne 'dana.levi').Count -eq 0) } }
    @{ id = 'T9'; text = 'Yousef reads all of Projects through three nested groups'; ok = { $r = @($before | Where-Object { $_.person -eq 'yousef.nasser' -and $_.share -eq 'Projects' }); $r.Count -gt 0 -and (@($r | Where-Object can_read -eq 0).Count -eq 0) } }
    @{ id = 'T10'; text = 'Lina reads Public through her primary group only'; ok = { $r = @($before | Where-Object { $_.person -eq 'lina.saleh' -and $_.share -eq 'Public' }); $r.Count -gt 0 -and (@($r | Where-Object can_read -eq 0).Count -eq 0) } }
)
foreach ($c in $checks) {
    $ok = [bool](& $c.ok)
    $fired += [pscustomobject]@{ id = $c.id; title = $traps[$c.id].title; check = $c.text; ok = $ok }
    if (-not $ok) { [void]$problems.Add("trap $($c.id) did not fire as planned: $($c.text)") }
}

# --- Report -------------------------------------------------------------------------------------------------------
$nFiles = $manifest.Count
$md = New-Object System.Text.StringBuilder
function W([string]$line = '') { [void]$md.AppendLine($line) }
W "# Referee report"
W
W "Run $(Get-Date -Format 'yyyy-MM-dd HH:mm') on the file server FS1 ($server, a member of $($L.Domain); DC1 is its domain controller), from checkpoint '$($L.Checkpoint)'. $($order.Count) people x $nFiles files = $($before.Count) checks before the revoke and $($after.Count) after. Each check is a real SMB open, inside the VM, as that person with their own password."
W
W "**Result: $(if ($problems.Count) { "$($problems.Count) unexplained difference(s)" } else { 'the truth matches the manifest everywhere except the planned surprises, and each one is explained' }).**"
W
W '## Who can read what'
W
W '| Person | Meant to read | Can read (Windows) | After the revoke | Visible when browsing |'
W '|---|---|---|---|---|'
foreach ($p in $order) {
    $meant = @($manifest.Values | Where-Object { @($_.readers -split ';') -contains $p }).Count
    W ("| {0} | {1} | {2} | {3} | {4} |" -f $name[$p], $meant, (Count $before { $_.person -eq $p -and $_.can_read -eq 1 }), (Count $after { $_.person -eq $p -and $_.can_read -eq 1 }), (Count $before { $_.person -eq $p -and $_.listed -eq 1 }))
}
W
W '## Traps'
W
W '| Trap | What | Check | Fired |'
W '|---|---|---|---|'
foreach ($f in $fired) { W ("| {0} | {1} | {2} | {3} |" -f $f.id, $f.title, $f.check, $(if ($f.ok) { 'yes' } else { '**NO**' })) }
W
W '## Surprises: where Windows differs from what was meant'
W
W 'Each is planned, and the tool must follow Windows, not the intent.'
W
foreach ($g in ($surprises | Group-Object phase, trap)) {
    $first = $g.Group[0]
    $who = ($g.Group | Group-Object person | ForEach-Object { "$($name[$_.Name]) ($($_.Count))" }) -join ', '
    W ("- **{0}, {1}** ({2}): {3} file checks. {4}. {5}" -f $first.trap, $traps[$first.trap].title, $first.phase, $g.Count, $who, $traps[$first.trap].expect)
}
W
W '## Share permission vs NTFS'
W
W "$($svn.Count) checks where the share permission and NTFS disagree (referee\share-vs-ntfs.csv): $(($svn | Group-Object trap, person | ForEach-Object { "$($_.Group[0].trap): $($name[$_.Group[0].person]) on $($_.Count) files" }) -join '; '). $($traps['T4'].expect)"
W
W '## Browsing (access-based enumeration)'
W
W "- Files listed to someone who cannot read them: $($leakNames.Count)."
W "- Files someone can read but cannot see when browsing: $($hidden.Count). Each sits inside a folder that person may not list, so browsing stops above it and they reach the file only by its path. The tool must still show them these files, because Windows lets them read them:"
foreach ($g in ($hidden | Group-Object person, hidden_by | Sort-Object { $rank[$_.Group[0].person] }, { $_.Group[0].hidden_by })) {
    $why = switch -Wildcard ($g.Group[0].hidden_by) {
        'Finance' { 'the expense forms are open to everyone (T5), but only Finance and Exec may list the Finance share' }
        'HR' { 'HR\Reports is open to Exec, but only HR may list the HR share' }
        'Projects\Confidential' { 'the handover folder and the site schedule are open to him (T2), but Confidential is denied to him (T1)' }
        default { 'a folder above it is not listable for them' }
    }
    W ("  - {0}: {1} files under {2}: {3}." -f $name[$g.Group[0].person], $g.Count, $g.Group[0].hidden_by, $why)
}
W
W '## The revoke (T7)'
W
foreach ($r in $revoke) { W "- $($r.at): $($r.action)" }
W
if ($problems.Count) {
    W '## Unexplained'
    W
    foreach ($p in ($problems | Select-Object -First 200)) { W "- $p" }
    if ($problems.Count -gt 200) { W "- ... and $($problems.Count - 200) more" }
}
[IO.File]::WriteAllText((Join-Path $outDir 'report.md'), $md.ToString(), (New-Object Text.UTF8Encoding($false)))

$color = if ($problems.Count) { 'Red' } else { 'Green' }
Say ("Referee done in {0:N1} min: {1} checks, {2} planned surprises, {3} unexplained. Report: {4}" -f ((Get-Date) - $t0).TotalMinutes, ($before.Count + $after.Count), $surprises.Count, $problems.Count, (Join-Path $outDir 'report.md')) $color
if ($problems.Count) { $problems | Select-Object -First 15 | ForEach-Object { Say "  $_" Red }; exit 1 }
exit 0
