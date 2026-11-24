<#
.SYNOPSIS
    Runs INSIDE an employee's PC, in the signed-in person's own session (demo\film.ps1 starts it as a scheduled task):
    types the question in question.txt into the window in front (Ask Contoso), letter by letter, in any language, then
    presses Enter. Hyper-V's virtual keyboard types ASCII only; this sends each letter as a Unicode key, the way a
    Hebrew or Arabic keyboard layout would deliver it.
#>
$ErrorActionPreference = 'Stop'
$text = [IO.File]::ReadAllText((Join-Path $PSScriptRoot 'question.txt'), (New-Object Text.UTF8Encoding($false))).Trim()
Add-Type -TypeDefinition @'
using System; using System.Runtime.InteropServices; using System.Threading;
public static class UniType {
    [StructLayout(LayoutKind.Sequential)] struct KEYBDINPUT { public ushort wVk; public ushort wScan; public uint dwFlags; public uint time; public IntPtr dwExtraInfo; }
    [StructLayout(LayoutKind.Sequential)] struct MOUSEINPUT { public int dx; public int dy; public uint mouseData; public uint dwFlags; public uint time; public IntPtr dwExtraInfo; }
    [StructLayout(LayoutKind.Explicit)] struct UNION { [FieldOffset(0)] public MOUSEINPUT mi; [FieldOffset(0)] public KEYBDINPUT ki; }
    [StructLayout(LayoutKind.Sequential)] struct INPUT { public uint type; public UNION u; }
    [DllImport("user32.dll", SetLastError = true)] static extern uint SendInput(uint n, INPUT[] inputs, int size);
    const uint KEYUP = 0x0002, UNICODE = 0x0004;
    static void Send(ushort vk, ushort scan, uint flags) {
        var i = new INPUT[1];
        i[0].type = 1;
        i[0].u.ki = new KEYBDINPUT { wVk = vk, wScan = scan, dwFlags = flags };
        SendInput(1, i, Marshal.SizeOf(typeof(INPUT)));
    }
    public static void Char(char c) { Send(0, c, UNICODE); Send(0, c, UNICODE | KEYUP); }
    public static void Key(ushort vk) { Send(vk, 0, 0); Send(vk, 0, KEYUP); }
    public static void Type(string s, int msPerChar, int msPerSpace) {
        foreach (char c in s) { Char(c); Thread.Sleep(c == ' ' ? msPerSpace : msPerChar); }
    }
}
'@
[UniType]::Type($text, 30, 95)
Start-Sleep -Milliseconds 600
[UniType]::Key(0x0D)                                   # Enter: ask
