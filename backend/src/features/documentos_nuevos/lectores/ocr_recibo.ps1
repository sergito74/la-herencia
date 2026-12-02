param([Parameter(Mandatory=$true)][string]$Imagen)

$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
Add-Type -AssemblyName System.Runtime.WindowsRuntime

$null = [Windows.Storage.StorageFile, Windows.Storage, ContentType=WindowsRuntime]
$null = [Windows.Storage.Streams.IRandomAccessStream, Windows.Storage.Streams, ContentType=WindowsRuntime]
$null = [Windows.Graphics.Imaging.BitmapDecoder, Windows.Graphics.Imaging, ContentType=WindowsRuntime]
$null = [Windows.Graphics.Imaging.SoftwareBitmap, Windows.Graphics.Imaging, ContentType=WindowsRuntime]
$null = [Windows.Media.Ocr.OcrEngine, Windows.Media.Ocr, ContentType=WindowsRuntime]
$null = [Windows.Media.Ocr.OcrResult, Windows.Media.Ocr, ContentType=WindowsRuntime]
$null = [Windows.Globalization.Language, Windows.Globalization, ContentType=WindowsRuntime]

$asTask = [System.WindowsRuntimeSystemExtensions].GetMethods() |
    Where-Object { $_.Name -eq 'AsTask' -and $_.IsGenericMethod -and
        $_.GetParameters().Count -eq 1 -and
        $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' } |
    Select-Object -First 1

function Wait-Result($operacion, [type]$tipo) {
    $task = $asTask.MakeGenericMethod($tipo).Invoke($null, @($operacion))
    return $task.GetAwaiter().GetResult()
}

$archivo = Wait-Result ([Windows.Storage.StorageFile]::GetFileFromPathAsync($Imagen)) ([Windows.Storage.StorageFile])
$stream = Wait-Result ($archivo.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream])
try {
    $decoder = Wait-Result ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
    $bitmap = Wait-Result ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
    try {
        $idioma = [Windows.Media.Ocr.OcrEngine]::AvailableRecognizerLanguages |
            Where-Object { $_.LanguageTag -like 'es-*' } | Select-Object -First 1
        $motor = if ($idioma) { [Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage($idioma) }
                 else { [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages() }
        if (-not $motor) { throw 'No hay un idioma instalado para reconocimiento de texto.' }
        $resultado = Wait-Result ($motor.RecognizeAsync($bitmap)) ([Windows.Media.Ocr.OcrResult])
        $resultado.Lines | ForEach-Object { $_.Text }
    } finally {
        $bitmap.Dispose()
    }
} finally {
    $stream.Dispose()
}
