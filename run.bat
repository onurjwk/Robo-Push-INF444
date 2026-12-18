@echo off
rem ROBO-PUSH launcher: works from any folder and with a double click.
rem Extra arguments are passed on, e.g.  run.bat --level 5   or   run.bat --stats
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo Virtual environment not found. Create it once with:
    echo     python -m venv .venv
    echo     .venv\Scripts\python.exe -m pip install -r requirements.txt
    pause
    exit /b 1
)
".venv\Scripts\python.exe" -m robopush %*
if errorlevel 1 pause
