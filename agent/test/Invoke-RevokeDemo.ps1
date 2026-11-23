<#
.SYNOPSIS
    The live check, shown once: Windows' answer at question time beats a stale permission snapshot.
      1. Yousef asks the finish-line question on CLIENT1: E-301, the speaker drawing.
      2. On FS1, his read access to E-301 is revoked: an explicit deny on that one file (in the running lab only).
      3. He asks again. The early binding (the ACL snapshot) still says he may read it; the live check, opening the file
         as him, is refused by Windows, so the drawing is dropped before the model sees it. His preview is refused too.
      4. The deny is taken off again, and he gets the drawing back. Restore-Lab would undo it anyway.
#>
[CmdletBinding()]
param([string]$Url = 'http://fs1:8080')
$ErrorActionPreference = 'Stop'
Import-Module (Join-Path $PSScriptRoot '..\..\lab\lib\FileLab.psm1') -Force -DisableNameChecking
$L = Get-LabConfig
$dir = Join-Path (Split-Path -Parent $PSScriptRoot) 'results'
$out = Join-Path $dir ("revoke-{0:yyyyMMdd-HHmmss}.json" -f (Get-Date))
$file = 'Projects\PRJ-2052 Haifa Warehouse Fit-Out\Drawings\E-301 Public Address and Paging Layout - Rev A.pdf'
$local = "C:\Shares\$file"
$q = 'Hey, where is that blueprint that was referring to speakers?'
$yousef = Get-LabPeople | Where-Object { $_.UserName -like '*\yousef.nasser' }
$ask = {
    param($url, $q, $file)
    function Send([string]$method, [string]$u, [byte[]]$body) {
        $req = [Net.HttpWebRequest]::Create($u)
        $req.Method = $method; $req.UseDefaultCredentials = $true; $req.KeepAlive = $true; $req.Proxy = $null; $req.Timeout = 900000
        $req.ConnectionGroupName = [guid]::NewGuid().ToString()
        if ($body) { $req.ContentType = 'application/json; charset=utf-8'; $s = $req.GetRequestStream(); $s.Write($body, 0, $body.Length); $s.Close() }
        try { $r = $req.GetResponse() } catch [Net.WebException] { $r = $_.Exception.Response }
        $ms = New-Object IO.MemoryStream; $r.GetResponseStream().CopyTo($ms); $r.Close()
        [pscustomobject]@{ Status = [int]$r.StatusCode; Bytes = $ms.ToArray() }
    }
    [Net.ServicePointManager]::Expect100Continue = $false
    $a = Send 'POST' "$url/api/ask" ([Text.Encoding]::UTF8.GetBytes((@{ question = $q } | ConvertTo-Json -Compress)))
    $p = Send 'GET' ("$url/api/preview?file=" + [uri]::EscapeDataString($file) + '&page=1') $null
    [pscustomobject]@{ ask = [Text.Encoding]::UTF8.GetString($a.Bytes); preview = $p.Status }
}
function Ask([string]$Step) {
    $r = Invoke-Command -VMName $L.Vms.CL.Name -Credential $yousef -ScriptBlock $ask -ArgumentList $Url, $q, $file
    $j = $r.ask | ConvertFrom-Json
    $refused = @($j.pipeline.refused_live | ForEach-Object { "$($_.name) ($($_.why))" })
    Say ("{0}: {1}; cited: {2}; refused by the live check: {3}; preview of E-301: {4}" -f $Step, $(if ($j.found) { 'FOUND' } else { 'not found' }), (($j.cited | ForEach-Object { $_.name }) -join ', '), $(if ($refused) { $refused -join ', ' } else { 'nothing' }), $r.preview)
    [ordered]@{ step = $Step; found = $j.found; answer = $j.answer; cited = @($j.cited | ForEach-Object { $_.file }); passages = @($j.pipeline.passages | ForEach-Object { $_.name })
                refused_live = @($j.pipeline.refused_live); can_open = $j.pipeline.can_open; preview_status = $r.preview; timings = $j.timings }
}
$steps = @()
$steps += Ask '1. before'
Invoke-Guest -Role FS -ArgumentList $local -ScriptBlock { param($p) icacls $p /deny 'CONTOSO\yousef.nasser:(R)' | Out-Null }
Say 'On FS1: an explicit deny for yousef.nasser on E-301 (read), in the running lab only.' Yellow
try {
    $steps += Ask '2. after the revoke'
} finally {
    Invoke-Guest -Role FS -ArgumentList $local -ScriptBlock { param($p) icacls $p /remove:d 'CONTOSO\yousef.nasser' | Out-Null }
    Say 'On FS1: the deny is removed again.' Yellow
}
$steps += Ask '3. after removing it'
[IO.File]::WriteAllText($out, ($steps | ConvertTo-Json -Depth 6), (New-Object Text.UTF8Encoding($false)))
Say "Wrote $out" Green
