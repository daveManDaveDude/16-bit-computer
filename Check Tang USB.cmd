@echo off
setlocal
cd /d "%~dp0"
echo Checking the Tang USB connection without resetting the board.
python -m tools.tang --usb
set "result=%errorlevel%"
pause
exit /b %result%
