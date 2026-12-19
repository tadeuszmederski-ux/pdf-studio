$ErrorActionPreference = "Stop"

Write-Host "Sprawdzanie PyInstaller..."
python -m PyInstaller --version 2>$null
if ($LASTEXITCODE -ne 0) {
    Write-Host "Instalowanie PyInstaller..."
    python -m pip install pyinstaller
}

Write-Host "Budowanie paczki PDF Studio..."
python -m PyInstaller --noconfirm --clean pdf_studio.spec

$distDir = Join-Path $PSScriptRoot "dist\PDF Studio"
$zipPath = Join-Path $PSScriptRoot "dist\PDF-Studio-win64.zip"

if (Test-Path $zipPath) {
    Remove-Item $zipPath -Force
}

Compress-Archive -Path $distDir -DestinationPath $zipPath
Write-Host "Gotowe! Paczka do wyslania lub wrzucenia na GitHub Releases:"
Write-Host $zipPath
