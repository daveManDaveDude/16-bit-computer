@echo off
setlocal
cd /d "%~dp0"
title D16 - Tang Nano 20K
echo Close other Tang control windows first. No flash writes.
if "%~1"=="" (
    python -m d16.play
) else (
    python -m d16.play "%~f1"
)
if errorlevel 1 (
    pause
    exit /b 1
)
