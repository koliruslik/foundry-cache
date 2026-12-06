@echo off
setlocal
if not exist "%~dp0foundry-cache.exe" (
    echo Place this launcher next to foundry-cache.exe and try again.
    pause
    exit /b 1
)
"%~dp0foundry-cache.exe" quickstart
if errorlevel 1 pause
