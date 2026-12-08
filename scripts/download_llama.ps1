param(
    [string]$Repo = "qweaeqew/ai-video-translator"
)

$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"

$root = Split-Path -Parent $PSScriptRoot
$dest = Join-Path $root "llama"
$asset = "llama-gigachat-cuda13-win64.zip"
$url = "https://github.com/$Repo/releases/latest/download/$asset"
$zip = Join-Path $env:TEMP $asset
$extract = Join-Path $env:TEMP "vt_llama_gigachat"

Write-Host "Downloading GigaChat-compatible llama.cpp from $url ..."
Invoke-WebRequest -Uri $url -OutFile $zip
if (Test-Path $extract) { Remove-Item $extract -Recurse -Force }
Expand-Archive -Path $zip -DestinationPath $extract -Force

$server = Get-ChildItem $extract -Recurse -Filter llama-server.exe | Select-Object -First 1
if (-not $server) { throw "llama-server.exe was not found in the release asset" }
New-Item -ItemType Directory -Force -Path $dest | Out-Null
Copy-Item (Join-Path (Split-Path -Parent $server.FullName) "*") $dest -Force -Recurse
Remove-Item $zip -Force -ErrorAction SilentlyContinue
Remove-Item $extract -Recurse -Force -ErrorAction SilentlyContinue
Write-Host "llama.cpp with GigaChat 4 support installed to $dest"
