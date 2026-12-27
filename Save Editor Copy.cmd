@echo off
setlocal
cd /d "%~dp0"
echo Copying the live Beacon 2 editor. Keep the Tang powered.
python -m tools.beacon --recover
if errorlevel 1 (
    echo Close Keyboard and Mouse.cmd and try again with the matching desktop release.
    pause
    exit /b 1
)
pause
