#Requires -Version 5.1
<#
  One-click Windows EXE builder.

  Reads build.config.json and image_tools.__version__, installs dependencies
  into the project's virtual environment,
  builds with PyInstaller and copies the resulting EXE to:
      release\<name>-<version>-windows.exe

  Run it by double-clicking build_exe.bat.
#>
param()

$ErrorActionPreference = 'Stop'
$Root = $PSScriptRoot
Set-Location $Root

$configPath = Join-Path $Root 'build.config.json'
if (-not (Test-Path -LiteralPath $configPath)) {
    throw 'build.config.json is missing next to build_exe.ps1.'
}
$config = Get-Content -LiteralPath $configPath -Raw | ConvertFrom-Json

$name = [string]$config.name
$entry = [string]$config.entry
if (-not $name -or -not $entry) { throw 'build.config.json must define name and entry.' }

$bootstrap = if (Get-Command py -ErrorAction SilentlyContinue) { 'py' } elseif (Get-Command python -ErrorAction SilentlyContinue) { 'python' } else {
    throw 'Python was not found. Install Python 3.11+ and enable "Add Python to PATH".'
}
$python = Join-Path $Root '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $python)) {
    & $bootstrap -m venv (Join-Path $Root '.venv')
    if ($LASTEXITCODE -ne 0) { throw 'Could not create the virtual environment.' }
}
& $python -c "import sys; assert sys.version_info >= (3, 11), 'Python 3.11+ required'"
if ($LASTEXITCODE -ne 0) { throw 'Use Python 3.11 or newer.' }
$version = [string](& $python -c 'from image_tools import __version__; print(__version__)')
if ($LASTEXITCODE -ne 0) { throw 'Could not read the application version.' }

function Run-Python {
    param([string[]]$Arguments)
    & $python @Arguments
    if ($LASTEXITCODE -ne 0) { throw "Command failed: $python $($Arguments -join ' ')" }
}

Write-Host ""
Write-Host "=============================================" -ForegroundColor White
Write-Host "  Building $name $version" -ForegroundColor White
Write-Host "=============================================" -ForegroundColor White

Write-Host "==> Installing build dependencies" -ForegroundColor Cyan
Run-Python -Arguments @('-m', 'pip', 'install', '-r', 'requirements-build.txt')

$spec = [string]$config.spec
if ($spec -and (Test-Path -LiteralPath (Join-Path $Root $spec))) {
    Write-Host "==> Building from $spec" -ForegroundColor Cyan
    Run-Python -Arguments @('-m', 'PyInstaller', '--noconfirm', '--clean', $spec)
} else {
    Write-Host "==> Building from $entry" -ForegroundColor Cyan
    $pyArgs = @('-m', 'PyInstaller', '--noconfirm', '--clean', '--onefile', '--windowed', '--name', $name)
    if ($config.icon) { $pyArgs += @('--icon', [string]$config.icon) }
    if ($config.extraArgs) { $pyArgs += @($config.extraArgs | ForEach-Object { [string]$_ }) }
    $pyArgs += $entry
    Run-Python -Arguments $pyArgs
}

$exePath = Join-Path $Root "dist\$name.exe"
if (-not (Test-Path -LiteralPath $exePath)) {
    throw "The build finished but dist\$name.exe was not found."
}

$releaseDir = Join-Path $Root 'release'
New-Item -ItemType Directory -Force -Path $releaseDir | Out-Null
$outPath = Join-Path $releaseDir "$name-$version-windows.exe"
Copy-Item -LiteralPath $exePath -Destination $outPath -Force
$sizeMb = [math]::Round((Get-Item -LiteralPath $outPath).Length / 1MB, 2)

Write-Host ""
Write-Host "Done: $outPath ($sizeMb MB)" -ForegroundColor Green
Write-Host "Upload this file to the GitHub Release." -ForegroundColor Yellow
