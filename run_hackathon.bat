@echo off
REM SuryaSetu hackathon real-proof demo: http://127.0.0.1:8097/#biz/billcheck
REM Starts the Modbus TCP and OCPP 1.6J simulators and the server on this computer only (127.0.0.1).
REM Synthetic mall, real tariff order, simulated execution. Nothing is pushed, deployed or connected to real equipment.
setlocal EnableDelayedExpansion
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
  echo   3. Close this window and double-click run_hackathon.bat again.
  echo.
  pause
  exit /b 1
)

REM ---- the Surya300 package (read-only); run_surya300.bat explains how to point to it ----
if not defined SURYASETU_DATA_ROOT if exist surya300_path.txt set /p SURYASETU_DATA_ROOT=<surya300_path.txt
if not defined SURYASETU_DATA_ROOT (
  echo.
  echo Where is the Surya300 folder? It contains manifest.json and S300-28-balanced.
  set /p SURYASETU_DATA_ROOT=Paste the folder path and press Enter: 
)
set "SURYASETU_DATA_ROOT=%SURYASETU_DATA_ROOT:"=%"
if not exist "%SURYASETU_DATA_ROOT%\manifest.json" (
  echo manifest.json was not found in "%SURYASETU_DATA_ROOT%". Point to the Surya300 folder itself and run this file again.
  pause
  exit /b 1
)
> surya300_path.txt echo %SURYASETU_DATA_ROOT%

echo Installing the required packages (first run takes a few minutes)...
%PY% -m pip install -q --timeout 120 --retries 10 -r requirements.txt
if errorlevel 1 (
  echo Package installation failed. Check your internet connection and run this file again.
  pause
  exit /b 1
)
REM Fetches NASA POWER weather if missing, runs the 12-month backtest once if missing (about 10 minutes),
REM starts both simulators and the server, and opens the browser. Close this window or press Ctrl+C to stop.
%PY% tools\hackathon_demo.py %*
pause
