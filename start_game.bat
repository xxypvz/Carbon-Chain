@echo off
rem Double-click launcher for Carbon Chain (no console window).
cd /d "%~dp0"
if exist ".venv\Scripts\pythonw.exe" (
    start "" ".venv\Scripts\pythonw.exe" -m src.main
    exit /b 0
)
where py >nul 2>nul
if %errorlevel%==0 (
    start "" py -3 -m src.main
    exit /b 0
)
start "" python -m src.main
