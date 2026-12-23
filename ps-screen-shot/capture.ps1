param(
  [string]$Out = (Join-Path $env:TEMP "shot.png"),
  [int]$MaxKB = 300,
  [double]$Scale = 0.5,
  [switch]$NoVerify
)

$ErrorActionPreference = "Stop"
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing

# DPI aware: bounds must be physical pixels, otherwise the image is cropped on scaled displays.
try {
  Add-Type -Namespace W -Name Dpi -MemberDefinition '[DllImport("user32.dll")] public static extern bool SetProcessDPIAware();'
  [void][W.Dpi]::SetProcessDPIAware()
} catch { }

$outDir = Split-Path -Parent $Out
if ($outDir -and -not (Test-Path $outDir)) { New-Item -ItemType Directory -Path $outDir -Force | Out-Null }

# VirtualScreen covers every monitor; PrimaryScreen covers only one.
$b = [System.Windows.Forms.SystemInformation]::VirtualScreen
$bmp = New-Object System.Drawing.Bitmap $b.Width, $b.Height
$g = [System.Drawing.Graphics]::FromImage($bmp)
$g.CopyFromScreen($b.Left, $b.Top, 0, 0, $bmp.Size)
$bmp.Save($Out, [System.Drawing.Imaging.ImageFormat]::Png)
$g.Dispose()
$bmp.Dispose()

$size = (Get-Item $Out).Length
Write-Output ("saved={0} bytes={1} size={2}x{3}" -f $Out, $size, $b.Width, $b.Height)

$target = $Out
if ($size -gt ($MaxKB * 1024)) {
  $src = [System.Drawing.Bitmap]::FromFile($Out)
  $w = [int][math]::Max(1, [math]::Round($src.Width * $Scale))
  $h = [int][math]::Max(1, [math]::Round($src.Height * $Scale))
  $small = New-Object System.Drawing.Bitmap $w, $h
  $sg = [System.Drawing.Graphics]::FromImage($small)
  $sg.InterpolationMode = [System.Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic
  $sg.PixelOffsetMode = [System.Drawing.Drawing2D.PixelOffsetMode]::HighQuality
  $sg.DrawImage($src, 0, 0, $w, $h)
  $sg.Dispose()
  $src.Dispose()

  $target = [System.IO.Path]::Combine(
    [System.IO.Path]::GetDirectoryName($Out),
    [System.IO.Path]::GetFileNameWithoutExtension($Out) + "_half.png"
  )
  $small.Save($target, [System.Drawing.Imaging.ImageFormat]::Png)
  $small.Dispose()
  Write-Output ("shrunk={0} bytes={1} size={2}x{3}" -f $target, (Get-Item $target).Length, $w, $h)
}

if (-not $NoVerify) {
  $img = [System.Drawing.Bitmap]::FromFile($target)
  $colors = New-Object 'System.Collections.Generic.HashSet[int]'
  $sum = 0.0
  $n = 0
  for ($y = 0; $y -lt $img.Height; $y += 8) {
    for ($x = 0; $x -lt $img.Width; $x += 8) {
      $c = $img.GetPixel($x, $y)
      [void]$colors.Add($c.ToArgb())
      $sum += ($c.R + $c.G + $c.B) / 3.0
      $n++
    }
  }
  $img.Dispose()
  $distinct = $colors.Count
  $avg = [math]::Round($sum / [math]::Max(1, $n), 1)
  $verdict = if ($distinct -ge 50 -and $avg -gt 5 -and $avg -lt 250) { "REAL" } else { "BLANK_OR_BLACK" }
  Write-Output ("verdict={0} distinct={1} avgLum={2} samples={3}" -f $verdict, $distinct, $avg, $n)
}
