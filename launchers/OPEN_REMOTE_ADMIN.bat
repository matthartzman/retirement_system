@echo off
REM Open the remote server's Admin console (/gateway/admin; sign in as an admin). See open_remote.ps1 for how the address is found.
cd /d "%~dp0.."
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0open_remote.ps1" -Role admin
if errorlevel 1 pause
