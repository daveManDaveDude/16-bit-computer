@echo off
setlocal
cd /d "%~dp0"
if "%~1"=="" (
    python -m d16.web
) else (
    python -m d16.web "%~f1"
)
if errorlevel 1 (
    pause
    exit /b 1
)
start "" "build\d16\D16.html"
