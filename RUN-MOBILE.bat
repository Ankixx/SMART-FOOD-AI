@echo off
setlocal
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\run_mobile.ps1" %*
exit /b %ERRORLEVEL%
