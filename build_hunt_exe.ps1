param([string]$TesseractDir = "C:\Program Files\Tesseract-OCR")
$ErrorActionPreference = "Stop"
$python = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
if (-not (Test-Path -LiteralPath $python)) { throw "Crea .venv e instala requirements.txt primero." }
if (Get-Process -Name "HuntAgent" -ErrorAction SilentlyContinue) {
    throw "Cierra HuntAgent.exe antes de reconstruirlo."
}

Push-Location $PSScriptRoot
try {
    $version = & $python -B -c "from hunt_config import VERSION; print(VERSION)"
    if ($LASTEXITCODE -ne 0 -or $version -notmatch '^\d+\.\d+\.\d+$') { throw "Version no valida" }
    & $python -B -m unittest discover -s tests -p "test_hunt*.py"
    if ($LASTEXITCODE -ne 0) { throw "Fallaron las pruebas de Hunt Agent" }

    $ocr = Get-Content -Raw -LiteralPath 'assets\ocr-windows.json' | ConvertFrom-Json
    $files = [ordered]@{
        'HuntAgent.exe' = "$PSScriptRoot\HuntAgent.exe"
        'LEEME.txt' = "$PSScriptRoot\LEEME.txt"
        'README-EN.txt' = "$PSScriptRoot\README-EN.txt"
        'README.md' = "$PSScriptRoot\README.md"
        'README-EN.md' = "$PSScriptRoot\README-EN.md"
        'docs/hunt-agent.png' = "$PSScriptRoot\docs\hunt-agent.png"
        'docs/hunt-agent-en.png' = "$PSScriptRoot\docs\hunt-agent-en.png"
        'docs/almacenamiento.png' = "$PSScriptRoot\docs\almacenamiento.png"
        'docs/limits-en.png' = "$PSScriptRoot\docs\limits-en.png"
        'assets/Display_resolution.png' = "$PSScriptRoot\assets\Display_resolution.png"
        'assets/Phone_setting.png' = "$PSScriptRoot\assets\Phone_setting.png"
        'assets/ADB_setting.png' = "$PSScriptRoot\assets\ADB_setting.png"
        'tesseract/licenses/NOTICE.txt' = "$PSScriptRoot\assets\ocr-notices.txt"
    }
    foreach ($entry in $ocr.PSObject.Properties) {
        if ($entry.Name -notmatch '^(tesseract\.exe|[a-zA-Z0-9+_.-]+\.dll|tessdata/eng\.traineddata)$') {
            throw "Nombre OCR no valido: $($entry.Name)"
        }
        $source = Join-Path $TesseractDir $entry.Name
        if ((Get-FileHash -Algorithm SHA256 -LiteralPath $source).Hash -ne $entry.Value) {
            throw "El OCR no coincide con el manifiesto de Tesseract 5.5.0.20241111: $source"
        }
        $files["tesseract/$($entry.Name)"] = $source
    }

    $manifest = Get-Content -Raw -LiteralPath 'assets\templates.json' | ConvertFrom-Json
    $data = @('--add-data', "$PSScriptRoot/assets/templates.json:assets")
    foreach ($entry in $manifest.PSObject.Properties) {
        if ($entry.Name -notmatch '^[a-z0-9_]+$') { throw "Nombre de plantilla no valido" }
        $file = "assets/$($entry.Name).png"
        if ((Get-FileHash -Algorithm SHA256 -LiteralPath $file).Hash -ne $entry.Value) {
            throw "Plantilla modificada: $file"
        }
        $data += @('--add-data', "$($PSScriptRoot)/$($file):assets")
    }
    $options = @('--noconfirm', '--onefile', '--noconsole', '--name', 'HuntAgent',
        '--distpath', $PSScriptRoot, '--workpath', '.pyinstaller/work',
        '--specpath', '.pyinstaller/spec')
    & $python -m PyInstaller @options @data 'Iniciar_Caza.pyw'
    if ($LASTEXITCODE -ne 0) { throw "Fallo PyInstaller" }

    $dist = Join-Path $PSScriptRoot "dist"
    New-Item -ItemType Directory -Path $dist -Force | Out-Null
    $zip = Join-Path $dist "HuntAgent-v$version-Windows.zip"
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    $staged = Join-Path $dist "HuntAgent-$([guid]::NewGuid()).tmp"
    $archive = [System.IO.Compression.ZipFile]::Open($staged, 'Create')
    try {
        foreach ($item in $files.GetEnumerator()) {
            [System.IO.Compression.ZipFileExtensions]::CreateEntryFromFile(
                $archive, $item.Value, $item.Key) | Out-Null
        }
    } finally {
        $archive.Dispose()
    }
    Move-Item -LiteralPath $staged -Destination $zip -Force
    $hash = (Get-FileHash -LiteralPath $zip -Algorithm SHA256).Hash.ToLowerInvariant()
    "$hash  $(Split-Path $zip -Leaf)" | Set-Content -LiteralPath "$zip.sha256" -Encoding ascii
    & $python -B tests/check_release.py $zip
    if ($LASTEXITCODE -ne 0) { throw "No se pudo validar el ZIP" }
    Write-Host "Paquete creado: $zip"
}
finally {
    Pop-Location
}
