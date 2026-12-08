$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"

$root = Split-Path -Parent $PSScriptRoot
$dest = Join-Path $root "strata"
$url = "https://github.com/qweaeqew/ai-video-translator/releases/latest/download/rustingstrata-windows-x86_64-v1.8.0.exe"
$exe = Join-Path $env:TEMP "rustingstrata-windows-x86_64-v1.8.0.exe"

Write-Host "Downloading RustingStrata (GigaChat-compatible inference engine)..."
Invoke-WebRequest -Uri $url -OutFile $exe
New-Item -ItemType Directory -Force -Path $dest | Out-Null
Copy-Item $exe (Join-Path $dest "rustingstrata.exe") -Force
Remove-Item $exe -Force -ErrorAction SilentlyContinue

$installed = Join-Path $dest "rustingstrata.exe"
if (-not (Test-Path $installed)) { throw "rustingstrata.exe was not installed" }
Write-Host "RustingStrata installed to $installed"
