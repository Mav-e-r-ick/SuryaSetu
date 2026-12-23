@echo off
REM SuryaSetu with the Surya Nagar 300 data foundation: http://127.0.0.1:8097
REM (hypothetical network, simulated execution; nothing is pushed, deployed or connected)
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
  echo   3. Close this window and double-click run_surya300.bat again.
  echo.
  pause
  exit /b 1
)

REM ---- locate the Surya300 package (folder with manifest.json and S300-28-balanced) ----
if not defined SURYASETU_DATA_ROOT if exist surya300_path.txt set /p SURYASETU_DATA_ROOT=<surya300_path.txt
if not defined SURYASETU_DATA_ROOT for %%D in ("data\surya300" "..\Surya300" "..\02_DATA_FOUNDATION\Surya300" "..\..\02_DATA_FOUNDATION\Surya300" "%USERPROFILE%\Downloads\Energy Dataset\Suryasetu Master\02_DATA_FOUNDATION\Surya300") do (
  if not defined SURYASETU_DATA_ROOT if exist "%%~D\manifest.json" set "SURYASETU_DATA_ROOT=%%~fD"
)
if not defined SURYASETU_DATA_ROOT (
  echo.
  echo Where is the Surya300 folder? It contains manifest.json and S300-28-balanced.
  echo Example: C:\Users\you\Downloads\Energy Dataset\Suryasetu Master\02_DATA_FOUNDATION\Surya300
  set /p SURYASETU_DATA_ROOT=Paste the folder path and press Enter: 
)
set "SURYASETU_DATA_ROOT=%SURYASETU_DATA_ROOT:"=%"
if not exist "%SURYASETU_DATA_ROOT%\manifest.json" (
  echo.
  echo manifest.json was not found in "%SURYASETU_DATA_ROOT%".
  echo Point to the Surya300 folder itself and run this file again.
  pause
  exit /b 1
)
if not exist "%SURYASETU_DATA_ROOT%\S300-28-balanced\suryasetu.duckdb" (
  echo S300-28-balanced\suryasetu.duckdb is missing in the Surya300 folder.
  echo If only database_parts is present, reassemble it as described in database_parts\REASSEMBLE.md.
  echo ^(This launcher never writes into the Surya300 package.^)
  pause
  exit /b 1
)
> surya300_path.txt echo %SURYASETU_DATA_ROOT%
echo Surya300 data: %SURYASETU_DATA_ROOT%

echo Installing the required packages (first run takes a few minutes)...
%PY% -m pip install -q --timeout 120 --retries 10 -r requirements.txt
if errorlevel 1 (
  echo Package installation failed. Check your internet connection and run this file again.
  pause
  exit /b 1
)
if not exist data\external\MYTH-09_IEMS_CC\data\processed\meters_15min.parquet (
  echo.
  echo NOTE: the earlier demonstration networks ^(Final city, V3.2^) need public data that is not downloaded.
  echo Surya Nagar 300 works without it. To add it later run: powershell -ExecutionPolicy Bypass -File data\fetch_data.ps1
  echo.
)
start "" http://127.0.0.1:8097
%PY% -m suryasetu.v3
pause
