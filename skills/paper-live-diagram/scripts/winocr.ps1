param([string]$ImgDir = "", [string]$OutDir = "", [string]$Lang = "ja", [switch]$Check)
# OCR with the OCR engine built into Windows (Windows.Media.Ocr), for scanned PDFs.
# Called by extract.py (ocr.py). Runs only on Windows PowerShell 5.1 (powershell.exe), which can load WinRT types.
# This file is kept ASCII-only: PowerShell 5.1 reads a script without BOM in the system code page.
#
#   -Check                 exit 0 if an OCR engine for -Lang can be made, else print the reason and exit 3
#   -ImgDir -OutDir -Lang  OCR every *.png in ImgDir (sorted by name) and write <name>.json to OutDir:
#                          {"w","h","angle","lines":[{"text","words":[{"t","x","y","w","h"}]}]}  (pixels of the image)
# The result for the same image is the same on every run (no randomness in the engine).
$ErrorActionPreference = "Stop"
try {
    Add-Type -AssemblyName System.Runtime.WindowsRuntime
    [void][Windows.Media.Ocr.OcrEngine, Windows.Foundation, ContentType = WindowsRuntime]
    [void][Windows.Graphics.Imaging.BitmapDecoder, Windows.Graphics, ContentType = WindowsRuntime]
    [void][Windows.Storage.StorageFile, Windows.Storage, ContentType = WindowsRuntime]
    [void][Windows.Globalization.Language, Windows.Globalization, ContentType = WindowsRuntime]
} catch {
    [Console]::Error.WriteLine("Windows OCR (WinRT) cannot be loaded: " + $_.Exception.Message)
    exit 3
}
$asTaskGeneric = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]
function Await($op, [Type]$t) {
    $task = $asTaskGeneric.MakeGenericMethod($t).Invoke($null, @($op))
    $task.Wait() | Out-Null
    $task.Result
}
$engine = $null
try {
    $engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage([Windows.Globalization.Language]::new($Lang))
} catch {
    $engine = $null
}
if ($null -eq $engine) {
    $have = @([Windows.Media.Ocr.OcrEngine]::AvailableRecognizerLanguages | ForEach-Object { $_.LanguageTag }) -join ", "
    [Console]::Error.WriteLine("no Windows OCR engine for language '" + $Lang + "' (installed: " + $have + ")")
    exit 3
}
if ($Check) {
    "ok " + $engine.RecognizerLanguage.LanguageTag
    exit 0
}
New-Item -ItemType Directory -Force $OutDir | Out-Null
foreach ($f in (Get-ChildItem $ImgDir -Filter *.png | Sort-Object Name)) {
    $file = Await ([Windows.Storage.StorageFile]::GetFileFromPathAsync($f.FullName)) ([Windows.Storage.StorageFile])
    $stream = Await ($file.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream])
    $dec = Await ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
    $bmp = Await ($dec.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
    if ($bmp.PixelWidth -gt [Windows.Media.Ocr.OcrEngine]::MaxImageDimension -or $bmp.PixelHeight -gt [Windows.Media.Ocr.OcrEngine]::MaxImageDimension) {
        [Console]::Error.WriteLine("image too large for Windows OCR: " + $f.Name)
        $stream.Dispose()
        exit 4
    }
    $res = Await ($engine.RecognizeAsync($bmp)) ([Windows.Media.Ocr.OcrResult])
    $lines = New-Object System.Collections.ArrayList
    foreach ($ln in $res.Lines) {
        $ws = New-Object System.Collections.ArrayList
        foreach ($w in $ln.Words) {
            $r = $w.BoundingRect
            [void]$ws.Add([ordered]@{ t = $w.Text; x = $r.X; y = $r.Y; w = $r.Width; h = $r.Height })
        }
        [void]$lines.Add([ordered]@{ text = $ln.Text; words = $ws })
    }
    $obj = [ordered]@{ image = $f.Name; w = $bmp.PixelWidth; h = $bmp.PixelHeight; angle = $res.TextAngle; lines = $lines }
    $json = ConvertTo-Json -InputObject $obj -Depth 6 -Compress
    [IO.File]::WriteAllText((Join-Path $OutDir ($f.BaseName + ".json")), $json, (New-Object System.Text.UTF8Encoding($false)))
    $stream.Dispose()
    "{0}: {1} lines" -f $f.Name, $lines.Count
}
exit 0
