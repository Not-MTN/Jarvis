<#
.SYNOPSIS
    Build the Windows installer for J.A.R.V.I.S. (Electron HUD + frozen Python core).

.DESCRIPTION
    Two artifacts are produced:
      1. dist\jarvis-core\jarvis-core.exe  - the FastAPI core, frozen with PyInstaller
      2. dist\installer\Jarvis-Setup-<version>.exe - the NSIS installer (Electron + core)

.PARAMETER SkipCore
    Reuse an existing dist\jarvis-core build (iterating on the HUD only).

.PARAMETER SkipInstaller
    Stop after the core binary is built (useful on a CI cache warm-up).

.EXAMPLE
    powershell -ExecutionPolicy Bypass -File packaging\build_windows.ps1
#>
param(
    [switch]$SkipCore,
    [switch]$SkipInstaller,
    [switch]$Portable,
    [string]$SignThumbprint = ""
)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

function Step($text) { Write-Host "`n=== $text ===" -ForegroundColor Cyan }
function Fail($text) { Write-Host "FAILED: $text" -ForegroundColor Red; exit 1 }

Step 'Toolchain check'
$python = if ($env:JARVIS_PY) { $env:JARVIS_PY } else { 'python' }
& $python --version 2>$null | Out-Null
if ($LASTEXITCODE -ne 0) { Fail 'python is not on PATH (set $env:JARVIS_PY to override).' }
& node --version | Out-Null
if ($LASTEXITCODE -ne 0) { Fail 'node is not on PATH (install Node 20+).' }
Write-Host "python: $(& $python --version)  node: $(& node --version)"

$pkg = Get-Content "$root\package.json" -Raw | ConvertFrom-Json
$version = $pkg.version
Write-Host "Jarvis version: $version"

if (-not $SkipCore) {
    Step 'Python dependencies'
    & $python -m pip install --upgrade pip --quiet
    & $python -m pip install -r requirements.txt --quiet
    & $python -m pip install "pyinstaller>=6.6,<7" --quiet
    if ($LASTEXITCODE -ne 0) { Fail 'pip install failed.' }

    Step 'Freezing the core (PyInstaller)'
    if (Test-Path "$root\dist\jarvis-core") { Remove-Item "$root\dist\jarvis-core" -Recurse -Force }
    & $python -m PyInstaller --clean --noconfirm "$root\packaging\jarvis.spec"
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path "$root\dist\jarvis-core\jarvis-core.exe")) {
        Fail 'PyInstaller did not produce dist\jarvis-core\jarvis-core.exe.'
    }
    Write-Host "core binary: $root\dist\jarvis-core\jarvis-core.exe"
}

if ($Portable) {
    Step 'Portable package (--Portable)'
    $portableDir = "$root\dist\portable"
    if (Test-Path $portableDir) { Remove-Item $portableDir -Recurse -Force }
    New-Item -ItemType Directory -Force -Path $portableDir | Out-Null
    # Copy core binary
    if (Test-Path "$root\dist\jarvis-core") {
        Copy-Item "$root\dist\jarvis-core" "$portableDir\jarvis-core" -Recurse
    }
    # Copy HUD app
    Copy-Item "$root\hud_app" "$portableDir\hud_app" -Recurse
    Copy-Item "$root\package.json" "$portableDir\" -Force
    Copy-Item "$root\jarvis.ico" "$portableDir\" -ErrorAction SilentlyContinue
    # Create data dir for portable mode
    New-Item -ItemType Directory -Force -Path "$portableDir\data\storage" | Out-Null
    New-Item -ItemType Directory -Force -Path "$portableDir\data\creations" | Out-Null
    @"
@echo off
set JARVIS_HOME=%~dp0data
echo Starting Jarvis in portable mode (JARVIS_HOME=%JARVIS_HOME%)
start "" "%~dp0jarvis-core\jarvis-core.exe"
timeout /t 2
npx electron . --portable
"@ | Out-File "$portableDir\Start-Portable.bat" -Encoding ascii
    # Zip portable
    $zip = "$root\dist\installer\Jarvis-Portable-$version.zip"
    if (Test-Path $zip) { Remove-Item $zip -Force }
    Compress-Archive -Path "$portableDir\*" -DestinationPath $zip -Force
    $phash = Get-FileHash $zip -Algorithm SHA256
    Write-Host "`nPortable: $zip" -ForegroundColor Green
    Write-Host "SHA-256: $($phash.Hash)"
    $phash.Hash | Out-File "$root\dist\installer\SHA256SUMS.txt" -Encoding ascii -Append
    # Sign if CSC_LINK is set
    if ($env:CSC_LINK -and (Test-Path $env:CSC_LINK)) {
        Step 'Signing portable binary (Authenticode)'
        $cert = $env:CSC_LINK
        $pwd = $env:CSC_KEY_PASSWORD
        try {
            & signtool sign /fd SHA256 /f $cert /p $pwd /tr http://timestamp.digicert.com /td SHA256 $zip
            Write-Host "Signed: $zip"
        } catch { Write-Host "Signtool not available, skipping" -ForegroundColor Yellow }
    }
}

if (-not $SkipInstaller) {
    Step 'HUD dependencies'
    if (Test-Path "$root\package-lock.json") { & npm ci } else { & npm install }
    if ($LASTEXITCODE -ne 0) { Fail 'npm install failed.' }

    Step 'Building the NSIS installer'
    & npx electron-builder --win nsis --publish never
    if ($LASTEXITCODE -ne 0) { Fail 'electron-builder failed.' }

    $installer = Get-ChildItem "$root\dist\installer" -Filter 'Jarvis-Setup-*.exe' |
        Sort-Object LastWriteTime -Descending | Select-Object -First 1
    if (-not $installer) { Fail 'No installer was produced in dist\installer.' }

    $hash = Get-FileHash $installer.FullName -Algorithm SHA256
    Write-Host "`nInstaller: $($installer.FullName)" -ForegroundColor Green
    Write-Host "Size:      $([math]::Round($installer.Length / 1MB, 1)) MB"
    Write-Host "SHA-256:   $($hash.Hash)"
    $hash.Hash | Out-File "$root\dist\installer\SHA256SUMS.txt" -Encoding ascii
    # Authenticode signing if CSC_LINK is set
    if ($env:CSC_LINK -and (Test-Path $env:CSC_LINK)) {
        Step 'Authenticode signing'
        $cert = $env:CSC_LINK
        $pwd = $env:CSC_KEY_PASSWORD
        try {
            & signtool sign /fd SHA256 /f $cert /p $pwd /tr http://timestamp.digicert.com /td SHA256 $installer.FullName
            Write-Host "Signed installer: $($installer.FullName)" -ForegroundColor Green
            # Re-hash after signing
            $hash2 = Get-FileHash $installer.FullName -Algorithm SHA256
            $hash2.Hash | Out-File "$root\dist\installer\SHA256SUMS.txt" -Encoding ascii
            Write-Host "New SHA-256 (signed): $($hash2.Hash)"
        } catch { Write-Host "Signtool not available" -ForegroundColor Yellow }
    }
    # In-app updater verification hash
    Write-Host "`nUpdater: verify SHA-256 in dist/installer/SHA256SUMS.txt before installing." -ForegroundColor Cyan
}

Step 'Done'
Write-Host 'Unsigned builds may trigger SmartScreen: sign with signtool or set CSC_LINK/CSC_KEY_PASSWORD for electron-builder.'
