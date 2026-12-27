@echo off
setlocal
cd /d "%~dp0"
if not exist "build\Genesis.html" python -m tools.web
if errorlevel 1 (
    pause
    exit /b 1
)
start "" "build\Genesis.html"
