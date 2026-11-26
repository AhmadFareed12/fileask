<#
.SYNOPSIS
    Runs INSIDE an employee's PC, in the signed-in person's own session (a scheduled task): drives Explorer and Ask
    Contoso from a list of steps in steps.txt, next to this script, and logs each step with the PC's own clock to
    steps.log (JSON lines), so the editor finds every moment in the PC's own recording. Hyper-V's virtual keyboard
    does not reach Explorer's search box; a program in the session does (SendInput, Unicode keys).

    Steps, one per line:
      open <folder>           Explorer at that folder (a new window), brought to the front
      connector               Explorer at the "Ask Contoso" search connector, brought to the front
      search <text>           F3, the text typed into Explorer's search box, Enter
      menu <n>                the right-click menu (Shift+F10), Down n times, Enter
      app                     the Ask Contoso window, brought to the front
      type <text>             the text, letter by letter       enter · space · tab <n> · key <hex vk>
      wait <ms>               a pause                           note <text>   a line in the log
#>
$ErrorActionPreference = 'Stop'
$here = $PSScriptRoot
$log = Join-Path $here 'steps.log'
function Note([string]$cmd, [string]$detail = '') {
    # the host reads this log while it is written: a shared, appending stream, tried a few times, never a failure
    $t = [double]((Get-Date).ToUniversalTime() - [datetime]'1970-01-01').TotalSeconds
    $line = '{{"t": {0:F3}, "step": "{1}", "detail": "{2}"}}' -f $t, $cmd, ($detail -replace '[\\"]', ' ')
    for ($k = 0; $k -lt 8; $k++) {
        try {
            $fs = New-Object IO.FileStream($log, [IO.FileMode]::Append, [IO.FileAccess]::Write, [IO.FileShare]::ReadWrite)
            $sw = New-Object IO.StreamWriter($fs, (New-Object Text.UTF8Encoding($false)))
            $sw.WriteLine($line); $sw.Dispose(); $fs.Dispose()
            return
        } catch { Start-Sleep -Milliseconds 60 }
    }
}
trap { Note 'error' $_.Exception.Message; break }
Add-Type -TypeDefinition @'
using System; using System.Text; using System.Runtime.InteropServices; using System.Threading;
public static class Guest {
    [StructLayout(LayoutKind.Sequential)] struct KEYBDINPUT { public ushort wVk; public ushort wScan; public uint dwFlags; public uint time; public IntPtr dwExtraInfo; }
    [StructLayout(LayoutKind.Sequential)] struct MOUSEINPUT { public int dx; public int dy; public uint mouseData; public uint dwFlags; public uint time; public IntPtr dwExtraInfo; }
    [StructLayout(LayoutKind.Explicit)] struct UNION { [FieldOffset(0)] public MOUSEINPUT mi; [FieldOffset(0)] public KEYBDINPUT ki; }
    [StructLayout(LayoutKind.Sequential)] struct INPUT { public uint type; public UNION u; }
    [DllImport("user32.dll", SetLastError = true)] static extern uint SendInput(uint n, INPUT[] inputs, int size);
    [DllImport("user32.dll")] static extern bool SetForegroundWindow(IntPtr h);
    [DllImport("user32.dll")] static extern IntPtr GetForegroundWindow();
    [DllImport("user32.dll")] static extern void keybd_event(byte vk, byte scan, uint flags, UIntPtr extra);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern int GetWindowText(IntPtr h, StringBuilder s, int n);
    [DllImport("user32.dll")] static extern bool ShowWindow(IntPtr h, int cmd);
    [StructLayout(LayoutKind.Sequential)] struct STICKYKEYS { public uint cbSize; public uint dwFlags; }
    [DllImport("user32.dll")] static extern bool SystemParametersInfo(uint a, uint b, ref STICKYKEYS c, uint d);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern IntPtr FindWindow(string cls, string title);
    [DllImport("user32.dll")] static extern bool PostMessage(IntPtr h, uint msg, IntPtr w, IntPtr l);
    const uint KEYUP = 0x0002, UNICODE = 0x0004;
    // Five taps of Shift (one per Shift+F10, take after take) make Windows offer Sticky Keys, and its dialog takes the
    // focus: the shortcut goes off for this session, and a dialog already open is closed.
    public static void NoStickyKeys() {
        var sk = new STICKYKEYS { cbSize = 8, dwFlags = 0x2 };
        SystemParametersInfo(0x003B, 8, ref sk, 0);
        var h = FindWindow("#32770", "Sticky Keys");
        if (h != IntPtr.Zero) PostMessage(h, 0x0010, IntPtr.Zero, IntPtr.Zero);
    }
    static void Send(ushort vk, ushort scan, uint flags) {
        var i = new INPUT[1]; i[0].type = 1; i[0].u.ki = new KEYBDINPUT { wVk = vk, wScan = scan, dwFlags = flags };
        SendInput(1, i, Marshal.SizeOf(typeof(INPUT)));
    }
    public static void Char(char c) { Send(0, c, UNICODE); Send(0, c, UNICODE | KEYUP); }
    public static void Key(ushort vk) { Send(vk, 0, 0); Send(vk, 0, KEYUP); }
    public static void Chord(ushort hold, ushort vk) { Send(hold, 0, 0); Thread.Sleep(40); Send(vk, 0, 0); Send(vk, 0, KEYUP); Thread.Sleep(40); Send(hold, 0, KEYUP); }
    public static void Type(string s, int msPerChar, int msPerSpace) { foreach (char c in s) { Char(c); Thread.Sleep(c == ' ' ? msPerSpace : msPerChar); } }
    public static string Title(IntPtr h) { var sb = new StringBuilder(512); GetWindowText(h, sb, 512); return sb.ToString(); }
    public static void Maximize(IntPtr h) { ShowWindow(h, 3); }
    public static IntPtr Front() { return GetForegroundWindow(); }
    // A tap of a key first: Windows lets a background process bring a window forward after a key event. Ctrl, not Alt:
    // a tap of Alt puts Explorer into its menu mode, and the next Shift+F10 opens the wrong menu.
    public static void Focus(IntPtr h) { keybd_event(0x11, 0, 0, UIntPtr.Zero); keybd_event(0x11, 0, 2, UIntPtr.Zero); ShowWindow(h, 9); SetForegroundWindow(h); }
}
'@
$shell = New-Object -ComObject Shell.Application
function Explorer-Windows { @($shell.Windows()) | Where-Object { try { $_.FullName -like '*explorer.exe' } catch { $false } } }
function Wait-Window([scriptblock]$Match, [int]$Seconds = 15) {
    $deadline = (Get-Date).AddSeconds($Seconds)
    while ((Get-Date) -lt $deadline) {
        foreach ($w in Explorer-Windows) { try { if (& $Match $w) { return $w } } catch {} }
        Start-Sleep -Milliseconds 400
    }
    $null
}
function Focus-Window([IntPtr]$h) { [Guest]::Focus($h); Start-Sleep -Milliseconds 700; Note 'front' ([Guest]::Title([Guest]::Front())) }

[Guest]::NoStickyKeys()
$lines = [IO.File]::ReadAllLines((Join-Path $here 'steps.txt'), (New-Object Text.UTF8Encoding($false)))
$known = @{}
foreach ($w in Explorer-Windows) { try { $known[[int64]$w.HWND] = $true } catch {} }
$i = 0
foreach ($raw in $lines) {
    $line = $raw.Trim()
    if (-not $line -or $line.StartsWith('#')) { continue }
    $i++
    $parts = $line -split ' ', 2
    $cmd = $parts[0]
    $arg = if ($parts.Count -gt 1) { $parts[1] } else { '' }
    Note $cmd $arg
    switch ($cmd) {
        'open' {
            Start-Process -FilePath explorer.exe -ArgumentList "`"$arg`""
            $w = Wait-Window { param($x) -not $known[[int64]$x.HWND] -and $x.LocationURL -ne '' }
            if (-not $w) { throw "no Explorer window for $arg" }
            $known[[int64]$w.HWND] = $true
            Focus-Window ([IntPtr]$w.HWND)
        }
        'connector' {
            Start-Process -FilePath 'C:\Program Files\Ask Contoso\Ask Contoso.searchConnector-ms'
            $w = Wait-Window { param($x) $x.LocationName -eq 'Ask Contoso' }
            if (-not $w) { throw 'no Ask Contoso window' }
            $known[[int64]$w.HWND] = $true
            Focus-Window ([IntPtr]$w.HWND)
            [Guest]::Key(0x12); Start-Sleep -Milliseconds 400       # a tap of Alt: this window opens with nothing focused, and drops F3 until something is
        }
        'search' {
            $h = [Guest]::Front()
            for ($try = 1; $try -le 3; $try++) {   # F3 into the box (the connector's window wants it), Ctrl+E on a retry (a folder's); Ctrl+A so a retry never doubles the words
                if ($try -eq 2) { [Guest]::Chord(0x11, 0x45) } else { [Guest]::Key(0x72) }
                Start-Sleep -Milliseconds 600
                [Guest]::Chord(0x11, 0x41); Start-Sleep -Milliseconds 200
                [Guest]::Type($arg, 55, 110); Start-Sleep -Milliseconds 500        # a person's pace: the film shows the words going in
                [Guest]::Key(0x0D)
                Start-Sleep -Milliseconds 1500
                if ([Guest]::Title($h) -like '*Search*') { break }
                Note 'search-retry' ([Guest]::Title($h))
            }
        }
        'menu' {
            [Guest]::Chord(0x10, 0x79); Start-Sleep -Milliseconds 1500          # Shift+F10: the menu is on screen a moment
            for ($k = 0; $k -lt [int]$arg; $k++) { [Guest]::Key(0x28); Start-Sleep -Milliseconds 350 }
            Start-Sleep -Milliseconds 900
            [Guest]::Key(0x0D)
        }
        'app' {
            $deadline = (Get-Date).AddSeconds(15); $p = $null
            while (-not $p -and (Get-Date) -lt $deadline) { $p = Get-Process AskContoso -ErrorAction SilentlyContinue | Where-Object { $_.MainWindowHandle -ne 0 } | Select-Object -First 1; if (-not $p) { Start-Sleep -Milliseconds 400 } }
            if (-not $p) { throw 'no Ask Contoso app window' }
            Focus-Window $p.MainWindowHandle
        }
        'warm'  {                                   # a whole question through the app, unfilmed: every model back on the card
            Get-Process AskContoso -ErrorAction SilentlyContinue | Stop-Process -Force
            Start-Process -FilePath 'C:\Program Files\Ask Contoso\AskContoso.exe' -ArgumentList '--ask', "`"$arg`""
        }
        'maximize' { [Guest]::Maximize([Guest]::Front()); Start-Sleep -Milliseconds 900 }   # Explorer's search box grows with the window
        'open-first' {                              # the first result in the Explorer window in front, opened as a double-click would
            $h = [int64][Guest]::Front()
            $w = Explorer-Windows | Where-Object { try { [int64]$_.HWND -eq $h } catch { $false } } | Select-Object -First 1
            if (-not $w) { Note 'open-first' 'no Explorer window in front' }
            else {
                $items = $w.Document.Folder.Items()
                if ($items.Count -gt 0) { $items.Item(0).InvokeVerb(); Note 'opened' $items.Item(0).Name } else { Note 'open-first' 'no results' }
            }
        }
        'close-all' {                               # a clean desktop: every Explorer window (asked to quit, one by one), the app, Edge
            foreach ($w in Explorer-Windows) { try { $w.Quit() } catch {} }
            Get-Process AskContoso, msedge -ErrorAction SilentlyContinue | Stop-Process -Force
            Start-Sleep -Milliseconds 1200
            Note 'closed' ('explorer windows left: ' + @(Explorer-Windows).Count)
        }
        'type'  { [Guest]::Type($arg, 30, 95) }
        'enter' { [Guest]::Key(0x0D) }
        'space' { [Guest]::Key(0x20) }
        'tab'   { for ($k = 0; $k -lt [int]$arg; $k++) { [Guest]::Key(0x09); Start-Sleep -Milliseconds 250 } }
        'key'   { [Guest]::Key([uint16][Convert]::ToInt32($arg, 16)) }
        'wait'  { Start-Sleep -Milliseconds ([int]$arg) }
        'note'  { }
        default { Note 'unknown' $line }
    }
}
Note 'done' ("front: " + [Guest]::Title([Guest]::Front()))
