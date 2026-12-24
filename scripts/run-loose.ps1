# Run the stack without Docker (Windows). Needs Python 3.12 and Node 22.
#   .\scripts\run-loose.ps1 setup    # once: venv, Python packages, npm ci, website build
#   .\scripts\run-loose.ps1 all      # engine :3420, head :3069, web :3670, collector, stat-cache (one window each)
#   .\scripts\run-loose.ps1 engine | head | web | collector | stat-cache | paper | gui
param([Parameter(Position=0)][string]$What = "all")
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
if (Test-Path .env) { Get-Content .env | Where-Object { $_ -match '^[A-Za-z_][A-Za-z0-9_]*=' } | ForEach-Object { $k,$v = $_ -split '=',2; Set-Item "env:$k" $v } }
$py = if (Test-Path "$root\.venv\Scripts\python.exe") { "$root\.venv\Scripts\python.exe" } else { "python" }
$env:NEXT_PUBLIC_API_BASE_URL = "http://127.0.0.1:3420"
$env:NEXT_PUBLIC_HEAD_AUTH_BASE_URL = "http://127.0.0.1:3069"
if (-not $env:NEXT_PUBLIC_SITE_URL) { $env:NEXT_PUBLIC_SITE_URL = "http://127.0.0.1:3670" }
$env:ENGINE_INTERNAL_URL = "http://127.0.0.1:3420"
if (-not $env:RYUREX_FLEET_DB) { $env:RYUREX_FLEET_DB = "$root\gui\data\local_paper_fleet.db" }  # engine and paper trader
switch ($What) {
  "setup"      { python -m venv .venv; & "$root\.venv\Scripts\pip.exe" install -r gui\requirements.txt -r head\requirements.txt; Push-Location web; npm ci; npm run build; Pop-Location }
  "engine"     { Set-Location gui; & $py -m uvicorn app.backend.srv.headless_api_backend:app --host 127.0.0.1 --port 3420 }
  "head"       { $env:PYTHONPATH = $root; & $py -m uvicorn head.api.app:app --host 127.0.0.1 --port 3069 }
  "web"        { Set-Location web; npx next start -p 3670 -H 127.0.0.1 }
  "collector"  { Set-Location gui; & $py app\tools\backend\srv\timeseries_1m_collector.py }
  "stat-cache" { Set-Location gui; & $py tools\stat_engine_cache_warmer.py --loop }
  "paper"      { if (-not $env:RYUREX_FLEET_SERVER) { $env:RYUREX_FLEET_SERVER = "1" }; New-Item -ItemType Directory -Force "$root\gui\data" | Out-Null; Set-Location gui; & $py app\backend\local_paper_fleet.py }
  "gui"        { Set-Location gui; & $py app\frontend\flipper.py }
  "all"        { foreach ($s in "engine","head","collector","stat-cache","web") { Start-Process powershell -ArgumentList "-NoExit","-File","$PSCommandPath",$s } }
  default      { "usage: run-loose.ps1 setup|all|engine|head|web|collector|stat-cache|paper|gui" }
}
