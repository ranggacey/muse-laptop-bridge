<#
.SYNOPSIS
  Build MuseLaptopBridge.exe (PyInstaller, onedir) and, when Inno Setup 6
  is installed, the MuseLaptopBridge-Setup-<version>.exe installer.

  Onedir on purpose: onefile starts slower and trips antivirus false
  positives more often. The .exe is unsigned, so SmartScreen will warn on
  first run until the project ships a code-signing certificate.
#>
[CmdletBinding()]
param([switch]$SkipInstaller)

$ErrorActionPreference = 'Stop'
$repoRoot = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
Set-Location $repoRoot

python -m pip install --user pyinstaller
python -m pip install --user -r requirements-agent.txt

python -m PyInstaller `
    --noconfirm --clean --windowed --onedir `
    --name MuseLaptopBridge `
    --icon assets\icon.ico `
    --paths agent `
    --hidden-import muse_laptop_agent `
    --hidden-import muse_laptop_gui `
    --collect-submodules pystray `
    --add-data "assets;assets" `
    app\muse_laptop_bridge_app.py

Write-Host "Built dist\MuseLaptopBridge\MuseLaptopBridge.exe"

if (-not $SkipInstaller) {
    $iscc = @(
        "$env:ProgramFiles(x86)\Inno Setup 6\ISCC.exe",
        "$env:ProgramFiles\Inno Setup 6\ISCC.exe",
        "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe"
    ) | Where-Object { Test-Path $_ } | Select-Object -First 1
    if ($iscc) {
        & $iscc installer\muse-laptop-bridge.iss
        if ($LASTEXITCODE -ne 0) { throw 'Inno Setup compile failed' }
        Write-Host 'Installer built in dist\'
    } else {
        Write-Warning 'Inno Setup 6 not found; portable app is in dist\MuseLaptopBridge\. Install Inno Setup 6 and re-run to get the Setup .exe.'
    }
}
