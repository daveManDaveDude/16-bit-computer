@echo off
setlocal
cd /d "%~dp0"
python -m tools.board --load-audio
if errorlevel 1 (
    echo Close FPGA Controller before loading. For video only, run Load FPGA.cmd.
    pause
    exit /b 1
)
