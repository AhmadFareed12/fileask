<#
.SYNOPSIS
    The referee from outside: this PC opens every file over the lab network as every person, the way the tool on this
    PC will, and compares each answer with referee\truth.csv (which the referee made inside the server).

.DESCRIPTION
    Starts the VM from "ready" if it is off, waits for this PC's address on the lab network, then for each person
    makes a logon that only carries their credentials to the network (LOGON32_LOGON_NEW_CREDENTIALS, like
    "runas /netonly": no rights needed on this PC) and opens \\10.21.0.10\<share>\<path> for each file in the manifest.
    The connection is a real SMB session over the virtual network, authenticated with NTLM because this PC is not
    in the domain. A wrong password shows up as a logon error, never as "cannot read". Switches the VM off and back
    to "ready" at the end unless -KeepRunning.
#>
[CmdletBinding()]
param([switch]$KeepRunning)
$ErrorActionPreference = 'Stop'
$labDir = Split-Path -Parent $PSScriptRoot
Import-Module (Join-Path $labDir 'lib\FileLab.psm1') -Force -DisableNameChecking
$L = Get-LabConfig

$started = $false
if ((Get-LabVm).State -ne 'Running') {
    Stop-LabVm -TurnOff
    Restore-VMSnapshot -VMName $L.VmName -Name $L.Checkpoint -Confirm:$false
    Start-LabVm; $started = $true
    Say "Started $($L.VmName) from '$($L.Checkpoint)'."
}
try {
    Wait-Domain -Minutes 15
    $deadline = (Get-Date).AddMinutes(7)
    while (-not ($ip = Get-HostLabAddress) -and (Get-Date) -lt $deadline) { Start-Sleep -Seconds 10 }
    if (-not $ip) { throw "This PC got no address on the lab network (vEthernet ($($L.Switch))) within 7 minutes." }
    $tcp = Test-NetConnection -ComputerName $L.IpAddress -Port 445 -WarningAction SilentlyContinue
    if (-not $tcp.TcpTestSucceeded) { throw "This PC ($ip) cannot reach SMB on $($L.IpAddress):445." }
    Say "This PC is $ip on the lab network; SMB on $($L.IpAddress) answers."

    if (-not ('FileLabHostProbe' -as [type])) {
        Add-Type -TypeDefinition @'
using System; using System.ComponentModel; using System.IO; using System.Runtime.InteropServices; using System.Security.Principal; using Microsoft.Win32.SafeHandles;
public static class FileLabHostProbe {
    [DllImport("advapi32.dll", SetLastError = true, CharSet = CharSet.Unicode)]
    static extern bool LogonUserW(string user, string domain, string password, int type, int provider, out SafeAccessTokenHandle token);
    public static int[] Run(string user, string domain, string password, string[] paths) {
        SafeAccessTokenHandle t;   // 9 = NEW_CREDENTIALS, 3 = WINNT50: the credentials travel only to the network
        if (!LogonUserW(user, domain, password, 9, 3, out t)) throw new Win32Exception(Marshal.GetLastWin32Error());
        var r = new int[paths.Length];
        using (t) WindowsIdentity.RunImpersonated(t, () => { for (int i = 0; i < paths.Length; i++) r[i] = TryRead(paths[i]); });
        return r;
    }
    static int TryRead(string p) {
        try { using (var fs = new FileStream(p, FileMode.Open, FileAccess.Read, FileShare.ReadWrite | FileShare.Delete)) { fs.ReadByte(); } return 0; }
        catch (UnauthorizedAccessException e) { return Marshal.GetHRForException(e) & 0xFFFF; }
        catch (IOException e) { int c = Marshal.GetHRForException(e) & 0xFFFF; return c == 0 ? -1 : c; }
        catch (Exception) { return -1; }
    }
}
'@
    }
    $files = @(Import-Csv -LiteralPath (Join-Path $labDir 'manifest\files.csv') -Encoding UTF8)
    $paths = [string[]]@($files | ForEach-Object { "\\$($L.IpAddress)\$($_.share)\$($_.path)" })
    $truth = @{}
    foreach ($t in (Import-Csv -LiteralPath (Join-Path $labDir 'referee\truth.csv') -Encoding UTF8)) { $truth["$($t.person)|$($t.share)|$($t.path)"] = [int]$t.can_read }

    $wrong = [FileLabHostProbe]::Run('lina.saleh', $L.NetBios, 'not-her-password', [string[]]@($paths[0]))[0]
    if ($wrong -eq 0 -or $wrong -eq 5) { throw "A wrong password gave '$wrong' instead of a logon error." }
    Say "A wrong password is refused as a logon error ($wrong), not counted as 'cannot read'."

    $checks = 0; $diff = New-Object System.Collections.ArrayList
    foreach ($p in (Get-LabPeople)) {
        $sam = ($p.UserName -split '\\')[-1]
        $res = [FileLabHostProbe]::Run($sam, $L.NetBios, $p.GetNetworkCredential().Password, $paths)
        for ($i = 0; $i -lt $files.Count; $i++) {
            $checks++
            $got = [int]($res[$i] -eq 0)
            if ($res[$i] -notin 0, 5) { [void]$diff.Add("$sam on $($files[$i].share)\$($files[$i].path): error $($res[$i])") }
            elseif ($got -ne $truth["$sam|$($files[$i].share)|$($files[$i].path)"]) { [void]$diff.Add("$sam on $($files[$i].share)\$($files[$i].path): this PC says $got, the referee said the opposite") }
        }
    }
    $color = if ($diff.Count) { 'Red' } else { 'Green' }
    Say ("From this PC over the network: {0} checks, {1} differ from referee\truth.csv." -f $checks, $diff.Count) $color
    $diff | Select-Object -First 20 | ForEach-Object { Say "  $_" Red }
    if ($diff.Count) { exit 1 }
} finally {
    if ($started -and -not $KeepRunning) {
        Stop-LabVm -TurnOff
        Restore-VMSnapshot -VMName $L.VmName -Name $L.Checkpoint -Confirm:$false
        Say "$($L.VmName) switched off and back at '$($L.Checkpoint)'."
    }
}
exit 0
