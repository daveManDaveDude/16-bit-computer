@echo off
setlocal
cd /d "%~dp0"
python -m tools.board --load-audio
if errorlevel 1 pause
