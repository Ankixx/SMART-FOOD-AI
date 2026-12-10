@echo off
setlocal
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\stop_smartfood.ps1" %*
exit /b %ERRORLEVEL%
