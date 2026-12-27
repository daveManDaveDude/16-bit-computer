@echo off
setlocal
cd /d "%~dp0"
if "%~1"=="" (
    python -m tools.desk
) else (
    if not exist "%~f1\." (
        echo Drop the same folder you used to start Beacon Desktop.
        pause
        exit /b 1
    )
    python -m tools.desk --folder "%~f1"
)
if errorlevel 1 (
    pause
    exit /b 1
)
