@echo off
setlocal
cd /d "%~dp0"
python -m tools.flash --install tv
if errorlevel 1 (
    pause
    exit /b 1
)
pause
