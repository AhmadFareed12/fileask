<#
.SYNOPSIS
    Saves what a lab VM's screen shows right now as a PNG, through Hyper-V's own thumbnail API (no tools inside the VM).
    By default at the VM's own screen size. Hyper-V scales the picture down, never up: asking for more than the VM's
    screen fails with code 32775 (that is why the Windows 10 VMs, at 1024x768, gave no pictures at 1280x800).
.EXAMPLE
    .\Save-VMScreen.ps1 -Vm win11-26h2 -Path C:\Temp\screen.png
#>
param([Parameter(Mandatory = $true)][string]$Vm, [Parameter(Mandatory = $true)][string]$Path, [int]$Width = 0, [int]$Height = 0)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Drawing
$ns = 'root\virtualization\v2'
$svc = Get-CimInstance -Namespace $ns -ClassName Msvm_VirtualSystemManagementService
$cs = Get-CimInstance -Namespace $ns -ClassName Msvm_ComputerSystem -Filter "ElementName='$Vm'"
$vssd = Get-CimAssociatedInstance -InputObject $cs -ResultClassName Msvm_VirtualSystemSettingData | Where-Object { $_.VirtualSystemType -eq 'Microsoft:Hyper-V:System:Realized' } | Select-Object -First 1
$head = Get-CimAssociatedInstance -InputObject $cs -ResultClassName Msvm_VideoHead | Select-Object -First 1
$cw = 0; $ch = 0; if ($head) { $cw = [int]$head.CurrentHorizontalResolution; $ch = [int]$head.CurrentVerticalResolution }
if (-not $Width -or ($cw -and $Width -gt $cw)) { $Width = $cw }
if (-not $Height -or ($ch -and $Height -gt $ch)) { $Height = $ch }
if (-not $Width -or -not $Height) { throw "$Vm shows no picture right now (switched off, or text mode)." }
$r = Invoke-CimMethod -InputObject $svc -MethodName GetVirtualSystemThumbnailImage -Arguments @{ TargetSystem = $vssd; WidthPixels = [uint16]$Width; HeightPixels = [uint16]$Height }
if ($r.ReturnValue -ne 0 -or -not $r.ImageData) { throw "Hyper-V returned no image (code $($r.ReturnValue))." }
$bytes = [byte[]]$r.ImageData
$bmp = New-Object System.Drawing.Bitmap($Width, $Height, [System.Drawing.Imaging.PixelFormat]::Format16bppRgb565)
$lock = $bmp.LockBits((New-Object System.Drawing.Rectangle(0, 0, $Width, $Height)), [System.Drawing.Imaging.ImageLockMode]::WriteOnly, $bmp.PixelFormat)
[System.Runtime.InteropServices.Marshal]::Copy($bytes, 0, $lock.Scan0, [Math]::Min($bytes.Length, $lock.Stride * $Height))
$bmp.UnlockBits($lock)
New-Item -ItemType Directory -Path (Split-Path -Parent $Path) -Force | Out-Null
$bmp.Save($Path, [System.Drawing.Imaging.ImageFormat]::Png)
$bmp.Dispose()
