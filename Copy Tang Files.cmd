@echo off
setlocal
cd /d "%~dp0"
echo Copying saved documents from the Tang to a new folder in Recovered Files.
python -m tools.station --copy
if errorlevel 1 (
    pause
    exit /b 1
)
pause
