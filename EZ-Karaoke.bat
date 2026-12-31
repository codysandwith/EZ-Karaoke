@echo off
rem Starts EZ Karaoke on Windows: double-click this, or drop a song on it.
setlocal
title EZ Karaoke
set "HERE=%~dp0"
set "PYTHONUTF8=1"
set "PYTHONPATH=%HERE%"
set "TRY=import sys; sys.exit(not (3, 10) <= sys.version_info[:2] <= (3, 14))"
for %%P in ("py -3" "python" "py -3.14" "py -3.13" "py -3.12" "py -3.11" "py -3.10") do (
    %%~P -c "%TRY%" >nul 2>nul && set "PY=%%~P" && goto found
)
echo EZ Karaoke needs Python 3.10 to 3.14.
echo The quickest way: winget install Python.Python.3.14
echo Or get 3.14 from https://www.python.org/downloads/ and tick "Add python.exe to PATH" when installing.
echo Newer ones than 3.14 have not been tried with EZ Karaoke yet.
echo Then start this again.
pause
exit /b 1

:found
%PY% -B -m ez_karaoke.setup
if errorlevel 1 (
    echo.
    pause
    exit /b 1
)
rem The same rule as in ez_karaoke\paths.py: next to this file if settings.yml is, and else in the home folder.
set "OWN=%USERPROFILE%\EZ Karaoke\"
if exist "%HERE%settings.yml" set "OWN=%HERE%"
"%OWN%.venv\Scripts\python.exe" -B -m ez_karaoke %*
