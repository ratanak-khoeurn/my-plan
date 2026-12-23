@echo off
setlocal
cd /d "%~dp0"

echo Starting My-plan...
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0start.ps1" -OpenBrowser %*
if errorlevel 1 (
    echo.
    echo My-plan failed to start. See the error above.
    pause
)
