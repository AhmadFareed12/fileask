<#
.SYNOPSIS
    The referee, inside FS1 (the file server). For every person and every file in the shares, Windows decides whether that person can
    read it: the person is logged on with their own password (a network logon, the kind a file server gives a remote
    user) and opens the file over SMB, \\FS1.contoso.test\<share>\<path>, and reads its first byte.

    As the same person it also records:
      listed  whether the file shows up when browsing the share (access-based enumeration hides what you can't read)
      ntfs    whether NTFS alone would let them read it: the local path, which skips the share permission

    A person whose password fails stops the run: a failed logon is never recorded as "cannot read".
#>
param(
    [Parameter(Mandatory = $true)][object[]]$People,      # { Sam, Password }
    [string]$Server = 'FS1.contoso.test',
    [string]$Domain = 'CONTOSO',
    [string]$Root = 'C:\Shares'
)
$ErrorActionPreference = 'Stop'
if (-not ('FileLabReferee' -as [type])) {
    Add-Type -TypeDefinition @'
using System;
using System.Collections.Generic;
using System.ComponentModel;
using System.IO;
using System.Runtime.InteropServices;
using System.Security.Principal;
using Microsoft.Win32.SafeHandles;

public class FileLabRefereeResult {
    public string Who;
    public int[] Smb;      // 0 = read, otherwise the Windows error (5 = access denied)
    public int[] Ntfs;
    public string[] Listed;
    public string[] Visited;   // folders the person could list
}

public static class FileLabReferee {
    const int LOGON32_LOGON_NETWORK_CLEARTEXT = 8, LOGON32_PROVIDER_DEFAULT = 0;
    [DllImport("advapi32.dll", SetLastError = true, CharSet = CharSet.Unicode)]
    static extern bool LogonUserW(string user, string domain, string password, int type, int provider, out SafeAccessTokenHandle token);

    public static FileLabRefereeResult Run(string user, string domain, string password, string[] unc, string[] local, string[] roots) {
        SafeAccessTokenHandle t;
        if (!LogonUserW(user, domain, password, LOGON32_LOGON_NETWORK_CLEARTEXT, LOGON32_PROVIDER_DEFAULT, out t))
            throw new Win32Exception(Marshal.GetLastWin32Error(), "Logon failed for " + domain + "\\" + user);
        var r = new FileLabRefereeResult { Smb = new int[unc.Length], Ntfs = new int[unc.Length] };
        var listed = new List<string>(); var visited = new List<string>();
        using (t) {
            WindowsIdentity.RunImpersonated(t, () => {
                r.Who = WindowsIdentity.GetCurrent().Name;
                for (int i = 0; i < unc.Length; i++) { r.Smb[i] = TryRead(unc[i]); r.Ntfs[i] = TryRead(local[i]); }
                foreach (var root in roots) Walk(root, listed, visited);
            });
        }
        r.Listed = listed.ToArray(); r.Visited = visited.ToArray();
        return r;
    }

    static int TryRead(string path) {
        try {
            using (var fs = new FileStream(path, FileMode.Open, FileAccess.Read, FileShare.ReadWrite | FileShare.Delete, 4096, FileOptions.None)) {
                fs.ReadByte();
            }
            return 0;
        } catch (UnauthorizedAccessException e) { return Marshal.GetHRForException(e) & 0xFFFF; }
        catch (IOException e) { int c = Marshal.GetHRForException(e) & 0xFFFF; return c == 0 ? -1 : c; }
        catch (Exception) { return -1; }
    }

    static void Walk(string dir, List<string> seen, List<string> visited) {
        string[] files, dirs;
        try { files = Directory.GetFiles(dir); dirs = Directory.GetDirectories(dir); } catch (Exception) { return; }
        visited.Add(dir);
        seen.AddRange(files);
        foreach (var d in dirs) Walk(d, seen, visited);
    }
}
'@
}

$shares = @(Get-SmbShare | Where-Object { $_.Path -like "$Root\*" } | Sort-Object Name)
$files = @(foreach ($sh in $shares) {
    foreach ($f in Get-ChildItem -LiteralPath $sh.Path -Recurse -File -Force) {
        $rel = $f.FullName.Substring($sh.Path.Length + 1)
        [pscustomobject]@{ Share = $sh.Name; Path = $rel; Local = $f.FullName; Unc = "\\$Server\$($sh.Name)\$rel" }
    }
})
$unc = [string[]]@($files | ForEach-Object Unc)
$local = [string[]]@($files | ForEach-Object Local)
$roots = [string[]]@($shares | ForEach-Object { "\\$Server\$($_.Name)" })

foreach ($p in $People) {
    $r = [FileLabReferee]::Run($p.Sam, $Domain, $p.Password, $unc, $local, $roots)
    if ($r.Who -ne "$Domain\$($p.Sam)") { throw "The referee ran as $($r.Who), not $Domain\$($p.Sam)." }
    $seen = New-Object 'System.Collections.Generic.HashSet[string]' ([StringComparer]::OrdinalIgnoreCase)
    foreach ($x in $r.Listed) { [void]$seen.Add($x) }
    $open = New-Object 'System.Collections.Generic.HashSet[string]' ([StringComparer]::OrdinalIgnoreCase)
    foreach ($x in $r.Visited) { [void]$open.Add($x) }
    for ($i = 0; $i -lt $files.Count; $i++) {
        $listed = $seen.Contains($files[$i].Unc)
        # Not listed: the first folder on the way down that this person could not list (browsing stops there).
        $hiddenBy = ''
        if (-not $listed) {
            $dir = "\\$Server\$($files[$i].Share)"
            if (-not $open.Contains($dir)) { $hiddenBy = $files[$i].Share }
            else {
                foreach ($part in @($files[$i].Path -split '\\' | Select-Object -SkipLast 1)) {
                    $dir = "$dir\$part"
                    if (-not $open.Contains($dir)) { $hiddenBy = $dir.Substring($Server.Length + 3); break }
                }
            }
        }
        [pscustomobject]@{
            person = $p.Sam; share = $files[$i].Share; path = $files[$i].Path
            can_read = [int]($r.Smb[$i] -eq 0); smb_error = $r.Smb[$i]
            ntfs_read = [int]($r.Ntfs[$i] -eq 0); listed = [int]$listed; hidden_by = $hiddenBy
        }
    }
}
