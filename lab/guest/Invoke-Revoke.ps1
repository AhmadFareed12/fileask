<#
.SYNOPSIS
    The scripted revoke (trap T7): the actions listed under T7 in company.json, in two parts.
      -Part Directory   on DC1: group-remove takes a person out of a group, an AD change that touches no file
      -Part Files       on FS1: ace-remove takes a group's entry off a folder, inherited by the files below it
    Returns what was done and when, for the later "how fast does a revoke reach the tool" test.
#>
param(
    [Parameter(Mandatory = $true)][ValidateSet('Directory', 'Files')][string]$Part,
    [Parameter(Mandatory = $true)][string]$Design
)
$ErrorActionPreference = 'Stop'
$d = Get-Content -LiteralPath $Design -Raw -Encoding UTF8 | ConvertFrom-Json
$t7 = $d.traps | Where-Object { $_.id -eq 'T7' }
foreach ($a in $t7.actions) {
    if ($Part -eq 'Directory' -and $a.type -eq 'group-remove') {
        Import-Module ActiveDirectory
        Remove-ADGroupMember -Identity $a.group -Members $a.member -Confirm:$false
        [pscustomobject]@{ at = (Get-Date).ToString('o'); action = "removed $($a.member) from $($a.group) (on $env:COMPUTERNAME)" }
    } elseif ($Part -eq 'Files' -and $a.type -eq 'ace-remove') {
        $sh = $d.shares | Where-Object { $_.name -eq $a.share }
        $path = Join-Path (Join-Path $d.sharesRoot $sh.folder) $a.path
        $sid = (New-Object System.Security.Principal.NTAccount($d.netbios, $a.who)).Translate([System.Security.Principal.SecurityIdentifier])
        $acl = Get-Acl -LiteralPath $path
        $n = 0
        foreach ($r in @($acl.GetAccessRules($true, $false, [System.Security.Principal.SecurityIdentifier]))) {
            if ($r.IdentityReference -eq $sid) { [void]$acl.RemoveAccessRuleSpecific($r); $n++ }
        }
        if (-not $n) { throw "No entry for $($a.who) on $path." }
        Set-Acl -LiteralPath $path -AclObject $acl
        [pscustomobject]@{ at = (Get-Date).ToString('o'); action = "removed $($a.who) from $path (on $env:COMPUTERNAME)" }
    } elseif ($a.type -notin 'group-remove', 'ace-remove') { throw "Unknown revoke action $($a.type)." }
}
