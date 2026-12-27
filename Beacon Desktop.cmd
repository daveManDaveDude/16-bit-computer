@echo off
setlocal
cd /d "%~dp0"
echo Loading Beacon 2 into temporary SRAM. Flash remains unchanged.
echo This starts a new session. Use Keyboard and Mouse.cmd to resume.
if "%~1"=="" (
    python -m tools.beacon --load
) else (
    if not exist "%~f1\." (
        echo Drop a folder of .gl and .txt documents onto this launcher.
        pause
        exit /b 1
    )
    python -m tools.beacon --load --folder "%~f1"
)
if errorlevel 1 (
    echo Close other Tang control windows before starting Beacon.
    pause
    exit /b 1
)
