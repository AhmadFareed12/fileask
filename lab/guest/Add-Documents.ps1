<#
.SYNOPSIS
    Runs inside FS1, the file server, as CONTOSO\Administrator. Unpacks the documents straight into C:\Shares, so every file takes its
    folder's permissions the way a saved file does, then sets the per-file permissions from company.json, and checks
    that what is on disk is exactly what the manifest lists.
#>
param(
    [Parameter(Mandatory = $true)][string]$Design,
    [Parameter(Mandatory = $true)][string]$Zip,
    [Parameter(Mandatory = $true)][string]$Manifest
)
$ErrorActionPreference = 'Stop'
$d = Get-Content -LiteralPath $Design -Raw -Encoding UTF8 | ConvertFrom-Json
$root = $d.sharesRoot
$netbios = $d.netbios
Add-Type -AssemblyName System.IO.Compression.FileSystem

# Unpack (names are UTF-8 in the zip: Hebrew and Arabic folder and file names survive).
$n = 0
$za = [System.IO.Compression.ZipFile]::OpenRead($Zip)
try {
    foreach ($e in $za.Entries) {
        if ($e.FullName.EndsWith('/')) { continue }
        $dest = Join-Path $root ($e.FullName -replace '/', '\')
        $dir = Split-Path -Parent $dest
        if (-not (Test-Path -LiteralPath $dir)) { New-Item -ItemType Directory -Path $dir -Force | Out-Null }
        [System.IO.Compression.ZipFileExtensions]::ExtractToFile($e, $dest, $true)
        $n++
    }
} finally { $za.Dispose() }

# Per-file permissions (an explicit entry on the file itself, on top of what it inherits).
$FSR = [System.Security.AccessControl.FileSystemRights]
foreach ($sh in $d.shares) {
    foreach ($f in @($sh.files)) {
        if (-not $f -or -not $f.PSObject.Properties['acl']) { continue }
        $fp = Join-Path (Join-Path $root $sh.folder) $f.path
        if (-not (Test-Path -LiteralPath $fp)) { throw "company.json sets permissions on $fp, but the corpus has no such file." }
        $acl = Get-Acl -LiteralPath $fp
        foreach ($a in $f.acl) {
            $type = if ($a.PSObject.Properties['type'] -and $a.type -eq 'Deny') { 'Deny' } else { 'Allow' }
            $rights = switch ($a.rights) { 'Read' { if ($type -eq 'Deny') { $FSR::Read } else { $FSR::ReadAndExecute -bor $FSR::Synchronize } } 'Modify' { $FSR::Modify -bor $FSR::Synchronize } default { throw "Unknown rights $($a.rights)" } }
            $sid = (New-Object System.Security.Principal.NTAccount($netbios, $a.who)).Translate([System.Security.Principal.SecurityIdentifier])
            $acl.AddAccessRule((New-Object System.Security.AccessControl.FileSystemAccessRule($sid, $rights, 'None', 'None', $type)))
        }
        Set-Acl -LiteralPath $fp -AclObject $acl
    }
}

# Disk vs manifest: the same files, nothing more, nothing less.
$shareOf = @{}; foreach ($sh in $d.shares) { $shareOf[$sh.name] = $sh.folder }
$listed = @{}
foreach ($row in (Import-Csv -LiteralPath $Manifest -Encoding UTF8)) {
    $listed[(Join-Path (Join-Path $root $shareOf[$row.share]) $row.path).ToLowerInvariant()] = $true
}
$onDisk = @(Get-ChildItem -LiteralPath $root -Recurse -File -Force | ForEach-Object { $_.FullName })
$extra = @($onDisk | Where-Object { -not $listed.ContainsKey($_.ToLowerInvariant()) })
$missing = @($listed.Keys | Where-Object { -not (Test-Path -LiteralPath $_) })
"unpacked $n files; on disk $($onDisk.Count), in the manifest $($listed.Count), extra $($extra.Count), missing $($missing.Count)"
foreach ($x in $extra) { "  EXTRA $x" }
foreach ($x in $missing) { "  MISSING $x" }
if ($extra.Count -or $missing.Count) { throw 'The shares do not match the manifest.' }
foreach ($sh in $d.shares) {
    $c = @(Get-ChildItem -LiteralPath (Join-Path $root $sh.folder) -Recurse -File -Force).Count
    "  {0,-9} {1,4} files" -f $sh.name, $c
}
