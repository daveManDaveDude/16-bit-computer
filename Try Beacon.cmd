@echo off
setlocal
cd /d "%~dp0"
if not exist "build\Beacon.html" python -m tools.desktop
if errorlevel 1 (
    pause
    exit /b 1
)
start "" "build\Beacon.html"
