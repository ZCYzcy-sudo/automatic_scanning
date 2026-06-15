@echo off
cd /d %~dp0

set PYTHON=C:\Program Files\Tencent\Marvis\MarvisAgent\1.0.1100.150\runtime\python311\python.exe

echo =======================================================
echo   API Server starting...
echo =======================================================
echo.

netstat -ano ^| findstr :8765 ^| findstr LISTENING > temp_port.txt
if exist temp_port.txt (
    echo Found existing process on port 8765, stopping...
    for /f "tokens=5" %%a in (temp_port.txt) do (
        taskkill /F /PID %%a >nul 2>&1
    )
    del temp_port.txt
    timeout /t 1 /nobreak >nul
)

echo Starting API Server...
"%PYTHON%" api_server.py

echo.
echo =======================================================
echo   Server stopped.
echo =======================================================
pause >nul
