@echo off
title Lyrics Everywhere
cd /d "%~dp0"

if not exist "lyrics_everywhere.py" goto NO_SCRIPT

if exist "LyricsEverywhere.exe" (
    start "" "LyricsEverywhere.exe"
    exit /b 0
)

where py >nul 2>&1
if not errorlevel 1 goto USE_PY

where python >nul 2>&1
if not errorlevel 1 goto USE_PYTHON

where python3 >nul 2>&1
if not errorlevel 1 goto USE_PYTHON3

goto NO_PYTHON

:USE_PY
set "PYCMD=py -3"
goto CHECK_TK

:USE_PYTHON
set "PYCMD=python"
goto CHECK_TK

:USE_PYTHON3
set "PYCMD=python3"
goto CHECK_TK

:CHECK_TK
call %PYCMD% -c "import tkinter" >nul 2>&1
if not errorlevel 1 goto RUN
echo [ERROR] Python was found, but tkinter is missing or broken.
echo Reinstall Python with the "tcl/tk and IDLE" option enabled.
echo Python command: %PYCMD%
goto FAIL

:RUN
echo Starting Lyrics Everywhere from %CD% ...
call %PYCMD% "lyrics_everywhere.py"
set "RC=%ERRORLEVEL%"
if not "%RC%"=="0" echo [ERROR] Lyrics Everywhere exited with code %RC%.
echo.
pause
exit /b %RC%

:NO_SCRIPT
echo [ERROR] lyrics_everywhere.py not found in: %CD%
echo Put start.bat in the same folder as lyrics_everywhere.py.
goto FAIL

:NO_PYTHON
echo [ERROR] Python was not found on PATH.
echo Install Python from https://www.python.org/downloads/
echo and make sure "Add Python to PATH" is checked during setup.
goto FAIL

:FAIL
echo.
echo Fix the issue above, then run start.bat again.
pause
exit /b 1
