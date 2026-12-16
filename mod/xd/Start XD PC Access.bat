@echo off
rem Starts the mod for Pokemon XD: Gale of Darkness (PC port) by hand. Leave this window open while you play.
rem (You only need this if the mod does not start by itself with the game.)
rem It runs the mod in the folder above this one, set up for XD, with XD's settings, log and data in this folder.
title XD PC Access
cd /d "%~dp0"
set "COLOACCESS_GAME=xd"
set "COLOACCESS_ROOT=%~dp0."
set "COLOACCESS_DATA=%~dp0xddata"
set "PYTHONPATH=%~dp0.."
set PY=
where py >nul 2>nul && set PY=py -3
if not defined PY where python >nul 2>nul && set PY=python
if not defined PY (
  echo Python was not found. Please install Python 3 from python.org, then run this again.
  pause
  exit /b 1
)
%PY% -c "import win32com.client" >nul 2>nul || %PY% -m pip install pywin32
rem Look for an update on GitHub first.
%PY% -m coloaccess.updater
%PY% -m coloaccess
if errorlevel 1 pause
