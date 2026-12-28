@echo off
setlocal
title Fisch Macro
cd /d "%~dp0"
if exist ".venv\ready" goto run

set "PY="
py -3 --version >nul 2>&1 && set "PY=py -3"
if not defined PY python --version >nul 2>&1 && set "PY=python"
if not defined PY goto nopython

echo Setting up Fisch Macro. This happens once and needs internet.
%PY% -c "import sys; sys.exit(sys.version_info < (3, 10))" || goto oldpython
%PY% -m venv .venv || goto failed
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -r requirements.txt || goto failed
echo ok> ".venv\ready"

:run
start "" ".venv\Scripts\pythonw.exe" main.py
exit /b

:nopython
echo Python is not installed. Get it from https://www.python.org/downloads/
echo Tick "Add python.exe to PATH" in the installer, then open this file again.
pause
exit /b 1

:oldpython
echo Your Python is too old. Install version 3.10 or newer from https://www.python.org/downloads/
pause
exit /b 1

:failed
echo Setup did not finish. Check your internet connection and the message above, then try again.
pause
exit /b 1
