@echo off
setlocal DisableDelayedExpansion
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -STA -ExecutionPolicy Bypass -File "%~dp0tools\dev_proxy_sync\proxy_menu_v1.ps1" %1
exit /b %errorlevel%
