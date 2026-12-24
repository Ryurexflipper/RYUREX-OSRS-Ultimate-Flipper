@echo off
rem Ryurexflipper, Python edition. Starts the app. The first start makes the .venv folder and installs the
rem packages there; a setup that failed, was interrupted or belongs to another folder is made again.
setlocal DisableDelayedExpansion
set "ROOT=%~dp0"
cd /d "%ROOT%" || goto no_folder
set "RYUREX_EDITION_ROOT=%ROOT%."
set "PYTHONPATH="
set "PYTHONHOME="
set "VPY=%ROOT%.venv\Scripts\python.exe"

set "STATE=import os,sys; r=os.path.normcase(os.path.abspath(os.environ['RYUREX_EDITION_ROOT'])); w=r+'\n'+open('requirements.txt',encoding='utf-8').read()"
set "PACKAGES=tkinter aiohttp numpy pandas PIL plotly pyarrow dotenv requests requests_cache statsmodels fastapi pydantic uvicorn websockets"
if not exist "%VPY%" goto setup
"%VPY%" -I -c "%STATE%; import importlib.util as u; sys.exit(open('.venv/installed.txt',encoding='utf-8').read()!=w or not all(map(u.find_spec,'%PACKAGES%'.split())))" >nul 2>&1
if errorlevel 1 goto setup
goto run

:setup
set "PYOK=import sys,tkinter,venv; sys.exit(sys.version_info[:2]!=(3,12) or 2**32>sys.maxsize)"
set "PY=py -3.12"
call %PY% -c "%PYOK%" >nul 2>&1
if not errorlevel 1 goto install
set "PY=python"
call %PY% -c "%PYOK%" >nul 2>&1
if errorlevel 1 goto no_python
:install
echo Setting up Ryurexflipper in this folder. This happens at the first start and after an update or a move.
echo It needs the internet and can take a few minutes. Please keep this window open.
echo.
call %PY% -m venv --clear .venv
if errorlevel 1 goto failed
"%VPY%" -m pip install --disable-pip-version-check -r requirements.txt
if errorlevel 1 goto failed
"%VPY%" -I -c "%STATE%; open('.venv/installed.txt','w',encoding='utf-8').write(w)"
if errorlevel 1 goto failed

:run
start "" "%ROOT%.venv\Scripts\pythonw.exe" "%ROOT%services\gui\desktop_entry.py"
exit /b 0

:no_folder
echo Ryurexflipper cannot start from a network path. Copy the folder to this PC first.
goto stop
:no_python
echo Python 3.12 (64-bit) was not found.
echo Install it from https://www.python.org/downloads/ and start Ryurexflipper.bat again.
goto stop
:failed
echo.
echo The setup did not finish. Check the internet connection, close Ryurexflipper if it is open,
echo and start Ryurexflipper.bat again.
:stop
echo.
pause
exit /b 1
