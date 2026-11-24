<#
.SYNOPSIS
    Runs INSIDE an employee's PC, in the signed-in person's own session (demo\replay.ps1 starts it as a scheduled
    task): replays a new-employee run from demo\newcomer, step by step, in the real File Explorer, at the pace the time
    model gives a person, with a clock in the corner. For the "before" footage.

    steps.json (next to this script) holds the steps, the speed and the closing lines. Nothing here touches files
    beyond opening them as the person: Explorer and Edge do the opening, so Windows' own permissions apply.
#>
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Windows.Forms, System.Drawing
$cfg = Get-Content (Join-Path $PSScriptRoot 'steps.json') -Raw -Encoding UTF8 | ConvertFrom-Json
$speed = [double]$cfg.speed
$screen = [Windows.Forms.Screen]::PrimaryScreen.WorkingArea

# --- the clock -----------------------------------------------------------------------------------------------------
function New-Label([string]$Text, [float]$Size, [string]$Color, [bool]$Bold = $false) {
    $l = New-Object Windows.Forms.Label
    $l.Text = $Text; $l.AutoSize = $false; $l.ForeColor = [Drawing.ColorTranslator]::FromHtml($Color)
    $l.Font = New-Object Drawing.Font('Segoe UI', $Size, $(if ($Bold) { [Drawing.FontStyle]::Bold } else { [Drawing.FontStyle]::Regular }))
    $l
}
$form = New-Object Windows.Forms.Form
$form.FormBorderStyle = 'None'; $form.TopMost = $true; $form.StartPosition = 'Manual'; $form.ShowInTaskbar = $false
$form.BackColor = [Drawing.ColorTranslator]::FromHtml('#141821'); $form.Opacity = 0.93
$form.Size = New-Object Drawing.Size(470, 200)
$form.Location = New-Object Drawing.Point(($screen.Right - 490), ($screen.Bottom - 220))
$title = New-Label $cfg.title 11 '#9aa4b2' $true;  $title.SetBounds(18, 12, 440, 22)
$clock = New-Label '0:00' 40 '#ffffff' $true;     $clock.SetBounds(14, 32, 250, 70)
$who = New-Label $cfg.who 10 '#9aa4b2';           $who.SetBounds(270, 46, 190, 50)
$step = New-Label '' 12 '#e5e7eb';               $step.SetBounds(18, 104, 440, 56)
$count = New-Label '' 9 '#9aa4b2';               $count.SetBounds(18, 166, 440, 22)
$form.Controls.AddRange(@($title, $clock, $who, $step, $count))
$form.Show()

# The clock shows a person's time from the time model: each step adds exactly its seconds, so the end matches RESULTS.md.
# The screen may get a little longer than that (-MinReal) when Explorer needs it to show a search; the clock waits then.
$sw = [Diagnostics.Stopwatch]::StartNew()
$script:pt = 0.0
function Update-Clock {
    $clock.Text = '{0}:{1:00}' -f [int][math]::Floor($script:pt / 60), [int][math]::Floor($script:pt % 60)
    [Windows.Forms.Application]::DoEvents()
}
function Wait-Person([double]$Seconds, [double]$MinReal = 0) {
    $start = $sw.Elapsed.TotalSeconds; $from = $script:pt
    $real = [math]::Max($Seconds / $speed, $MinReal)
    while (($sw.Elapsed.TotalSeconds - $start) -lt $real) {
        $script:pt = $from + [math]::Min(($sw.Elapsed.TotalSeconds - $start) * $speed, $Seconds)
        Update-Clock; Start-Sleep -Milliseconds 40
    }
    $script:pt = $from + $Seconds; Update-Clock
}

# --- File Explorer, one window, driven through the Shell's own automation --------------------------------------------
$shell = New-Object -ComObject Shell.Application
function Get-ExplorerWindow { foreach ($w in @($shell.Windows())) { try { if ($w.FullName -like '*explorer.exe') { return $w } } catch {} }; $null }

Add-Type -TypeDefinition @'
using System; using System.Text; using System.Runtime.InteropServices;
public static class ReplayWin {
    [DllImport("user32.dll")] static extern bool SetForegroundWindow(IntPtr h);
    [DllImport("user32.dll")] static extern void keybd_event(byte vk, byte scan, uint flags, UIntPtr extra);
    public delegate bool EnumProc(IntPtr h, IntPtr l);
    [DllImport("user32.dll")] static extern bool EnumWindows(EnumProc cb, IntPtr l);
    [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr h, out uint pid);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern int GetClassName(IntPtr h, StringBuilder s, int n);
    [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr h);
    [DllImport("user32.dll")] static extern bool PostMessage(IntPtr h, uint msg, IntPtr w, IntPtr l);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern int GetWindowText(IntPtr h, StringBuilder s, int n);
    public static string Title(IntPtr h) { var sb = new StringBuilder(512); GetWindowText(h, sb, 512); return sb.ToString(); }
    // A tap of Alt first: Windows lets a background process bring a window forward after a key event.
    public static void Focus(IntPtr h) { keybd_event(0x12, 0, 0, UIntPtr.Zero); keybd_event(0x12, 0, 2, UIntPtr.Zero); SetForegroundWindow(h); }
    // Closes Explorer's message boxes ("Windows cannot access ...", "Cannot find ..."): what the person's click on Close does.
    public static int CloseDialogs(uint[] pids) {
        int n = 0;
        EnumWindows((h, l) => {
            if (!IsWindowVisible(h)) return true;
            uint pid; GetWindowThreadProcessId(h, out pid);
            if (Array.IndexOf(pids, pid) < 0) return true;
            var sb = new StringBuilder(64); GetClassName(h, sb, 64);
            if (sb.ToString() == "#32770") { PostMessage(h, 0x0010, IntPtr.Zero, IntPtr.Zero); n++; }
            return true;
        }, IntPtr.Zero);
        return n;
    }
}
'@
function Close-ExplorerDialogs {
    $me = (Get-Process -Id $PID).SessionId
    $pids = [uint32[]]@(Get-Process explorer -ErrorAction SilentlyContinue | Where-Object SessionId -eq $me | ForEach-Object { [uint32]$_.Id })
    if ($pids.Count) { [void][ReplayWin]::CloseDialogs($pids) }
}
function Show-Folder([string]$Path) { try { $ew.Navigate2($Path) } catch {} }
# The search the way a person does it: in the folder, Ctrl+E into Explorer's search box, type, Enter. (A search-ms: link
# to a network folder would raise Windows' security prompt, which a person typing never sees.)
function Show-Search([string]$Path, [string]$Query) {
    Show-Folder $Path
    Start-Sleep -Milliseconds 900
    $typed = -join ($Query.ToCharArray() | ForEach-Object { if ('+^%~(){}[]'.Contains([string]$_)) { "{$_}" } else { [string]$_ } })
    for ($try = 1; $try -le 2; $try++) {          # if the keys went astray (focus moved after a message box), once more
        [ReplayWin]::Focus([IntPtr]$ew.HWND)
        Start-Sleep -Milliseconds 300
        [Windows.Forms.SendKeys]::SendWait('^e')  # into the search box ...
        Start-Sleep -Milliseconds 300
        [Windows.Forms.SendKeys]::SendWait('^a')  # ... replacing whatever is in it, so a second try never doubles the words
        [Windows.Forms.SendKeys]::SendWait($typed)
        [Windows.Forms.SendKeys]::SendWait('{ENTER}')
        Start-Sleep -Milliseconds 1200
        if ([ReplayWin]::Title([IntPtr]$ew.HWND) -like '*Search Results*') { return }      # Explorer's title says it searched
        Write-ReplayLog "search for '$Query' not on screen yet; once more"
    }
}

# --- a viewer for pictures, scans and PDFs: Edge with its own profile, so the Ask Contoso window is never touched ---
$edge = @("${env:ProgramFiles(x86)}\Microsoft\Edge\Application\msedge.exe", "$env:ProgramFiles\Microsoft\Edge\Application\msedge.exe") | Where-Object { Test-Path $_ } | Select-Object -First 1
$viewerDir = Join-Path $env:TEMP 'fileask-replay-viewer'
function Close-Viewer {
    Get-CimInstance Win32_Process -Filter "Name='msedge.exe'" | Where-Object { $_.CommandLine -like '*fileask-replay-viewer*' } |
        ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
}
$replayLog = Join-Path $PSScriptRoot 'replay.log'
function Write-ReplayLog([string]$Text) {   # never fatal: a log someone is reading must not stop the replay
    try { [IO.File]::AppendAllText($replayLog, ("{0:HH:mm:ss.fff} {1}`r`n" -f (Get-Date), $Text)) } catch {}
}
function Show-File([string]$Unc) {
    Close-Viewer
    $url = ([uri]$Unc).AbsoluteUri
    $x = [int]($screen.Width * 0.38)
    try {
        $p = Start-Process $edge -PassThru -ArgumentList "--user-data-dir=`"$viewerDir`"", '--no-first-run', "--window-position=$x,0",
            "--window-size=$([int]($screen.Width * 0.62)),$($screen.Height - 10)", "--app=$url"
        Write-ReplayLog "viewer pid $($p.Id): $url"
        # Windows keeps a new window behind the active one right after typing (foreground lock): bring it forward, as the
        # person's double-click would have.
        $deadline = (Get-Date).AddSeconds(6); $h = [IntPtr]::Zero
        do { Start-Sleep -Milliseconds 200; $q = Get-Process -Id $p.Id -ErrorAction SilentlyContinue; if ($q) { $q.Refresh(); $h = $q.MainWindowHandle } }
        until ($h -ne [IntPtr]::Zero -or (Get-Date) -gt $deadline)
        if ($h -ne [IntPtr]::Zero) { [ReplayWin]::Focus($h) } else { Write-ReplayLog 'viewer window not found' }
    } catch { Write-ReplayLog "viewer failed: $($_.Exception.Message) (edge='$edge')" }
}

# --- a clean start: no message boxes, viewers or Explorer windows left from before; then one Explorer window ---------
Close-ExplorerDialogs; Close-Viewer
foreach ($w in @($shell.Windows())) { try { if ($w.FullName -like '*explorer.exe') { $w.Quit() } } catch {} }
Start-Sleep -Milliseconds 500
Start-Process explorer.exe "\\$($cfg.server)"
$ew = $null
for ($i = 0; $i -lt 60 -and -not $ew; $i++) { Start-Sleep -Milliseconds 250; [Windows.Forms.Application]::DoEvents(); $ew = Get-ExplorerWindow }
if (-not $ew) { throw 'File Explorer did not open.' }
$ew.Left = 0; $ew.Top = 0; $ew.Width = [int]($screen.Width * 0.66); $ew.Height = $screen.Height - 10

# --- the steps -----------------------------------------------------------------------------------------------------
$n = 0; $total = @($cfg.steps).Count
trap { Write-ReplayLog "error at line $($_.InvocationInfo.ScriptLineNumber): $($_.Exception.Message)"; break }
Wait-Person 0 2                                     # a beat before the first step, off the clock
foreach ($s in $cfg.steps) {
    $n++
    $count.Text = "step $n of $total"
    $step.Text = $s.caption
    $dialog = $false
    Write-ReplayLog "step $n $($s.kind) ok=$($s.ok) viewable=$($s.viewable) $($s.path)"
    switch ($s.kind) {
        'open'   {
            Close-Viewer
            if ($s.ok) { Show-Folder $s.path }
            else {                                  # refused or missing: Explorer's own message box, asked for the way a
                Start-Process explorer.exe "`"$($s.path)`""   # click asks (Navigate2 would wait until someone closes it)
                $dialog = $true
            }
        }
        'search' { Close-Viewer; Show-Search $s.path $s.query }
        'view'   { if ($s.ok -and $s.viewable) { Show-File $s.path } else { Close-Viewer; Show-Folder $s.folder } }
        'find'   { if ($s.ok -and $s.viewable) { Show-File $s.path } else { Close-Viewer; Show-Folder $s.folder } }
        default  { }
    }
    $secs = [double]$s.seconds
    $minReal = if ($s.kind -eq 'search') { [double]$cfg.min_search_real } elseif ($dialog) { 2.5 } else { 0 }
    if ($dialog) {                     # the person reads "Access is denied" (or "can't find"), then clicks it away
        Wait-Person ($secs * 0.75) ($minReal * 0.75)
        Close-ExplorerDialogs
        Start-Sleep -Milliseconds 300
        foreach ($w in @($shell.Windows())) {       # the empty window a refused click leaves behind
            try { if ($w.FullName -like '*explorer.exe' -and $w.HWND -ne $ew.HWND) { $w.Quit() } } catch {}
        }
        Wait-Person ($secs * 0.25) ($minReal * 0.25)
    } else { Wait-Person $secs $minReal }
    Close-ExplorerDialogs              # nothing left over into the next step
}
if ($cfg.found) { Show-File $cfg.found } else { Close-Viewer }       # what they found, on screen at the end
Update-Clock
$step.Text = $cfg.ending + ' after ' + $clock.Text + " of a person's time"
$count.Text = $cfg.after
Update-Clock
$sw.Stop()
$end = (Get-Date).AddSeconds($(if ($cfg.hold) { [double]$cfg.hold } else { 90 }))
while ((Get-Date) -lt $end -and $form.Visible) { [Windows.Forms.Application]::DoEvents(); Start-Sleep -Milliseconds 100 }
Close-Viewer
foreach ($w in @($shell.Windows())) { try { if ($w.FullName -like '*explorer.exe') { $w.Quit() } } catch {} }   # the desk as it was
$form.Close()
