@echo off
setlocal
cd /d "%~dp0"

echo ===================================================
echo     Moto Buds Desktop Utility - One-Click Launcher
echo ===================================================
echo.

:: Detect virtualenv Python
set "PYTHON_EXE=windows\.venv\Scripts\python.exe"
if not exist "%PYTHON_EXE%" (
    set "PYTHON_EXE=python"
)

:: 1. Start Python Bluetooth/RFCOMM Bridge Server in background
echo [1/3] Starting Bluetooth RFCOMM bridge...
start "Moto Buds Python Bridge" /min cmd /c ""%PYTHON_EXE%" windows\test.py"

:: 2. Start Web Dev Server in background
echo [2/3] Starting UI Web Server...
start "Moto Buds UI Server" /min cmd /c "node scripts\dev-server.js"

:: 3. Give servers a moment to bind and launch default browser
echo [3/3] Launching Moto Buds Utility in Browser...
timeout /t 2 /nobreak >nul
start http://127.0.0.1:5173

echo.
echo Application is running at http://127.0.0.1:5173
echo You can minimize this window. Close it or press any key to exit.
echo ===================================================
pause
