@echo off
setlocal
cd /d "%~dp0"
python -m tools.desk
if errorlevel 1 (
    pause
    exit /b 1
)
