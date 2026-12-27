@echo off
setlocal
cd /d "%~dp0"
if "%~1"=="" (
    python -m tools.workshop --choose
) else (
    python -m tools.workshop "%~f1"
)
if errorlevel 1 pause
