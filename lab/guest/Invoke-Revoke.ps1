<#
.SYNOPSIS
    The scripted revoke (trap T7), inside DC1: the actions listed under T7 in company.json.
      group-remove  takes a person out of a group: an AD change that touches no file
      ace-remove    takes a group's entry off a folder: a permission change, inherited by the files below it
    Returns what was done and when, for the later "how fast does a revoke reach the tool" test.
#>
param([Parameter(Mandatory = $true)][string]$Design)
$ErrorActionPreference = 'Stop'
Import-Module ActiveDirectory
$d = Get-Content -LiteralPath $Design -Raw -Encoding UTF8 | ConvertFrom-Json
$netbios = (Get-ADDomain).NetBIOSName
$t7 = $d.traps | Where-Object { $_.id -eq 'T7' }
foreach ($a in $t7.actions) {
    switch ($a.type) {
        'group-remove' {
            Remove-ADGroupMember -Identity $a.group -Members $a.member -Confirm:$false
            [pscustomobject]@{ at = (Get-Date).ToString('o'); action = "removed $($a.member) from $($a.group)" }
        }
        'ace-remove' {
            $sh = $d.shares | Where-Object { $_.name -eq $a.share }
            $path = Join-Path (Join-Path $d.sharesRoot $sh.folder) $a.path
            $sid = (New-Object System.Security.Principal.NTAccount($netbios, $a.who)).Translate([System.Security.Principal.SecurityIdentifier])
            $acl = Get-Acl -LiteralPath $path
            $n = 0
            foreach ($r in @($acl.GetAccessRules($true, $false, [System.Security.Principal.SecurityIdentifier]))) {
                if ($r.IdentityReference -eq $sid) { [void]$acl.RemoveAccessRuleSpecific($r); $n++ }
            }
            if (-not $n) { throw "No entry for $($a.who) on $path." }
            Set-Acl -LiteralPath $path -AclObject $acl
            [pscustomobject]@{ at = (Get-Date).ToString('o'); action = "removed $($a.who) from $path" }
        }
        default { throw "Unknown revoke action $($a.type)." }
    }
}
