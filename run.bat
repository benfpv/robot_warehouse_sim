@echo off
rem Does what "python main.py" does, with the same options, and with a double click too.
rem If no Python here has the packages it needs, it offers to install them in .venv, beside it.
setlocal EnableExtensions DisableDelayedExpansion
set "CODE=1"
set "OWN=%~dp0.venv\Scripts\python.exe"
set "RECENT=import sys; sys.exit(sys.version_info < (3, 11))"
set "READY=import cv2, numpy, sys; sys.exit(sys.version_info < (3, 11))"

"%OWN%" -c "%READY%" >nul 2>nul && goto :own
for %%P in (python "py -3") do %%~P -c "%READY%" >nul 2>nul && set "PYTHON=%%~P" && goto :start
for %%P in (python "py -3") do %%~P -c "%RECENT%" >nul 2>nul && set "PYTHON=%%~P" && goto :install
echo Robot Warehouse Sim needs Python 3.11 or newer, and none was found.
echo Install it from https://www.python.org/downloads/ and start this again.
goto :end

:install
echo Robot Warehouse Sim needs two packages that are not installed yet: numpy and opencv-python.
echo Press Enter to download them (about 50 MB) into the folder .venv, beside this file.
echo To leave everything as it is, close this window.
rem Without anyone there to press it, this fails, and nothing is downloaded
%PYTHON% -c "input()" 2>nul || goto :end
%PYTHON% -m venv "%~dp0.venv" || goto :not_installed
"%OWN%" -m pip install --disable-pip-version-check --no-cache-dir --only-binary=:all: -r "%~dp0requirements.txt" || goto :not_installed
"%OWN%" -c "%READY%" && goto :own
:not_installed
echo.
echo The packages could not be installed; the lines above say why. Start this again to try again.
echo If that does not help, remove the folder .venv first.
goto :end

:own
set PYTHON="%OWN%"
:start
%PYTHON% "%~dp0main.py" %*
set "CODE=%errorlevel%"
:end
rem A window opened by a double click would close before its last lines can be read
if "%~1"=="" pause
exit /b %CODE%
