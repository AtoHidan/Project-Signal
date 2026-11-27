@echo off
cd /d "%~dp0"
if exist "%~dp0dist\v0.6\SIGNAL\SIGNAL.exe" (
    start "" "%~dp0dist\v0.6\SIGNAL\SIGNAL.exe"
    exit /b
)
if not exist "%~dp0.venv\Scripts\pythonw.exe" (
    echo Run Setup SIGNAL.cmd first, or use the portable distribution.
    pause
    exit /b 1
)
start "" "%~dp0.venv\Scripts\pythonw.exe" "%~dp0launch.py"
