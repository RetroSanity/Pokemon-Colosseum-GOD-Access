@echo off
rem Pokemon Colosseum GOD Access: installs the screen reader mod (Colosseum PC Access)
rem for the PC port of Pokemon Colosseum. Double-click this. It can be run again at any time.
setlocal
cd /d "%~dp0"
title Pokemon Colosseum GOD Access - install
set "PS1=%~dp0mod\installer\install.ps1"
if not exist "%PS1%" set "PS1=%~dp0installer\install.ps1"
powershell -NoProfile -ExecutionPolicy Bypass -File "%PS1%"
echo.
pause
