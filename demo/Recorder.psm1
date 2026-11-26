<#
.SYNOPSIS
    Shared by the filming scripts: each PC records its own screen (ffmpeg inside the PC, in the signed-in person's
    session; nothing on this PC's desktop is ever captured), and small scripts run in that session to drive Explorer and
    the app (Hyper-V's virtual keyboard does not reach Explorer's search box). Needs lab\lib\FileLab.psm1 imported first.
    film.ps1 and journey-capture.ps1 carry their own older copies of the recorder; new filming scripts use this.
#>
$script:Rec = 'cmd /c C:\FileLab\ffmpeg.exe -hide_banner -y -f gdigrab -framerate 15 -draw_mouse 0 -i desktop -c:v libx264 -preset ultrafast -tune zerolatency -crf 18 -g 30 -pix_fmt yuv420p -flush_packets 1 -f mpegts C:\FileLab\rec\screen.ts 2> C:\FileLab\rec\ffmpeg.log'

function Get-Ffmpeg {
    $L = Get-LabConfig
    $py = if ($env:FILEASK_PYTHON) { $env:FILEASK_PYTHON } else { Join-Path $L.CacheRoot 'venv\Scripts\python.exe' }
    & $py -c "import imageio_ffmpeg; print(imageio_ffmpeg.get_ffmpeg_exe())"
}

# A hidden scheduled task in the person's own session that runs a command (through a VBS launcher: no window ever shows).
function Register-GuestTask([string]$Role, [string]$User, [string]$Name, [string]$Command, [string]$VbsPath) {
    Invoke-Guest -Role $Role -Credential (Get-LabAdmin -Local -Role $Role) -ArgumentList $User, $Name, $Command, $VbsPath -ScriptBlock {
        param($user, $name, $cmd, $vbs)
        New-Item -ItemType Directory -Force -Path (Split-Path -Parent $vbs) | Out-Null
        Set-Content -LiteralPath $vbs -Value "CreateObject(""WScript.Shell"").Run ""$cmd"", 0, False" -Encoding ASCII
        $a = New-ScheduledTaskAction -Execute 'wscript.exe' -Argument $vbs
        $p = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited
        Register-ScheduledTask -TaskName $name -Action $a -Principal $p -Force | Out-Null
    }
}

function Install-Recorder([string]$Role, [string]$User) {
    $L = Get-LabConfig
    $ffmpeg = Get-Ffmpeg
    $s = New-PSSession -VMName $L.Vms[$Role].Name -Credential (Get-LabAdmin -Local -Role $Role)
    try {
        Invoke-Command -Session $s -ScriptBlock {
            New-Item -ItemType Directory -Force -Path C:\FileLab\rec | Out-Null
            Get-ChildItem C:\FileLab\rec -File | ForEach-Object { [IO.File]::Delete($_.FullName) }     # a fresh take
        }
        if (-not (Invoke-Command -Session $s -ScriptBlock { Test-Path C:\FileLab\ffmpeg.exe })) {
            Copy-Item -LiteralPath $ffmpeg -Destination C:\FileLab\ffmpeg.exe -ToSession $s
        }
    } finally { Remove-PSSession $s }
    Register-GuestTask $Role $User 'fileask-record' $script:Rec 'C:\FileLab\rec\rec.vbs'
}

# The guest-side driver (explorer-guest.ps1) in the person's session, as a task; Start-GuestSteps runs a list of steps.
function Install-GuestDriver([string]$Role, [string]$User) {
    $L = Get-LabConfig
    $s = New-PSSession -VMName $L.Vms[$Role].Name -Credential (Get-LabAdmin -Local -Role $Role)
    try {
        Invoke-Command -Session $s -ScriptBlock { New-Item -ItemType Directory -Force -Path C:\FileLab\steps | Out-Null }
        Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'explorer-guest.ps1') -Destination C:\FileLab\steps\ -ToSession $s -Force
    } finally { Remove-PSSession $s }
    Register-GuestTask $Role $User 'fileask-steps' 'powershell.exe -NoProfile -ExecutionPolicy Bypass -File C:\FileLab\steps\explorer-guest.ps1' 'C:\FileLab\steps\steps.vbs'
}

# Runs steps in the person's session and waits for "done" in the guest's log. Returns the log's lines (JSON, guest clock).
function Start-GuestSteps([string]$Role, [string[]]$Steps, [int]$Seconds = 120, [switch]$NoWait) {
    $text = ($Steps -join "`r`n") + "`r`n"
    Invoke-Guest -Role $Role -Credential (Get-LabAdmin -Local -Role $Role) -ArgumentList $text -ScriptBlock {
        param($text)
        [IO.File]::WriteAllText('C:\FileLab\steps\steps.txt', $text, (New-Object Text.UTF8Encoding($false)))
        [IO.File]::Delete('C:\FileLab\steps\steps.log')
        Start-ScheduledTask -TaskName 'fileask-steps'
    }
    if ($NoWait) { return @() }
    $deadline = (Get-Date).AddSeconds($Seconds)
    do {
        Start-Sleep -Seconds 2
        $lines = @(Invoke-Guest -Role $Role -Credential (Get-LabAdmin -Local -Role $Role) -ScriptBlock { Get-Content C:\FileLab\steps\steps.log -Encoding UTF8 -ErrorAction SilentlyContinue })
        if ($lines -match '"step": "(done|error)"') { break }
    } while ((Get-Date) -lt $deadline)
    if ($lines -match '"step": "error"') { Say "  steps on ${Role}: $($lines[-1])" Yellow }
    elseif (-not ($lines -match '"step": "done"')) { Say "  steps on $Role did not finish in $Seconds s" Yellow }
    $lines
}

function Start-Recorders([string[]]$Roles) {
    $info = @{}
    foreach ($r in $Roles) {       # this PC's clock against the PC's, so a moment here maps to a frame there
        $h1 = (Get-Date).ToUniversalTime()
        $g = Invoke-Guest -Role $r -Credential (Get-LabAdmin -Local -Role $r) -ScriptBlock { [DateTime]::UtcNow }
        $h2 = (Get-Date).ToUniversalTime()
        $info[$r] = @{ offset_s = ($g - $h1.AddTicks(($h2 - $h1).Ticks / 2)).TotalSeconds }
    }
    foreach ($r in $Roles) { Invoke-Guest -Role $r -Credential (Get-LabAdmin -Local -Role $r) -ScriptBlock { Start-ScheduledTask -TaskName 'fileask-record' } }
    Start-Sleep -Seconds 3
    $info
}

function Stop-Recorders([hashtable]$Info, [string[]]$Roles, [string]$Raw) {
    $L = Get-LabConfig
    New-Item -ItemType Directory -Force -Path $Raw | Out-Null
    foreach ($r in $Roles) {
        $log = Invoke-Guest -Role $r -Credential (Get-LabAdmin -Local -Role $r) -ScriptBlock {
            Get-Process ffmpeg -ErrorAction SilentlyContinue | Stop-Process -Force
            Start-Sleep -Seconds 2
            Get-Content C:\FileLab\rec\ffmpeg.log -Raw -ErrorAction SilentlyContinue
        }
        # gdigrab stamps frames with the PC's wall clock: "start: <unix seconds>" is the first frame.
        if ($log -match 'start:\s*([0-9]+\.[0-9]+)') { $Info[$r].first_frame_unix = [double]$Matches[1] } else { Say "  no start time in $r's ffmpeg log" Yellow }
        $s = New-PSSession -VMName $L.Vms[$r].Name -Credential (Get-LabAdmin -Local -Role $r)
        try { Copy-Item -Path C:\FileLab\rec\screen.ts -Destination (Join-Path $Raw "$r.ts") -FromSession $s -Force } finally { Remove-PSSession $s }
        $Info[$r].file = "$r.ts"
        Say ("  {0}: {1:N0} MB of its own screen" -f $L.Vms[$r].Hostname, ((Get-Item (Join-Path $Raw "$r.ts")).Length / 1MB))
    }
}

Export-ModuleMember -Function Get-Ffmpeg, Register-GuestTask, Install-Recorder, Install-GuestDriver, Start-GuestSteps, Start-Recorders, Stop-Recorders
