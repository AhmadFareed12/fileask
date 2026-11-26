<#
.SYNOPSIS
    Builds AskContoso.exe, the Windows app, with the C# compiler that ships in every Windows (.NET Framework 4.8:
    C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe). No Visual Studio, no SDK, no packages.

.EXAMPLE
    .\client\build.ps1                    # -> <cache>\client-dist\AskContoso.exe (FILEASK_CACHE, or G:\Lab\cache\fileask)
    .\client\build.ps1 -Out C:\Temp
#>
param([string]$Out)
$ErrorActionPreference = 'Stop'
if (-not $Out) {
    $cache = if ($env:FILEASK_CACHE) { $env:FILEASK_CACHE } elseif (Test-Path 'G:\Lab\cache\fileask') { 'G:\Lab\cache\fileask' } else { Join-Path (Split-Path -Parent $PSScriptRoot) 'data' }
    $Out = Join-Path $cache 'client-dist'
}
New-Item -ItemType Directory -Force -Path $Out | Out-Null
$fw = 'C:\Windows\Microsoft.NET\Framework64\v4.0.30319'
$csc = Join-Path $fw 'csc.exe'
if (-not (Test-Path $csc)) { throw "No C# compiler at $csc (.NET Framework 4.x is part of Windows; is this a 64-bit Windows?)" }
$refs = @('System.dll', 'System.Core.dll', 'System.Net.Http.dll', 'System.Web.Extensions.dll', 'Microsoft.CSharp.dll', 'System.Xaml.dll',
          'WPF\PresentationFramework.dll', 'WPF\PresentationCore.dll', 'WPF\WindowsBase.dll') | ForEach-Object { '/r:' + (Join-Path $fw $_) }
$exe = Join-Path $Out 'AskContoso.exe'
$t0 = Get-Date
& $csc /nologo /target:winexe /platform:anycpu /optimize+ /codepage:65001 /warn:1 "/out:$exe" `
    "/win32icon:$PSScriptRoot\AskContoso.ico" "/win32manifest:$PSScriptRoot\app.manifest" @refs "$PSScriptRoot\AskContoso.cs"
if ($LASTEXITCODE) { throw "csc failed ($LASTEXITCODE)" }
Copy-Item -LiteralPath "$PSScriptRoot\AskContoso.ico" -Destination $Out -Force
"{0}: {1:N0} KB, in {2:N1} s" -f $exe, ((Get-Item $exe).Length / 1KB), ((Get-Date) - $t0).TotalSeconds
