@echo off
echo =======================================================
echo   Stopping API Server...
echo =======================================================
echo.

netstat -ano ^| findstr :8765 ^| findstr LISTENING > temp_port.txt
if exist temp_port.txt (
    echo Stopping processes on port 8765...
    for /f "tokens=5" %%a in (temp_port.txt) do (
        echo Killing PID %%a...
        taskkill /F /PID %%a >nul 2>&1
    )
    del temp_port.txt
) else (
    echo No process found on port 8765.
)

echo.
echo =======================================================
echo   Done.
echo =======================================================
pause
