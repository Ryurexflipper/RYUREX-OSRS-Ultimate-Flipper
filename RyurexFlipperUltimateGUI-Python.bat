@echo off
rem Starts the Ryurexflipper desktop app from the source code on Windows. Double-click it. Needs Python 3.12 (python.org, "Add to PATH").
rem The engine must be running first: docker compose up -d   (or scripts\run-loose.ps1 all).
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo First start: creating .venv and installing the desktop app packages. This takes a few minutes.
  python -m venv .venv || goto :nopython
  ".venv\Scripts\python.exe" -m pip install -r gui\requirements-desktop.txt || goto :fail
)
cd gui
"..\.venv\Scripts\python.exe" app\frontend\flipper.py
if errorlevel 1 goto :fail
exit /b 0
:nopython
echo Python was not found. Install Python 3.12 from python.org and tick "Add python.exe to PATH".
:fail
pause
