<#
.SYNOPSIS
    Runs INSIDE an employee's PC, in the signed-in person's own session (a scheduled task): opens Explorer at the
    "Ask Contoso" search connector, puts the cursor in Explorer's search box and types the words in search.txt, letter
    by letter, then Enter. Hyper-V's virtual keyboard does not reach Explorer's search box; a program in the session does.
    Writes what it did to search.log, next to it.
#>
$ErrorActionPreference = 'Stop'
$here = $PSScriptRoot
$log = Join-Path $here 'search.log'
function Note([string]$s) { try { Add-Content -LiteralPath $log -Value ("{0:HH:mm:ss.fff} {1}" -f (Get-Date), $s) } catch {} }
trap { Note "error: $($_.Exception.Message)"; break }
$text = [IO.File]::ReadAllText((Join-Path $here 'search.txt'), (New-Object Text.UTF8Encoding($false))).Trim()
Add-Type -TypeDefinition @'
using System; using System.Text; using System.Runtime.InteropServices; using System.Threading;
public static class SearchWin {
    [StructLayout(LayoutKind.Sequential)] struct KEYBDINPUT { public ushort wVk; public ushort wScan; public uint dwFlags; public uint time; public IntPtr dwExtraInfo; }
    [StructLayout(LayoutKind.Sequential)] struct MOUSEINPUT { public int dx; public int dy; public uint mouseData; public uint dwFlags; public uint time; public IntPtr dwExtraInfo; }
    [StructLayout(LayoutKind.Explicit)] struct UNION { [FieldOffset(0)] public MOUSEINPUT mi; [FieldOffset(0)] public KEYBDINPUT ki; }
    [StructLayout(LayoutKind.Sequential)] struct INPUT { public uint type; public UNION u; }
    [DllImport("user32.dll", SetLastError = true)] static extern uint SendInput(uint n, INPUT[] inputs, int size);
    [DllImport("user32.dll")] static extern bool SetForegroundWindow(IntPtr h);
    [DllImport("user32.dll")] static extern IntPtr GetForegroundWindow();
    [DllImport("user32.dll")] static extern void keybd_event(byte vk, byte scan, uint flags, UIntPtr extra);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern int GetWindowText(IntPtr h, StringBuilder s, int n);
    const uint KEYUP = 0x0002, UNICODE = 0x0004;
    static void Send(ushort vk, ushort scan, uint flags) {
        var i = new INPUT[1]; i[0].type = 1; i[0].u.ki = new KEYBDINPUT { wVk = vk, wScan = scan, dwFlags = flags };
        SendInput(1, i, Marshal.SizeOf(typeof(INPUT)));
    }
    public static void Char(char c) { Send(0, c, UNICODE); Send(0, c, UNICODE | KEYUP); }
    public static void Key(ushort vk) { Send(vk, 0, 0); Send(vk, 0, KEYUP); }
    public static void Type(string s, int msPerChar, int msPerSpace) { foreach (char c in s) { Char(c); Thread.Sleep(c == ' ' ? msPerSpace : msPerChar); } }
    public static string Title(IntPtr h) { var sb = new StringBuilder(512); GetWindowText(h, sb, 512); return sb.ToString(); }
    public static IntPtr Front() { return GetForegroundWindow(); }
    // A tap of Alt first: Windows lets a background process bring a window forward after a key event.
    public static void Focus(IntPtr h) { keybd_event(0x12, 0, 0, UIntPtr.Zero); keybd_event(0x12, 0, 2, UIntPtr.Zero); SetForegroundWindow(h); }
}
'@
$connector = 'C:\Program Files\Ask Contoso\Ask Contoso.searchConnector-ms'
$shell = New-Object -ComObject Shell.Application
function Find-ConnectorWindow {
    foreach ($w in @($shell.Windows())) {
        try { if ($w.FullName -like '*explorer.exe' -and $w.LocationName -eq 'Ask Contoso') { return $w } } catch {}
    }
    $null
}
$w = Find-ConnectorWindow
if (-not $w) {
    Note "opening $connector"
    Start-Process -FilePath $connector
    $deadline = (Get-Date).AddSeconds(15)
    while (-not $w -and (Get-Date) -lt $deadline) { Start-Sleep -Milliseconds 500; $w = Find-ConnectorWindow }
}
if (-not $w) { Note 'no Ask Contoso window'; exit 1 }
$h = [IntPtr]$w.HWND
[SearchWin]::Focus($h)
Start-Sleep -Milliseconds 800
Note ("front: " + [SearchWin]::Title([SearchWin]::Front()))
[SearchWin]::Key(0x72)                                 # F3: Explorer's search box
Start-Sleep -Milliseconds 700
[SearchWin]::Type($text, 35, 90)
Start-Sleep -Milliseconds 500
[SearchWin]::Key(0x0D)
Note "typed: $text"
