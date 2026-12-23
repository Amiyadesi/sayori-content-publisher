@echo off
setlocal
cd /d "%~dp0"
py -3 -c "import sqlite3,sys;sys.exit(sys.version_info < (3,10))" >nul 2>&1
if not errorlevel 1 goto pylauncher
python -c "import sqlite3,sys;sys.exit(sys.version_info < (3,10))" >nul 2>&1
if not errorlevel 1 goto exe
echo Please install Python 3.10 or newer from https://www.python.org/downloads/windows/
echo Then run Start.cmd again.
if exist "personal\Amiya_Studio.html" echo Offline fallback: open personal\Amiya_Studio.html
pause
exit /b 1
:pylauncher
py -3 -X utf8 -B desk.py
goto done
:exe
python -X utf8 -B desk.py
:done
if errorlevel 1 pause
endlocal
