@echo off
rem XBPM: instalator dla Windows (dwuklik albo: install.cmd --help)
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0installer\bootstrap.ps1" %*
if errorlevel 1 pause
