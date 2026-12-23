@echo off
REM SuryaSetu V2 platform demonstrator: http://127.0.0.1:8096 (demonstration environment, simulated control)
REM Demo Studio: http://127.0.0.1:8096/demo-studio
cd /d "%~dp0"
set PYTHONUTF8=1
set PY=
where py >nul 2>nul && set PY=py -3
if not defined PY (
  python -c "import sys" >nul 2>nul && set PY=python
)
if not defined PY (
  echo.
  echo Python 3.11 or 3.12 is not installed on this computer.
  echo   1. Download it from https://www.python.org/downloads/windows/
  echo   2. In the installer tick "Add python.exe to PATH", then Install.
  echo   3. Close this window and double-click run_platform.bat again.
  echo If Windows opens the Microsoft Store instead, turn off the python.exe and python3.exe
  echo aliases in Settings ^> Apps ^> Advanced app settings ^> App execution aliases.
  echo.
  pause
  exit /b 1
)
echo Installing the required packages (first run takes a few minutes)...
%PY% -m pip install -q --timeout 120 --retries 10 -r requirements.txt
if errorlevel 1 (
  echo Package installation failed. Check your internet connection and run this file again.
  pause
  exit /b 1
)
if not exist data\external\MYTH-09_IEMS_CC\data\processed\meters_15min.parquet (
  echo Downloading the public data (about 300-400 MB, first run only)...
  powershell -NoProfile -ExecutionPolicy Bypass -File data\fetch_data.ps1
  if errorlevel 1 (
    echo Data download failed. Check your internet connection and run this file again.
    pause
    exit /b 1
  )
)
if exist data\external if not exist results\platform\demo_summary.json %PY% -m suryasetu.platform.demo
start "" http://127.0.0.1:8096
%PY% -m suryasetu.platform.app
pause
