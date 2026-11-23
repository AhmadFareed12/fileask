<#
.SYNOPSIS
    Starts the lab from "ready", runs guest\Export-Acls.ps1 inside FS1 (each file's DACL, each share's permission, and
    each person's real token SIDs as FS1 builds them), saves it to acl-snapshot.json in the cache, and puts the
    lab back. The SIDs change with every build, so the snapshot lives in the cache, not in the repo.
#>
[CmdletBinding()]
param([string]$Out, [switch]$KeepRunning)
$ErrorActionPreference = 'Stop'
$labDir = Split-Path -Parent $PSScriptRoot
Import-Module (Join-Path $labDir 'lib\FileLab.psm1') -Force -DisableNameChecking
$L = Get-LabConfig
if (-not $Out) { $Out = Join-Path $L.CacheRoot 'acl-snapshot.json' }
$started = $false
if ((Get-LabVm DC).State -ne 'Running' -or (Get-LabVm FS).State -ne 'Running') { Restore-Lab; Start-Lab; $started = $true }
try {
    $people = @(Get-LabPeople | ForEach-Object { [pscustomobject]@{ Sam = ($_.UserName -split '\\')[-1]; Password = $_.GetNetworkCredential().Password } })
    $s = New-PSSession -VMName $L.Vms.FS.Name -Credential (Get-LabAdmin)
    try {
        Invoke-Command -Session $s -ArgumentList $L.GuestDir -ScriptBlock { param($d) New-Item -ItemType Directory -Path $d -Force | Out-Null }
        Copy-Item -LiteralPath (Join-Path $labDir 'guest\Export-Acls.ps1') -Destination $L.GuestDir -ToSession $s -Force
        $json = Invoke-Command -Session $s -ArgumentList $L.GuestDir, $people -ScriptBlock { param($d, $people) & (Join-Path $d 'Export-Acls.ps1') -People $people }
    } finally { Remove-PSSession $s }
    [IO.File]::WriteAllText($Out, $json, (New-Object Text.UTF8Encoding($false)))
    $j = $json | ConvertFrom-Json
    Say "ACL snapshot from FS1: $(@($j.files).Count) files, $(@($j.shares.PSObject.Properties).Count) shares, tokens for $(@($j.tokens.PSObject.Properties).Count) people -> $Out" Green
} finally {
    if ($started -and -not $KeepRunning) { Restore-Lab; Say "DC1 and FS1 switched off and back at '$($L.Checkpoint)'." }
}
