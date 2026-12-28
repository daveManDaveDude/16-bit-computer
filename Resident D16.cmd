@echo off
setlocal
cd /d "%~dp0"
title Beacon + D16 - Tang Nano 20K
echo.
echo  Beacon + D16    /    One-time setup from standalone Beacon 55D9
echo.
echo  If your desktop already has D16, open Keyboard and Mouse.cmd to play.
echo  Keep USB power connected through all preparation and installation.
echo.
echo  1   Preview locally without using the Tang
echo  2   Back up, prepare blank pages and test in temporary SRAM
echo  3   Retry temporary SRAM with the data already on the Tang
echo  4   Install the tested build for power-up
echo  5   Open a private browser simulation without using the Tang
echo  Q   Close
echo.
choice /c 12345Q /n /m "Choose 1, 2, 3, 4, 5 or Q > "
set "pick=%errorlevel%"
if "%pick%"=="6" exit /b 0
if "%pick%"=="5" goto simulator
set "action="
if "%pick%"=="2" set "action=--stage"
if "%pick%"=="3" set "action=--sram"
if "%pick%"=="4" set "action=--install"
if "%~1"=="" (
    python -u -m dock.install %action%
) else (
    python -u -m dock.install %action% --wad "%~f1"
)
if errorlevel 1 (
    pause
    exit /b 1
)
pause
exit /b 0

:simulator
if "%~1"=="" (
    python -u -m dock.web
) else (
    python -u -m dock.web --wad "%~f1"
)
if errorlevel 1 (
    pause
    exit /b 1
)
start "" "build\dock\Beacon-D16.html"
