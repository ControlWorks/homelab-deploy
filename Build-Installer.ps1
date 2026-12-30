# Produces an unsigned Windows executable locally. Does not run or install the application.
[CmdletBinding()]
param()
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
if (-not (Test-Path '.venv-build\Scripts\python.exe')) {
    & py -3.12 -m venv .venv-build
    if ($LASTEXITCODE -ne 0) { throw 'Install Python 3.12 x64 and retry.' }
}
$python = Join-Path $PSScriptRoot '.venv-build\Scripts\python.exe'
& $python -m pip install -r requirements-build.txt
if ($LASTEXITCODE -ne 0) { throw 'Dependency installation failed.' }
& $python -m PyInstaller --noconfirm --clean --windowed --onedir --name HomeLabDeploy --collect-all PySide6 launch_gui.py
if ($LASTEXITCODE -ne 0) { throw 'Build failed.' }
Write-Host 'Built dist\HomeLabDeploy\HomeLabDeploy.exe. Distribute the whole HomeLabDeploy directory plus docs and Prepare-Windows.ps1. Unsigned; validate on a test machine.'
