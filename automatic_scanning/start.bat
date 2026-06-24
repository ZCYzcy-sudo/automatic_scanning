@echo off
cd /d %~dp0

echo =======================================================
echo   Auto-Scan API Server - Starting...
echo =======================================================
echo.

netstat -ano | findstr :8765 | findstr LISTENING > _port.tmp 2>nul
if exist _port.tmp (
    echo [INFO] Port 8765 is in use, stopping old process...
    for /f "tokens=5" %%a in (_port.tmp) do (
        taskkill /F /PID %%a >nul 2>&1
    )
    del _port.tmp >nul 2>&1
    ping -n 2 127.0.0.1 >nul
)

set _PY=
where py >nul 2>&1
if %errorlevel%==0 (
    set _PY=py
    goto :found
)
where python >nul 2>&1
if %errorlevel%==0 (
    set _PY=python
    goto :found
)
where python3 >nul 2>&1
if %errorlevel%==0 (
    set _PY=python3
    goto :found
)

:found
if "%_PY%"=="" (
    echo [ERROR] Python not found. Please install Python 3.8+
    pause
    exit /b 1
)

echo [INFO] Using Python: %_PY%
%_PY% --version
echo.

echo [INFO] Starting API Server...
%_PY% api_server.py

echo.
echo =======================================================
echo   Server stopped.
echo =======================================================
pause
