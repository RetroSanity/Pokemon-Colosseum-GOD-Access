@echo off
rem Starts the Pokemon Colosseum (PC port) screen reader companion. Leave this window open while you play.
title Colosseum PC Access
cd /d "%~dp0"
set PY=
where py >nul 2>nul && set PY=py -3
if not defined PY where python >nul 2>nul && set PY=python
if not defined PY (
  echo Python was not found. Please install Python 3 from python.org, then run this again.
  pause
  exit /b 1
)
%PY% -c "import win32com.client" >nul 2>nul || %PY% -m pip install pywin32
rem Look for an update on GitHub first (skipped in a development copy).
%PY% -m coloaccess.updater
%PY% -m coloaccess
rem Only wait for a key if something went wrong, so a closed copy leaves no window behind.
if errorlevel 1 pause
