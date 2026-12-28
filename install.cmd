@echo off
rem XBPM: instalator dla Windows (dwuklik albo: install.cmd --help)
rem Z terminala PowerShell 7 Windows PowerShell dziedziczy jego PSModulePath i nie widzi m.in. Get-FileHash
setlocal
set "PSModulePath="
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0installer\bootstrap.ps1" %*
if errorlevel 1 pause
