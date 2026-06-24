#!/bin/bash
# Auto-Scan API Server - Start script (Linux/macOS)

cd "$(dirname "$0")"

echo "======================================================="
echo "  Auto-Scan API Server - Starting..."
echo "======================================================="
echo

# Kill old process on port 8765
PORT_PID=$(lsof -ti:8765 2>/dev/null)
if [ -n "$PORT_PID" ]; then
    echo "[INFO] Port 8765 is in use, stopping old process: $PORT_PID"
    kill -9 $PORT_PID 2>/dev/null
    sleep 1
fi

# Auto-detect Python
PYTHON_CMD=""
if command -v python3 &> /dev/null; then
    PYTHON_CMD="python3"
elif command -v python &> /dev/null; then
    PYTHON_CMD="python"
else
    echo "[ERROR] Python not found. Please install Python 3.8+"
    exit 1
fi

echo "[INFO] Using Python: $PYTHON_CMD"
$PYTHON_CMD --version
echo

echo "[INFO] Starting API Server..."
$PYTHON_CMD api_server.py

echo
echo "======================================================="
echo "  Server stopped."
echo "======================================================="
