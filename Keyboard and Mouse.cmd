@echo off
setlocal
cd /d "%~dp0"
if "%~1"=="" (
    python -m tools.desk
) else (
    if not exist "%~f1\." (
        echo Drop a folder for Beacon, or the same folder as before when reconnecting.
        pause
        exit /b 1
    )
    python -m tools.desk --folder "%~f1"
)
if errorlevel 1 (
    pause
    exit /b 1
)
