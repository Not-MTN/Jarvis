param([ValidateSet('enable', 'disable')][string]$Mode = 'enable')
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$startup = [Environment]::GetFolderPath([Environment+SpecialFolder]::Startup)
if (-not $startup) { throw 'The current user Startup folder was not found.' }
$linkPath = Join-Path $startup 'J.A.R.V.I.S..lnk'
if ($Mode -eq 'disable') {
    if (Test-Path -LiteralPath $linkPath) { Remove-Item -LiteralPath $linkPath }
    Write-Output 'Jarvis launch at Windows sign-in is disabled.'
    exit 0
}
$launcher = Join-Path $root 'Launch_Jarvis.vbs'
if (-not (Test-Path -LiteralPath $launcher -PathType Leaf)) { throw 'Jarvis launcher was not found.' }
$shell = New-Object -ComObject WScript.Shell
$shortcut = $shell.CreateShortcut($linkPath)
$shortcut.TargetPath = Join-Path $env:SystemRoot 'System32\wscript.exe'
$shortcut.Arguments = '"' + $launcher + '"'
$shortcut.WorkingDirectory = $root
$shortcut.Description = 'Start Jarvis and its services when this user signs in'
$shortcut.Save()
Write-Output 'Jarvis will launch when you sign in to Windows.'
