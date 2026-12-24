# Build the all-in-one Windows version: desktop app + engine + head + website in one folder (no Docker, Python or Node
# needed on the user's PC).
#   .\scripts\build-allinone.ps1 -WebBuild C:\build\web -NodeExe C:\build\node\node.exe -OutDir C:\build\out -VenvDir C:\build\venv
#   .\scripts\build-allinone.ps1 -NoWebsite -OutDir C:\build\out -VenvDir C:\build\venv
# -NoWebsite no website build and no Node.js needed. The app then opens the website only through Docker, which builds it.
# -WebBuild  folder with .next\standalone, .next\static and public, built for http://127.0.0.1:3420 and :3069
# -NodeExe   node.exe from the official Node.js zip, with its LICENSE file next to it
# -OutDir    result: <OutDir>\Ryurexflipper. Must be empty; -Force replaces an earlier <OutDir>\Ryurexflipper,
#            including anything a test run saved in it. Other files in OutDir are left alone.
# -VenvDir   build tools, packages and temporary files
# Nothing is written outside OutDir and VenvDir.
param(
  [string]$WebBuild,
  [string]$NodeExe,
  [Parameter(Mandatory=$true)][string]$OutDir,
  [Parameter(Mandatory=$true)][string]$VenvDir,
  [string]$Python = "python",
  [switch]$NoWebsite,
  [switch]$Force
)
$ErrorActionPreference = "Continue"   # native tools write warnings to stderr; exit codes are checked below
$root = Split-Path -Parent $PSScriptRoot
function Full([string]$p) { $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($p) }
$OutDir = Full $OutDir; $VenvDir = Full $VenvDir

if ($NoWebsite) {
  $website = @("--no-website")
} else {
  if (-not $WebBuild -or -not $NodeExe) { throw "Give -WebBuild and -NodeExe (see scripts\build-web.ps1), or use -NoWebsite" }
  $WebBuild = Full $WebBuild; $NodeExe = Full $NodeExe
  if (-not (Test-Path -LiteralPath (Join-Path $WebBuild ".next\standalone\server.js"))) { throw "No website build in $WebBuild" }
  if (-not (Test-Path -LiteralPath $NodeExe -PathType Leaf)) { throw "node.exe not found: $NodeExe" }
  $website = @("--web-build", $WebBuild, "--node-exe", $NodeExe)
}
if ((Test-Path -LiteralPath $OutDir) -and (Get-ChildItem -LiteralPath $OutDir -Force | Select-Object -First 1) -and -not $Force) {
  throw "$OutDir is not empty. Choose another folder, or use -Force to replace the build in it."
}

# Keep caches of the build tools inside VenvDir, and bytecode out of the source folders.
$env:PYTHONDONTWRITEBYTECODE = "1"
$env:PIP_CACHE_DIR = Join-Path $VenvDir "pip-cache"
$env:PYINSTALLER_CONFIG_DIR = Join-Path $VenvDir "pyi-config"

$py = Join-Path $VenvDir "Scripts\python.exe"
if (-not (Test-Path -LiteralPath $py)) {
  Write-Host "Creating build venv in $VenvDir"
  & $Python -m venv $VenvDir
  if ($LASTEXITCODE -ne 0) { throw "python -m venv failed (is Python 3.12 installed and on PATH?)" }
}
& $py -c "import sys; sys.exit(sys.version_info[:2] != (3, 12))"
if ($LASTEXITCODE -ne 0) { throw "The build venv must use Python 3.12" }
& $py -m pip install --disable-pip-version-check -r (Join-Path $root "gui\requirements-allinone.txt")
if ($LASTEXITCODE -ne 0) { throw "pip install failed" }

Push-Location (Join-Path $root "gui")
try {
  & $py -m PyInstaller --noconfirm --clean --distpath $OutDir --workpath (Join-Path $VenvDir "pyi-work") RyurexFlipperAllInOne.spec
  if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed" }
} finally { Pop-Location }

$app = Join-Path $OutDir "Ryurexflipper"
& $py (Join-Path $root "release\assemble_allinone.py") --app $app @website
if ($LASTEXITCODE -ne 0) { throw "The checks failed. Do not share $app" }

$exe = Join-Path $app "RyurexFlipperUltimateGUI.exe"
$size = (Get-ChildItem -LiteralPath $app -Recurse -File -Force | Measure-Object Length -Sum).Sum
Write-Host ("Built {0} ({1:N1} MB)" -f $app, ($size / 1MB))
Write-Host ("SHA-256 of RyurexFlipperUltimateGUI.exe: {0}" -f (Get-FileHash -LiteralPath $exe -Algorithm SHA256).Hash)
