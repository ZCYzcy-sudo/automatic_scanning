@echo off

echo =======================================================
echo   Stopping API Server...
echo =======================================================
echo.

netstat -ano | findstr :8765 | findstr LISTENING > _port.tmp 2>nul
if exist _port.tmp (
    echo [INFO] Stopping processes on port 8765...
    for /f "tokens=5" %%a in (_port.tmp) do (
        echo [INFO] Killing PID %%a
        taskkill /F /PID %%a >nul 2>&1
    )
    del _port.tmp >nul 2>&1
    echo [OK] Server stopped.
) else (
    echo [INFO] No process running on port 8765.
)

echo.
echo =======================================================
echo   Done.
echo =======================================================
pause
