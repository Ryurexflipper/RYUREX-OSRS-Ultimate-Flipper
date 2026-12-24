# Step 1 of building an edition: get Node.js 22 and build the website for use on one PC.
#   .\scripts\build-web.ps1 -NodeDir C:\build\node
# -NodeDir  new or empty folder for Node.js, or one that this script filled before. The download comes from nodejs.org and
#           is checked against the official checksum list. The editions ship node.exe and its LICENSE from this folder.
# The website is built in the web folder of this repository (web\node_modules and web\.next).
param([Parameter(Mandatory=$true)][string]$NodeDir)
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"
[Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
$web = Join-Path (Split-Path -Parent $PSScriptRoot) "web"
$NodeDir = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($NodeDir)

if (-not (Test-Path -LiteralPath (Join-Path $NodeDir "node.exe"))) {
  if ((Test-Path -LiteralPath $NodeDir) -and (Get-ChildItem -LiteralPath $NodeDir -Force | Select-Object -First 1)) {
    throw "$NodeDir is not empty and has no node.exe. Choose a new folder."
  }
  New-Item -ItemType Directory -Force $NodeDir | Out-Null
  $all = Invoke-RestMethod "https://nodejs.org/dist/index.json"   # PowerShell 5 returns the list as one object
  $version = ($all | Where-Object { $_.version -like "v22.*" } | Select-Object -First 1).version
  $name = "node-$version-win-x64"
  $zip = Join-Path $NodeDir "$name.zip"
  Write-Host "Downloading Node.js $version"
  Invoke-WebRequest "https://nodejs.org/dist/$version/$name.zip" -OutFile $zip -UseBasicParsing
  $sums = (Invoke-WebRequest "https://nodejs.org/dist/$version/SHASUMS256.txt" -UseBasicParsing).Content
  if ($sums -is [byte[]]) { $sums = [Text.Encoding]::UTF8.GetString($sums) }
  $want = (($sums -split "`n") | Where-Object { $_ -like "*  $name.zip*" }) -split "\s+" | Select-Object -First 1
  if (-not $want -or $want -ne (Get-FileHash -LiteralPath $zip -Algorithm SHA256).Hash) {
    Remove-Item -LiteralPath $zip
    throw "The Node.js download does not match its official checksum."
  }
  Expand-Archive -LiteralPath $zip -DestinationPath $NodeDir
  Get-ChildItem -LiteralPath (Join-Path $NodeDir $name) -Force | Move-Item -Destination $NodeDir
  Remove-Item -LiteralPath (Join-Path $NodeDir $name), $zip
}

# The addresses are fixed when the website is built. These are the ports both editions use.
$env:PATH = "$NodeDir;$env:PATH"
$env:NEXT_PUBLIC_API_BASE_URL = "http://127.0.0.1:3420"; $env:ENGINE_INTERNAL_URL = "http://127.0.0.1:3420"
$env:NEXT_PUBLIC_HEAD_AUTH_BASE_URL = "http://127.0.0.1:3069"; $env:HEAD_INTERNAL_URL = "http://127.0.0.1:3069"
$env:NEXT_PUBLIC_SITE_URL = "http://127.0.0.1:3670"; $env:NEXT_PUBLIC_BASE_PATH = ""
$env:NEXT_TELEMETRY_DISABLED = "1"
Remove-Item Env:ENGINE_INTERNAL_API_KEY -ErrorAction SilentlyContinue

$ErrorActionPreference = "Continue"   # npm writes warnings to stderr; exit codes are checked below
Push-Location $web
try {
  & (Join-Path $NodeDir "npm.cmd") ci --no-audit --no-fund
  if ($LASTEXITCODE -ne 0) { throw "npm ci failed" }
  & (Join-Path $NodeDir "npm.cmd") run build
  if ($LASTEXITCODE -ne 0) { throw "The website build failed" }
} finally { Pop-Location }
Write-Host "Website built in $web"
Write-Host "Next: scripts\build-allinone.ps1 or scripts\build-python-edition.ps1 with -WebBuild `"$web`" -NodeExe `"$(Join-Path $NodeDir 'node.exe')`""
