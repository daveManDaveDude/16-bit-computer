@echo off
setlocal
cd /d "%~dp0"
python -m tools.pad
if errorlevel 1 pause
