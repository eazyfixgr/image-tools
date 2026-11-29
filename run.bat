@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo Run setup.bat first to install Image Tools.
    pause
    exit /b 1
)
".venv\Scripts\python.exe" -m image_tools
if errorlevel 1 (
    echo.
    echo Image Tools could not start. See the error above.
    pause
    exit /b 1
)
