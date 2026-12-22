$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Drawing

$art = Join-Path $PSScriptRoot 'art'
[void][System.IO.Directory]::CreateDirectory($art)

function New-Brush([string]$Hex) {
    [System.Drawing.SolidBrush]::new([System.Drawing.ColorTranslator]::FromHtml($Hex))
}

function Draw-Glyph($Graphics, [float]$CenterX, [float]$CenterY, [float]$Scale) {
    $pen = [System.Drawing.Pen]::new([System.Drawing.ColorTranslator]::FromHtml('#513A2D'), 7 * $Scale)
    try {
        $pen.StartCap = $pen.EndCap = [System.Drawing.Drawing2D.LineCap]::Round
        $pen.LineJoin = [System.Drawing.Drawing2D.LineJoin]::Round
        $Graphics.DrawLine($pen, $CenterX, $CenterY - 22 * $Scale, $CenterX, $CenterY + 19 * $Scale)
        $Graphics.DrawLines($pen, [System.Drawing.PointF[]]@(
            [System.Drawing.PointF]::new($CenterX - 16 * $Scale, $CenterY + 4 * $Scale),
            [System.Drawing.PointF]::new($CenterX, $CenterY + 20 * $Scale),
            [System.Drawing.PointF]::new($CenterX + 16 * $Scale, $CenterY + 4 * $Scale)
        ))
    } finally { $pen.Dispose() }
}

$sage = New-Brush '#B8C6AE'
try {
    $welcome = [System.Drawing.Bitmap]::new(492, 942)
    $graphics = [System.Drawing.Graphics]::FromImage($welcome)
    try {
        $graphics.SmoothingMode = [System.Drawing.Drawing2D.SmoothingMode]::AntiAlias
        $graphics.Clear([System.Drawing.Color]::White)
        $graphics.FillEllipse($sage, 148, 373, 196, 196)
        Draw-Glyph $graphics 246 471 2.45
        $welcome.Save((Join-Path $art 'welcome.png'), [System.Drawing.Imaging.ImageFormat]::Png)
    } finally { $graphics.Dispose(); $welcome.Dispose() }

    $small = [System.Drawing.Bitmap]::new(144, 144)
    $graphics = [System.Drawing.Graphics]::FromImage($small)
    try {
        $graphics.SmoothingMode = [System.Drawing.Drawing2D.SmoothingMode]::AntiAlias
        $graphics.FillEllipse($sage, 6, 6, 132, 132)
        Draw-Glyph $graphics 72 72 1.65
        $small.Save((Join-Path $art 'small.png'), [System.Drawing.Imaging.ImageFormat]::Png)
    } finally { $graphics.Dispose(); $small.Dispose() }
} finally {
    $sage.Dispose()
}
