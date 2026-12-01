# Build a Windows onedir bundle of Picture2SVG.
# Usage:  powershell -File scripts\build_win.ps1
param([string]$PythonExe = ".\.venv\Scripts\python.exe")

$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)

Write-Host "==> install pyinstaller"
uv pip install --python $PythonExe pyinstaller

Write-Host "==> build"
& $PythonExe -m PyInstaller scripts\picture2svg.spec --noconfirm --clean | Out-Null
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed" }

Write-Host "==> done: dist\Picture2SVG\Picture2SVG.exe"
Get-ChildItem dist\Picture2SVG | Select-Object -First 5 Name
