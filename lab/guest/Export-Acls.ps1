<#
.SYNOPSIS
    Runs inside FS1, the file server. Exports what a search tool's permission layer needs, straight from Windows:
      shares   each share's own permission (its security descriptor), in order
      files    each file's NTFS DACL, in the order Windows evaluates it, with the inherited flag
      tokens   for each person, the SIDs in the token FS1 builds when they log on over the network (the same groups an
               SMB session gets: domain groups, domain-local groups, FS1's own local groups such as BUILTIN\Users,
               and the logon SIDs such as Authenticated Users and NETWORK)
    Returns one JSON string.
#>
param(
    [Parameter(Mandatory = $true)][object[]]$People,      # { Sam, Password }
    [string]$Domain = 'CONTOSO',
    [string]$Root = 'C:\Shares'
)
$ErrorActionPreference = 'Stop'
function Aces([string]$Sddl) {
    $sd = New-Object System.Security.AccessControl.RawSecurityDescriptor($Sddl)
    @(foreach ($a in $sd.DiscretionaryAcl) {
        if ($a -isnot [System.Security.AccessControl.CommonAce]) { continue }
        $inherit = (([int]$a.AceFlags -band 0x10) -ne 0)          # INHERITED_ACE
        $inheritOnly = (([int]$a.AceFlags -band 0x08) -ne 0)      # INHERIT_ONLY_ACE
        , @($(if ($a.AceQualifier -eq 'AccessDenied') { 'deny' } else { 'allow' }), $a.SecurityIdentifier.Value, [int64]$a.AccessMask, $inherit, $inheritOnly)
    })
}
$shares = [ordered]@{}
$files = New-Object System.Collections.ArrayList
foreach ($sh in (Get-SmbShare | Where-Object { $_.Path -like "$Root\*" } | Sort-Object Name)) {
    $shares[$sh.Name] = [ordered]@{ path = $sh.Path; aces = (Aces $sh.SecurityDescriptor) }
    foreach ($f in Get-ChildItem -LiteralPath $sh.Path -Recurse -File -Force) {
        [void]$files.Add([ordered]@{ share = $sh.Name; path = $f.FullName.Substring($sh.Path.Length + 1); aces = (Aces (Get-Acl -LiteralPath $f.FullName).Sddl) })
    }
}

if (-not ('FileLabTokenGroups' -as [type])) {
    Add-Type -TypeDefinition @'
using System; using System.ComponentModel; using System.Linq; using System.Runtime.InteropServices; using System.Security.Principal; using Microsoft.Win32.SafeHandles;
public static class FileLabTokenGroups {
    [DllImport("advapi32.dll", SetLastError = true, CharSet = CharSet.Unicode)]
    static extern bool LogonUserW(string u, string d, string p, int type, int prov, out SafeAccessTokenHandle t);
    public static string[] Sids(string user, string domain, string password) {
        SafeAccessTokenHandle t;
        if (!LogonUserW(user, domain, password, 8, 0, out t)) throw new Win32Exception(Marshal.GetLastWin32Error(), "Logon failed for " + user);
        using (t) using (var id = new WindowsIdentity(t.DangerousGetHandle())) {
            return new[] { id.User.Value }.Concat(id.Groups.Select(g => g.Value)).ToArray();
        }
    }
}
'@
}
$tokens = [ordered]@{}
foreach ($p in $People) { $tokens[$p.Sam] = @([FileLabTokenGroups]::Sids($p.Sam, $Domain, $p.Password)) }
[ordered]@{ server = $env:COMPUTERNAME; taken = (Get-Date).ToString('o'); shares = $shares; files = $files; tokens = $tokens } | ConvertTo-Json -Depth 6 -Compress
