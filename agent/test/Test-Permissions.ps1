<#
.SYNOPSIS
    Permissions, end to end, from CLIENT1. Each of the ten people signs in on the PC and:
      - asks the agent who they are (/api/whoami): the SIDs in the token Windows built for them on FS1, and how many files
        the early binding lets them open;
      - asks for previews of files across the traps (/api/preview), which the agent reads while impersonating them.
    Then check_permissions.py compares it all with the ACL snapshot (eval/check_acl.py: 0 differences from Windows).
#>
[CmdletBinding()]
param([string]$Url = 'http://fs1:8080')
$ErrorActionPreference = 'Stop'
Import-Module (Join-Path $PSScriptRoot '..\..\lab\lib\FileLab.psm1') -Force -DisableNameChecking
$L = Get-LabConfig
$dir = Join-Path (Split-Path -Parent $PSScriptRoot) 'results'
New-Item -ItemType Directory -Force -Path $dir | Out-Null
$out = Join-Path $dir ("permissions-{0:yyyyMMdd-HHmmss}.json" -f (Get-Date))

$e301 = 'Projects\PRJ-2052 Haifa Warehouse Fit-Out\Drawings\E-301 Public Address and Paging Layout - Rev A.pdf'
$horn = 'Projects\PRJ-2052 Haifa Warehouse Fit-Out\Site Photos\IMG_2214.jpg'
$exec = 'Exec\Board\Board Resolutions 2026.pdf'
$conf = 'Projects\Confidential\Bid Approval Memo.pdf'
$hand = 'Projects\Confidential\Contractor-Handover\Commissioning Checklist.pdf'
$trav = 'Public\Policies\Travel and Expense Policy.pdf'
$hr = 'HR\Employee-Records\Employment Agreement - Avi Mizrahi.pdf'
$cases = @{
    'yousef.nasser' = @($e301, $conf); 'lina.saleh' = @($e301, $horn, $trav); 'mike.turner' = @($horn, $conf, $hand, $e301)
    'rachel.adler' = @($exec); 'avi.mizrahi' = @($exec, $hr); 'dana.levi' = @($hr)
}
$guest = {
    param($url, $files)
    function Get-Fresh([string]$u) {
        $req = [Net.HttpWebRequest]::Create($u)
        $req.UseDefaultCredentials = $true; $req.KeepAlive = $true; $req.Proxy = $null
        $req.ConnectionGroupName = [guid]::NewGuid().ToString()
        try { $r = $req.GetResponse() } catch [Net.WebException] { $r = $_.Exception.Response }
        $ms = New-Object IO.MemoryStream; $r.GetResponseStream().CopyTo($ms); $r.Close()
        [pscustomobject]@{ Status = [int]$r.StatusCode; Type = $r.ContentType; Bytes = $ms.ToArray() }
    }
    $w = Get-Fresh "$url/api/whoami"
    $previews = foreach ($f in $files) {
        $p = Get-Fresh ("$url/api/preview?file=" + [uri]::EscapeDataString($f) + '&page=1')
        $why = if ($p.Status -ne 200) { [Text.Encoding]::UTF8.GetString($p.Bytes) } else { '' }
        [pscustomobject]@{ file = $f; status = $p.Status; type = $p.Type; bytes = $p.Bytes.Length; png = ($p.Bytes.Length -gt 8 -and $p.Bytes[1] -eq 0x50 -and $p.Bytes[2] -eq 0x4E); body = $why }
    }
    [pscustomobject]@{ whoami_status = $w.Status; whoami = [Text.Encoding]::UTF8.GetString($w.Bytes); previews = @($previews); client = $env:COMPUTERNAME }
}
$res = [ordered]@{}
foreach ($p in Get-LabPeople) {
    $sam = ($p.UserName -split '\\')[-1]
    $files = if ($cases.ContainsKey($sam)) { $cases[$sam] } else { @() }
    $r = Invoke-Command -VMName $L.Vms.CL.Name -Credential $p -ScriptBlock $guest -ArgumentList $Url, @($files)
    $res[$sam] = [ordered]@{ client = $r.client; whoami_status = $r.whoami_status; whoami = ($r.whoami | ConvertFrom-Json); previews = @($r.previews | Select-Object file, status, type, bytes, png, body) }
    Say ("{0,-14} whoami {1}: {2} ({3}), can open {4}; previews: {5}" -f $sam, $r.whoami_status, $res[$sam].whoami.user, $res[$sam].whoami.package, $res[$sam].whoami.can_open, (($r.previews | ForEach-Object { "$(Split-Path -Leaf $_.file)=$($_.status)" }) -join ', '))
}
[IO.File]::WriteAllText($out, ($res | ConvertTo-Json -Depth 6), (New-Object Text.UTF8Encoding($false)))
$env:PYTHONIOENCODING = 'utf-8'
$py = if ($env:FILEASK_PYTHON) { $env:FILEASK_PYTHON } else { Join-Path $L.CacheRoot 'venv\Scripts\python.exe' }
& $py (Join-Path $PSScriptRoot 'check_permissions.py') $out
