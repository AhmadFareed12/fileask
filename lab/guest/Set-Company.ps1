<#
.SYNOPSIS
    Runs inside DC1 as CONTOSO\Administrator. Builds the company from company.json: OUs, people, AGDLP groups
    (users -> global groups -> domain-local groups -> permissions), share folders with NTFS permissions, SMB shares
    with share permissions and access-based enumeration, home folders, and the traps that live in permissions.
    Safe to run again: what exists is kept, permissions are set again.
#>
param(
    [Parameter(Mandatory = $true)][string]$Design,
    [Parameter(Mandatory = $true)][object[]]$People      # { Sam, Password }
)
$ErrorActionPreference = 'Stop'
Import-Module ActiveDirectory
$d = Get-Content -LiteralPath $Design -Raw -Encoding UTF8 | ConvertFrom-Json
$dom = Get-ADDomain
$netbios = $dom.NetBIOSName
$root = $d.sharesRoot
$FSR = [System.Security.AccessControl.FileSystemRights]

function OuDn([string]$Path) {
    $dn = $dom.DistinguishedName
    foreach ($p in @($d.baseOu) + @($Path -split '/' | Where-Object { $_ })) { $dn = "OU=$p,$dn" }
    $dn
}

# --- OUs ---------------------------------------------------------------------------------------------------------
foreach ($ou in @('') + @($d.ous)) {
    $dn = OuDn $ou
    if (-not (Get-ADOrganizationalUnit -Filter "DistinguishedName -eq '$dn'" -ErrorAction SilentlyContinue)) {
        $name = ($dn -split ',')[0] -replace '^OU=', ''
        $parent = $dn.Substring($dn.IndexOf(',') + 1)
        New-ADOrganizationalUnit -Name $name -Path $parent -ProtectedFromAccidentalDeletion $false
    }
}

# --- People ------------------------------------------------------------------------------------------------------
foreach ($p in $d.people) {
    $pw = ($People | Where-Object { $_.Sam -eq $p.sam }).Password
    if (-not $pw) { throw "No password given for $($p.sam)." }
    $sec = ConvertTo-SecureString $pw -AsPlainText -Force
    $name = "$($p.given) $($p.surname)"
    $upn = "$($p.sam)@$($dom.DNSRoot)"
    if (-not (Get-ADUser -Filter "sAMAccountName -eq '$($p.sam)'")) {
        New-ADUser -Name $name -GivenName $p.given -Surname $p.surname -DisplayName $name -SamAccountName $p.sam `
            -UserPrincipalName $upn -EmailAddress $upn -Title $p.title -Department $p.department -Company $d.company `
            -Office $p.office -Path (OuDn $p.ou) -AccountPassword $sec -Enabled $true -PasswordNeverExpires $true `
            -ChangePasswordAtLogon $false -HomeDrive 'H:' -HomeDirectory "\\$($d.server)\Users$\$($p.sam)"
    } else {
        Set-ADAccountPassword -Identity $p.sam -Reset -NewPassword $sec
        Enable-ADAccount -Identity $p.sam
    }
}

# --- Groups (AGDLP) ----------------------------------------------------------------------------------------------
foreach ($g in $d.groups) {
    $ou = if ($g.scope -eq 'Global') { 'Groups/Global' } else { 'Groups/Domain Local' }
    if (-not (Get-ADGroup -Filter "Name -eq '$($g.name)'")) {
        New-ADGroup -Name $g.name -SamAccountName $g.name -GroupScope $g.scope -GroupCategory Security -Path (OuDn $ou) -Description $g.description
    }
}
foreach ($g in $d.groups) {
    $want = @($g.members)
    $have = @(Get-ADGroupMember -Identity $g.name | ForEach-Object { $_.SamAccountName })
    $add = @($want | Where-Object { $have -notcontains $_ })
    if ($add.Count) { Add-ADGroupMember -Identity $g.name -Members $add }
}

# --- Permissions helpers -----------------------------------------------------------------------------------------
$wellKnown = @{
    'SYSTEM' = 'S-1-5-18'; 'NT AUTHORITY\SYSTEM' = 'S-1-5-18'
    'Administrators' = 'S-1-5-32-544'; 'BUILTIN\Administrators' = 'S-1-5-32-544'
    'BUILTIN\Users' = 'S-1-5-32-545'
    'Authenticated Users' = 'S-1-5-11'; 'NT AUTHORITY\Authenticated Users' = 'S-1-5-11'
}
function Sid([string]$Who) {
    if ($wellKnown.ContainsKey($Who)) { return New-Object System.Security.Principal.SecurityIdentifier($wellKnown[$Who]) }
    (New-Object System.Security.Principal.NTAccount($netbios, $Who)).Translate([System.Security.Principal.SecurityIdentifier])
}
function AccountName([string]$Who) { (Sid $Who).Translate([System.Security.Principal.NTAccount]).Value }
function Rule($Ace) {
    $type = if ($Ace.PSObject.Properties['type'] -and $Ace.type -eq 'Deny') { 'Deny' } else { 'Allow' }
    $rights = switch ($Ace.rights) {
        'Full'      { $FSR::FullControl }
        'Modify'    { $FSR::Modify -bor $FSR::Synchronize }
        'Read'      { if ($type -eq 'Deny') { $FSR::Read } else { $FSR::ReadAndExecute -bor $FSR::Synchronize } }   # a deny never takes Synchronize
        'WriteOnly' { $FSR::CreateFiles -bor $FSR::AppendData -bor $FSR::WriteAttributes -bor $FSR::WriteExtendedAttributes -bor $FSR::Synchronize }
        default     { throw "Unknown rights '$($Ace.rights)'." }
    }
    $inherit = if ($Ace.PSObject.Properties['scope'] -and $Ace.scope -eq 'ThisFolderOnly') { 'None' } else { 'ContainerInherit, ObjectInherit' }
    New-Object System.Security.AccessControl.FileSystemAccessRule((Sid $Ace.who), $rights, $inherit, 'None', $type)
}
function FileRule($Ace) {
    $r = Rule $Ace
    New-Object System.Security.AccessControl.FileSystemAccessRule($r.IdentityReference, $r.FileSystemRights, 'None', 'None', $r.AccessControlType)
}
$base = @([pscustomobject]@{ who = 'SYSTEM'; rights = 'Full' }, [pscustomobject]@{ who = 'BUILTIN\Administrators'; rights = 'Full' })

# Protected: inheritance off, only SYSTEM, Administrators and the given entries. Otherwise: entries added to what is inherited.
function Set-FolderAcl([string]$Path, $Aces, [bool]$Protect) {
    $acl = Get-Acl -LiteralPath $Path
    if ($Protect) {
        $acl.SetAccessRuleProtection($true, $false)
        foreach ($r in @($acl.GetAccessRules($true, $false, [System.Security.Principal.SecurityIdentifier]))) { [void]$acl.RemoveAccessRuleSpecific($r) }
        foreach ($a in $base) { $acl.AddAccessRule((Rule $a)) }
    }
    foreach ($a in @($Aces)) { if ($a) { $acl.AddAccessRule((Rule $a)) } }
    Set-Acl -LiteralPath $Path -AclObject $acl
}

# --- Folders, permissions, shares --------------------------------------------------------------------------------
New-Item -ItemType Directory -Path $root -Force | Out-Null
Set-FolderAcl -Path $root -Aces @() -Protect $true
$report = @()
foreach ($sh in $d.shares) {
    $path = Join-Path $root $sh.folder
    New-Item -ItemType Directory -Path $path -Force | Out-Null
    Set-FolderAcl -Path $path -Aces $sh.acl -Protect $true
    foreach ($f in @($sh.folders)) {
        $fp = Join-Path $path $f.path
        New-Item -ItemType Directory -Path $fp -Force | Out-Null
        $protect = [bool]($f.PSObject.Properties['protect'] -and $f.protect)
        $aces = if ($f.PSObject.Properties['acl']) { $f.acl } else { @() }
        if ($protect -or @($aces).Count) { Set-FolderAcl -Path $fp -Aces $aces -Protect $protect }
    }
    if ($sh.PSObject.Properties['homes'] -and $sh.homes) {
        foreach ($p in $d.people) {
            $hp = Join-Path $path $p.sam
            New-Item -ItemType Directory -Path $hp -Force | Out-Null
            Set-FolderAcl -Path $hp -Aces @([pscustomobject]@{ who = $p.sam; rights = 'Modify' }) -Protect $true
        }
    }
    $full = @(); $change = @(); $read = @()
    foreach ($sp in $sh.sharePermissions) {
        $n = AccountName $sp.who
        switch ($sp.rights) { 'Full' { $full += $n } 'Change' { $change += $n } 'Read' { $read += $n } default { throw "Unknown share right $($sp.rights)" } }
    }
    if (Get-SmbShare -Name $sh.name -ErrorAction SilentlyContinue) { Remove-SmbShare -Name $sh.name -Force }
    $params = @{ Name = $sh.name; Path = $path; Description = $sh.description; FolderEnumerationMode = 'AccessBased'; CachingMode = 'None' }
    if ($full) { $params.FullAccess = $full }; if ($change) { $params.ChangeAccess = $change }; if ($read) { $params.ReadAccess = $read }
    New-SmbShare @params | Out-Null
    $report += "share \\$($d.server)\$($sh.name) -> $path; share permissions: " + ((Get-SmbShareAccess -Name $sh.name | ForEach-Object { "$($_.AccountName) $($_.AccessRight)" }) -join ', ') + "; ABE: $((Get-SmbShare -Name $sh.name).FolderEnumerationMode)"
}

# --- What was built ----------------------------------------------------------------------------------------------
$baseDn = OuDn ''
"OUs: {0}, people: {1}, groups: {2} global + {3} domain-local, shares: {4}" -f `
    @(Get-ADOrganizationalUnit -SearchBase $baseDn -Filter *).Count, @(Get-ADUser -SearchBase $baseDn -Filter *).Count, `
    @(Get-ADGroup -SearchBase $baseDn -Filter "GroupScope -eq 'Global'").Count, @(Get-ADGroup -SearchBase $baseDn -Filter "GroupScope -eq 'DomainLocal'").Count, `
    @(Get-SmbShare | Where-Object { $_.Path -like "$root\*" }).Count
$report
$nested = @(Get-ADGroupMember -Identity 'DL-Projects-Modify' -Recursive | ForEach-Object { $_.SamAccountName })
"nested: DL-Projects-Modify reaches {0}" -f ($nested -join ', ')
