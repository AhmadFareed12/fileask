<#
.SYNOPSIS
    The end-to-end test, from the employee's PC. Each person signs in on CLIENT1 (PowerShell Direct with their own
    credentials, read from the lab's DPAPI file into memory only) and asks their questions to http://fs1:8080 with their
    Windows sign-in, as the page does. Every question goes out on a fresh connection, so every question signs in again
    (Kerberos, or NTLM if Kerberos fails): the sign-in is in each total.

    One JSON line per question: who CLIENT1 says is signed in, the HTTP status, the total measured on CLIENT1 around the
    request, and the agent's whole answer (with its own timings). Alongside: the GPU's use, sampled every 0.5 s, and the
    playground's CPU time before and after (anything else on the GPU shows up there).

.EXAMPLE
    .\Invoke-EndToEnd.ps1                       # all questions, Gemma 4 E4B
    .\Invoke-EndToEnd.ps1 -Only e01,e07 -Tag smoke
#>
[CmdletBinding()]
param([string]$Questions = (Join-Path $PSScriptRoot 'questions.jsonl'), [string]$Model = 'gemma4:e4b-it-qat',
      [string]$Url = 'http://fs1:8080', [string[]]$Only, [string]$Tag = 'e2e')
$ErrorActionPreference = 'Stop'
Import-Module (Join-Path $PSScriptRoot '..\..\lab\lib\FileLab.psm1') -Force -DisableNameChecking
$L = Get-LabConfig
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$dir = Join-Path (Split-Path -Parent $PSScriptRoot) 'results'
New-Item -ItemType Directory -Force -Path $dir | Out-Null
$out = Join-Path $dir "$Tag-$stamp.jsonl"
$utf8 = New-Object Text.UTF8Encoding($false)
$items = @(Get-Content -LiteralPath $Questions -Encoding UTF8 | Where-Object { $_.Trim() } | ForEach-Object { $_ | ConvertFrom-Json })
if ($Only) { $items = @($items | Where-Object { $_.id -in $Only }) }
$people = @(Get-LabPeople)

$guest = {
    param($items, $url, $model)
    [Net.ServicePointManager]::Expect100Continue = $false            # as a browser: no 100-continue round trip
    $me = [Security.Principal.WindowsIdentity]::GetCurrent().Name
    $inv = [Globalization.CultureInfo]::InvariantCulture
    foreach ($it in $items) {
        $req = [Net.HttpWebRequest]::Create("$url/api/ask")
        $req.Method = 'POST'; $req.ContentType = 'application/json; charset=utf-8'
        $req.UseDefaultCredentials = $true                           # the Windows sign-in of whoever runs this
        $req.KeepAlive = $true                                       # NTLM's legs need one connection
        $req.ConnectionGroupName = [guid]::NewGuid().ToString()      # ... but a new one per question: each signs in
        $req.Proxy = $null; $req.Timeout = 900000; $req.ReadWriteTimeout = 900000
        $body = [Text.Encoding]::UTF8.GetBytes((@{ question = $it.q; model = $model } | ConvertTo-Json -Compress))
        $code = 0; $text = ''
        $sw = [Diagnostics.Stopwatch]::StartNew()
        try {
            $rs = $req.GetRequestStream(); $rs.Write($body, 0, $body.Length); $rs.Close()
            $resp = $req.GetResponse(); $code = [int]$resp.StatusCode
            $text = (New-Object IO.StreamReader($resp.GetResponseStream(), [Text.Encoding]::UTF8)).ReadToEnd(); $resp.Close()
        } catch [Net.WebException] {
            $r = $_.Exception.Response
            if ($r) { $code = [int]$r.StatusCode; $text = (New-Object IO.StreamReader($r.GetResponseStream(), [Text.Encoding]::UTF8)).ReadToEnd() } else { $text = $_.Exception.Message }
        }
        $sw.Stop()
        $resp = if ($code -eq 200) { $text } else { ConvertTo-Json ([string]$text) -Compress }
        '{"id":' + (ConvertTo-Json $it.id) + ',"client":' + (ConvertTo-Json $env:COMPUTERNAME) + ',"whoami":' + (ConvertTo-Json $me) + ',"status":' + $code +
            ',"client_total_s":' + $sw.Elapsed.TotalSeconds.ToString('F4', $inv) + ',"at":' + (ConvertTo-Json (Get-Date -Format 'HH:mm:ss')) + ',"response":' + $resp + '}'
    }
}

# What else uses the GPU while this runs
$gpuLog = Join-Path $dir "$Tag-$stamp-gpu.csv"
$gpu = Start-Process -FilePath 'nvidia-smi' -ArgumentList '--query-gpu=timestamp,utilization.gpu,memory.used', '--format=csv,noheader', '-lms', '500' -RedirectStandardOutput $gpuLog -WindowStyle Hidden -PassThru
$play = Get-NetTCPConnection -State Listen -LocalPort 8765 -ErrorAction SilentlyContinue | Select-Object -First 1
$playCpu0 = if ($play) { (Get-Process -Id $play.OwningProcess).TotalProcessorTime.TotalSeconds } else { $null }
$t0 = Get-Date
try {
    foreach ($g in ($items | Group-Object person)) {
        $cred = $people | Where-Object { ($_.UserName -split '\\')[-1] -eq $g.Name } | Select-Object -First 1
        Say "$($g.Name): $($g.Count) question(s) from CLIENT1 ..."
        $batch = @($g.Group | ForEach-Object { @{ id = $_.id; q = $_.q } })
        $rows = Invoke-Command -VMName $L.Vms.CL.Name -Credential $cred -ScriptBlock $guest -ArgumentList $batch, $Url, $Model
        foreach ($r in $rows) {
            [IO.File]::AppendAllText($out, "$r`n", $utf8)
            $j = $r | ConvertFrom-Json
            $ans = if ($j.status -eq 200) { "{0} {1}, {2:N2} s" -f $(if ($j.response.found) { 'FOUND' } else { 'not found' }), (($j.response.cited | ForEach-Object { $_.name }) -join '; '), $j.client_total_s } else { "HTTP $($j.status): $($j.response)" }
            Say "  $($j.id) as $($j.whoami): $ans"
        }
    }
} finally {
    Stop-Process -Id $gpu.Id -Force -ErrorAction SilentlyContinue
    $playCpu1 = if ($play) { (Get-Process -Id $play.OwningProcess -ErrorAction SilentlyContinue).TotalProcessorTime.TotalSeconds } else { $null }
    $meta = [ordered]@{ tag = $Tag; started = $t0.ToString('s'); ended = (Get-Date).ToString('s'); model = $Model; url = $Url; questions = $items.Count
                        playground_cpu_s = $(if ($play) { [math]::Round($playCpu1 - $playCpu0, 2) } else { 'not running' }); gpu_log = (Split-Path -Leaf $gpuLog) }
    [IO.File]::WriteAllText((Join-Path $dir "$Tag-$stamp-meta.json"), ($meta | ConvertTo-Json), $utf8)
}
Say "Wrote $out" Green
$out
