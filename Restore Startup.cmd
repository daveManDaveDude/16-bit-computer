@echo off
setlocal
cd /d "%~dp0"
python -m tools.flash --restore
if errorlevel 1 (
    pause
    exit /b 1
)
pause
