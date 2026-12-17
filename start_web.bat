@echo off
rem Double-click launcher for Carbon Chain web version (local server + relay + browser).
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" (
    start "Carbon Chain Web" /min ".venv\Scripts\python.exe" tools\serve_web.py
    exit /b 0
)
where py >nul 2>nul
if %errorlevel%==0 (
    start "Carbon Chain Web" /min py -3 tools\serve_web.py
    exit /b 0
)
start "Carbon Chain Web" /min python tools\serve_web.py
