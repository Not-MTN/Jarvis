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
    [switch]$SkipInstaller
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
}

Step 'Done'
Write-Host 'Unsigned builds may trigger SmartScreen: sign with signtool or set CSC_LINK/CSC_KEY_PASSWORD for electron-builder.'
