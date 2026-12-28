@echo off
setlocal
cd /d "%~dp0"
echo Checking both USB channels before starting Beacon 2 in temporary SRAM.
echo This starts a new session. Use Keyboard and Mouse.cmd to resume. Flash stays unchanged.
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
    pause
    exit /b 1
)
