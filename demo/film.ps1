<#
.SYNOPSIS
    Films the demo. Each of the three PCs records its own screen (ffmpeg, inside the PC, in the signed-in person's
    session; nothing on this PC's desktop is captured) while the scenes play by themselves. The recordings and a
    timeline come back to this PC for demo\edit.py, which cuts the video.

.DESCRIPTION
    Needs the demo running: .\demo.ps1 -Start -NoConsole (Yousef at CLIENT1, Mike at CLIENT2, Lina at CLIENT3, Ask
    Contoso open on each). The scenes, as in DEMO.md:
      badges        the three badges, held
      speakers      the same question on all three: "Hey, where is that blueprint that was referring to speakers?"
      wall          "What minimum margin did the board approve for the Ashdod bid?" on all three
      pictures      Yousef: the CCTV scan; Mike: the horn speaker photo; Lina: business class
      revoke        Yousef loses E-301 on FS1, asks again, gets it back
      before-t3     Yousef's CCTV hunt the old way (demo\replay.ps1), then Ask Contoso, the same question
      before-t6     Lina's search the old way, four times faster, then Ask Contoso
    The questions are typed word by word on all three PCs at once, through Hyper-V's virtual keyboard.

.EXAMPLE
    .\demo.ps1 -Start -NoConsole; .\demo\film.ps1; python .\demo\edit.py
#>
[CmdletBinding()]
param(
    [string]$Out,
    [switch]$SkipBefore,                      # only the app scenes (a quick take)
    [switch]$OnlyBefore                       # only the before scenes (edit.py --app-film takes the app scenes from another take)
)
$ErrorActionPreference = 'Stop'
$repo = Split-Path -Parent $PSScriptRoot
Import-Module (Join-Path $repo 'lab\lib\FileLab.psm1') -Force -DisableNameChecking
$L = Get-LabConfig
if (-not $Out) { $Out = Join-Path $L.CacheRoot 'film' }
$raw = Join-Path $Out 'raw'
New-Item -ItemType Directory -Force -Path $raw | Out-Null
$roles = 'CL', 'CL2', 'CL3'
$who = @{ CL = 'yousef.nasser'; CL2 = 'mike.turner'; CL3 = 'lina.saleh' }
$py = if ($env:FILEASK_PYTHON) { $env:FILEASK_PYTHON } else { Join-Path $L.CacheRoot 'venv\Scripts\python.exe' }
$ffmpeg = & $py -c "import imageio_ffmpeg; print(imageio_ffmpeg.get_ffmpeg_exe())"
$workerLog = Join-Path $L.CacheRoot 'worker.log'
$marks = New-Object System.Collections.ArrayList
function Mark([string]$Name, [string]$Edge) {
    [void]$marks.Add([ordered]@{ scene = $Name; edge = $Edge; utc = (Get-Date).ToUniversalTime().ToString('o') })
    if ($Edge -eq 'start') { Say "  scene $Name" Cyan }
}

# --- the PCs' keyboards (kept, so typing is quick) -----------------------------------------------------------------
$kb = @{}
foreach ($r in $roles) { $kb[$r] = Get-LabKeyboard $r }
function Key([string]$Role, [uint32]$Code, [uint32[]]$Hold = @()) {
    foreach ($h in $Hold) { Invoke-CimMethod -InputObject $kb[$Role] -MethodName PressKey -Arguments @{ keyCode = $h } | Out-Null }
    Invoke-CimMethod -InputObject $kb[$Role] -MethodName TypeKey -Arguments @{ keyCode = $Code } | Out-Null
    foreach ($h in $Hold) { Invoke-CimMethod -InputObject $kb[$Role] -MethodName ReleaseKey -Arguments @{ keyCode = $h } | Out-Null }
}
# Types each PC's text word by word, the three PCs in turn, so they type together.
function Type-Together([hashtable]$Text) {
    $words = @{}
    foreach ($r in $Text.Keys) { Key $r 0x41 @(0x11); $words[$r] = [regex]::Split($Text[$r], '(?<= )') }   # Ctrl+A first: replaces the last question
    $n = ($words.Values | ForEach-Object { $_.Count } | Measure-Object -Maximum).Maximum
    for ($i = 0; $i -lt $n; $i++) {
        foreach ($r in $Text.Keys) { if ($i -lt $words[$r].Count) { Invoke-CimMethod -InputObject $kb[$r] -MethodName TypeText -Arguments @{ asciiText = $words[$r][$i] } | Out-Null } }
        Start-Sleep -Milliseconds 110
    }
}
function Enter-All([string[]]$Which) { foreach ($r in $Which) { Key $r 0x0D } }
# The GPU worker logs one 'answer' line per question: waiting for them is waiting for the screens to show the answers.
function Get-AnswerCount { @(Select-String -LiteralPath $workerLog -Pattern ' answer ' -ErrorAction SilentlyContinue).Count }
function Wait-NewAnswers([int]$Since, [int]$Count, [int]$Seconds = 40) {
    $deadline = (Get-Date).AddSeconds($Seconds)
    while (((Get-AnswerCount) - $Since) -lt $Count -and (Get-Date) -lt $deadline) { Start-Sleep -Milliseconds 300 }
    Start-Sleep -Seconds 3
}

# --- the recorders --------------------------------------------------------------------------------------------------
# ffmpeg records the PC's own screen in the person's session, started by a scheduled task through a hidden launcher (no
# window ever shows). MPEG-TS, flushed packet by packet, with -tune zerolatency: stopping it hard loses a frame or two.
function Install-Recorder([string]$Role) {
    $s = New-PSSession -VMName $L.Vms[$Role].Name -Credential (Get-LabAdmin -Local -Role $Role)
    try {
        Invoke-Command -Session $s -ScriptBlock {
            New-Item -ItemType Directory -Force -Path C:\FileLab\rec | Out-Null
            Get-ChildItem C:\FileLab\rec -File | ForEach-Object { [IO.File]::Delete($_.FullName) }     # a fresh take
        }
        if (-not (Invoke-Command -Session $s -ScriptBlock { Test-Path C:\FileLab\ffmpeg.exe })) {
            Copy-Item -LiteralPath $ffmpeg -Destination C:\FileLab\ffmpeg.exe -ToSession $s
        }
        $cmd = 'cmd /c C:\FileLab\ffmpeg.exe -hide_banner -y -f gdigrab -framerate 15 -draw_mouse 0 -i desktop -c:v libx264 -preset ultrafast -tune zerolatency -crf 18 -g 30 -pix_fmt yuv420p -flush_packets 1 -f mpegts C:\FileLab\rec\screen.ts 2> C:\FileLab\rec\ffmpeg.log'
        Invoke-Command -Session $s -ArgumentList $cmd, "CONTOSO\$($who[$Role])" -ScriptBlock {
            param($cmd, $user)
            Set-Content -LiteralPath C:\FileLab\rec\rec.vbs -Value "CreateObject(""WScript.Shell"").Run ""$cmd"", 0, False" -Encoding ASCII
            $a = New-ScheduledTaskAction -Execute 'wscript.exe' -Argument 'C:\FileLab\rec\rec.vbs'
            $p = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited
            Register-ScheduledTask -TaskName 'fileask-record' -Action $a -Principal $p -Force | Out-Null
        }
    } finally { Remove-PSSession $s }
}
function Start-Recorders {
    $info = @{}
    foreach ($r in $roles) {       # this PC's clock against the PC's: so a moment here maps to a frame there
        $h1 = (Get-Date).ToUniversalTime()
        $g = Invoke-Guest -Role $r -Credential (Get-LabAdmin -Local -Role $r) -ScriptBlock { [DateTime]::UtcNow }
        $h2 = (Get-Date).ToUniversalTime()
        $info[$r] = @{ offset_s = ($g - $h1.AddTicks(($h2 - $h1).Ticks / 2)).TotalSeconds }
    }
    foreach ($r in $roles) { Invoke-Guest -Role $r -Credential (Get-LabAdmin -Local -Role $r) -ScriptBlock { Start-ScheduledTask -TaskName 'fileask-record' } }
    Start-Sleep -Seconds 3
    $info
}
function Stop-Recorders([hashtable]$Info) {
    foreach ($r in $roles) {
        $log = Invoke-Guest -Role $r -Credential (Get-LabAdmin -Local -Role $r) -ScriptBlock {
            Get-Process ffmpeg -ErrorAction SilentlyContinue | Stop-Process -Force
            Start-Sleep -Seconds 2
            Get-Content C:\FileLab\rec\ffmpeg.log -Raw -ErrorAction SilentlyContinue
        }
        # gdigrab stamps frames with the PC's wall clock: "start: <unix seconds>" is the first frame.
        if ($log -match 'start:\s*([0-9]+\.[0-9]+)') { $Info[$r].first_frame_unix = [double]$Matches[1] } else { Say "  no start time in $r's ffmpeg log" Yellow }
        $s = New-PSSession -VMName $L.Vms[$r].Name -Credential (Get-LabAdmin -Local -Role $r)
        try { Copy-Item -Path C:\FileLab\rec\screen.ts -Destination (Join-Path $raw "$r.ts") -FromSession $s -Force } finally { Remove-PSSession $s }
        $Info[$r].file = "$r.ts"
        Say ("  {0}: {1:N0} MB" -f $L.Vms[$r].Hostname, ((Get-Item (Join-Path $raw "$r.ts")).Length / 1MB))
    }
}
# Hebrew and Arabic: Hyper-V's virtual keyboard types ASCII only, so a small script in the person's own session types
# the question as Unicode keys (type-guest.ps1), started by a scheduled task through a hidden launcher.
function Install-Typer([string]$Role) {
    $s = New-PSSession -VMName $L.Vms[$Role].Name -Credential (Get-LabAdmin -Local -Role $Role)
    try {
        Invoke-Command -Session $s -ScriptBlock { New-Item -ItemType Directory -Force -Path C:\FileLab\typing | Out-Null }
        Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'type-guest.ps1') -Destination C:\FileLab\typing\ -ToSession $s -Force
        Invoke-Command -Session $s -ArgumentList "CONTOSO\$($who[$Role])" -ScriptBlock {
            param($user)
            Set-Content -LiteralPath C:\FileLab\typing\type.vbs -Encoding ASCII `
                -Value 'CreateObject("WScript.Shell").Run "powershell.exe -NoProfile -ExecutionPolicy Bypass -File C:\FileLab\typing\type-guest.ps1", 0, False'
            $a = New-ScheduledTaskAction -Execute 'wscript.exe' -Argument 'C:\FileLab\typing\type.vbs'
            $p = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited
            Register-ScheduledTask -TaskName 'fileask-type' -Action $a -Principal $p -Force | Out-Null
        }
    } finally { Remove-PSSession $s }
}
function Start-Typers([hashtable]$Text) {
    $sess = @{}
    foreach ($r in $Text.Keys) {                # the questions first, so the three start typing close together
        $sess[$r] = New-PSSession -VMName $L.Vms[$r].Name -Credential (Get-LabAdmin -Local -Role $r)
        Invoke-Command -Session $sess[$r] -ArgumentList $Text[$r] -ScriptBlock {
            param($q) [IO.File]::WriteAllText('C:\FileLab\typing\question.txt', $q, (New-Object Text.UTF8Encoding($false)))
        }
    }
    foreach ($r in $Text.Keys) { Invoke-Command -Session $sess[$r] -ScriptBlock { Start-ScheduledTask -TaskName 'fileask-type' } }
    foreach ($s in $sess.Values) { Remove-PSSession $s }
}

function Wait-Replay([string]$Role, [int]$Minutes = 8) {
    $deadline = (Get-Date).AddMinutes($Minutes)
    Start-Sleep -Seconds 5
    while ((Get-Date) -lt $deadline) {
        $state = Invoke-Guest -Role $Role -Credential (Get-LabAdmin -Local -Role $Role) -ScriptBlock { [string](Get-ScheduledTask -TaskName 'fileask-replay').State }
        if ($state -ne 'Running') { return }
        Start-Sleep -Seconds 3
    }
    throw "The replay on $($L.Vms[$Role].Hostname) did not finish."
}

# --- the take -------------------------------------------------------------------------------------------------------
foreach ($r in $roles) {
    if ((Get-ClientSessions -Role $r) -notmatch [regex]::Escape($who[$r])) { throw "$($who[$r]) is not signed in at $($L.Vms[$r].Hostname): run .\demo.ps1 -Start -NoConsole first." }
    Key $r 0x10                                 # Shift: wakes a sleeping screen
    $locked = Invoke-Guest -Role $r -Credential (Get-LabAdmin -Local -Role $r) -ScriptBlock { [bool](Get-Process LogonUI -ErrorAction SilentlyContinue) }
    if ($locked) { throw "$($L.Vms[$r].Hostname) is at its lock screen. Restart the demo (.\demo.ps1 -Stop, then -Start -NoConsole): it keeps the PCs awake." }
}
Say 'Warming the models (the first answer must not be the slow one) ...' Cyan
$ka = if ($env:FILEASK_KEEP_ALIVE) { $env:FILEASK_KEEP_ALIVE } else { '90m' }
try {
    Invoke-RestMethod -Uri 'http://localhost:11434/api/embed' -Method Post -ContentType 'application/json' -TimeoutSec 120 `
        -Body (@{ model = 'bge-m3'; input = @('warm up'); keep_alive = $ka } | ConvertTo-Json) | Out-Null
    Invoke-RestMethod -Uri 'http://localhost:11434/api/chat' -Method Post -ContentType 'application/json' -TimeoutSec 180 `
        -Body (@{ model = 'gemma4:e4b-it-qat'; stream = $false; keep_alive = $ka; options = @{ num_predict = 1 }; messages = @(@{ role = 'user'; content = 'ok' }) } | ConvertTo-Json -Depth 4) | Out-Null
} catch { Say "  (warm-up: $($_.Exception.Message))" Yellow }
Say 'Recorders into the three PCs ...' Cyan
foreach ($r in $roles) { Install-Recorder $r; Install-Typer $r }
if (-not $OnlyBefore) {
    # A whole question through the pipeline before the cameras roll (Mike's PC; F5 clears it below): every model on the
    # card, so the first filmed answer is the usual one.
    $n0 = Get-AnswerCount
    Type-Together @{ CL2 = 'What does the welcome note on the Public share say?' }
    Enter-All @('CL2')
    Wait-NewAnswers $n0 1 90
}
foreach ($r in $roles) { Key $r 0x74 }        # F5: each app fresh, no earlier answers on screen
Start-Sleep -Seconds 6
Say 'Recording.' Green
$rec = Start-Recorders
$t0 = Get-Date
try {
  if (-not $OnlyBefore) {
    Mark 'badges' 'start'; Start-Sleep -Seconds 7; Mark 'badges' 'end'

    Mark 'speakers' 'start'
    $q = 'Hey, where is that blueprint that was referring to speakers?'
    Type-Together @{ CL = $q; CL2 = $q; CL3 = $q }
    Start-Sleep -Milliseconds 600
    $n0 = Get-AnswerCount; Mark 'speakers' 'asked'; Enter-All $roles
    Wait-NewAnswers $n0 3; Start-Sleep -Seconds 3; Mark 'speakers' 'end'

    Mark 'wall' 'start'
    $q = 'What minimum margin did the board approve for the Ashdod bid?'
    Type-Together @{ CL = $q; CL2 = $q; CL3 = $q }
    Start-Sleep -Milliseconds 600
    $n0 = Get-AnswerCount; Mark 'wall' 'asked'; Enter-All $roles
    Wait-NewAnswers $n0 3; Start-Sleep -Seconds 3; Mark 'wall' 'end'

    Mark 'pictures' 'start'
    Type-Together @{ CL = 'Where is the drawing of the CCTV camera layout?'; CL2 = 'Is there a picture of the horn speakers?'; CL3 = 'Can I fly business class? What does the travel policy say?' }
    Start-Sleep -Milliseconds 600
    $n0 = Get-AnswerCount; Mark 'pictures' 'asked'; Enter-All $roles
    Wait-NewAnswers $n0 3; Start-Sleep -Seconds 3; Mark 'pictures' 'end'

    # One question, three languages: the policy is in English; Yousef asks in English, Mike in Hebrew, Lina in Arabic.
    $lang = (Get-Content (Join-Path $PSScriptRoot 'questions.json') -Raw -Encoding UTF8 | ConvertFrom-Json).languages
    Mark 'languages' 'start'
    foreach ($r in $roles) { Key $r 0x41 @(0x11) }   # Ctrl+A: the last question selected (and edit.py's sync moment)
    $n0 = Get-AnswerCount
    Start-Typers @{ CL = $lang.CL; CL2 = $lang.CL2; CL3 = $lang.CL3 }
    Mark 'languages' 'asked'
    Wait-NewAnswers $n0 3 60; Start-Sleep -Seconds 3; Mark 'languages' 'end'

    Mark 'revoke' 'start'
    & (Join-Path $repo 'demo.ps1') -Revoke yousef.nasser | Out-Null
    Mark 'revoke' 'denied'
    Type-Together @{ CL = 'Hey, where is that blueprint that was referring to speakers?' }
    Start-Sleep -Milliseconds 600
    $n0 = Get-AnswerCount; Mark 'revoke' 'asked'; Enter-All @('CL')
    Wait-NewAnswers $n0 1; Start-Sleep -Seconds 3
    & (Join-Path $repo 'demo.ps1') -Unrevoke yousef.nasser | Out-Null
    Mark 'revoke' 'allowed'
    $n0 = Get-AnswerCount; Mark 'revoke' 'asked-again'; Enter-All @('CL')
    Wait-NewAnswers $n0 1; Start-Sleep -Seconds 3; Mark 'revoke' 'end'
  }

    if (-not $SkipBefore) {
        foreach ($b in @(@{ task = 'T3'; role = 'CL'; speed = 1; q = 'Where is the drawing of the CCTV camera layout?' },
                         @{ task = 'T6'; role = 'CL3'; speed = 4; q = 'Hey, where is that blueprint that was referring to speakers?' })) {
            $name = "before-$($b.task.ToLower())"
            Mark $name 'start'
            & (Join-Path $PSScriptRoot 'replay.ps1') -Task $b.task -Role $b.role -Speed $b.speed -Hold 7 | Out-Null
            Wait-Replay $b.role
            Mark $name 'replayed'
            # On an 8 GB card shared with a desktop, Windows moves an idle program's GPU memory out to system RAM, and the
            # first question after a few idle minutes pays to bring it back (16 s seen). A question on CLIENT2, which is not
            # in these shots, brings the whole pipeline back first, so the answer filmed is the usual one.
            $n0 = Get-AnswerCount
            Type-Together @{ CL2 = 'What does the welcome note on the Public share say?' }
            Enter-All @('CL2')
            Wait-NewAnswers $n0 1 60
            Send-ClientRun 'C:\Users\Public\Desktop\Ask Contoso.lnk' -Role $b.role      # Ask Contoso, fresh, in front
            Start-Sleep -Seconds 6
            Mark $name 'typing'                       # edit.py syncs this PC's recording on it
            $t = @{}; $t[$b.role] = $b.q; Type-Together $t
            Start-Sleep -Milliseconds 600
            $n0 = Get-AnswerCount; Mark $name 'asked'; Enter-All @($b.role)
            Wait-NewAnswers $n0 1; Start-Sleep -Seconds 4; Mark $name 'end'
        }
    }
} finally {
    Say 'Stopping the recorders, fetching the recordings ...' Cyan
    Stop-Recorders $rec
    $timeline = [ordered]@{ made = (Get-Date).ToString('s'); host_start_utc = $t0.ToUniversalTime().ToString('o'); recordings = $rec; marks = @($marks); people = $who }
    [IO.File]::WriteAllText((Join-Path $Out 'timeline.json'), ($timeline | ConvertTo-Json -Depth 6), (New-Object Text.UTF8Encoding($false)))
}
Say ("Filmed in {0:N0} s: {1}\raw\CL*.ts and timeline.json. Next: python demo\edit.py" -f ((Get-Date) - $t0).TotalSeconds, $Out) Green
