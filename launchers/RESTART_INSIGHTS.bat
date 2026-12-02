@echo off
REM Restart the always-on Financial Insight server (stops it if running, then starts it hidden).
REM Same as the "Financial Insight - Restart Server" desktop shortcut. Run this at the PC.
cd /d "%~dp0.."
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0start_trends_server.ps1" -Restart
echo.
echo Press any key to close.
pause >nul
