@echo off
REM Open the remote server's sign-in page (the page every person uses). See open_remote.ps1 for how the address is found.
cd /d "%~dp0.."
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0open_remote.ps1" -Role user
if errorlevel 1 pause
