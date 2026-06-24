#!/bin/bash
# Auto-Scan API Server - Stop script (Linux/macOS)

echo "======================================================="
echo "  Stopping API Server..."
echo "======================================================="
echo

PORT_PID=$(lsof -ti:8765 2>/dev/null)
if [ -n "$PORT_PID" ]; then
    echo "[INFO] Stopping process on port 8765: $PORT_PID"
    kill -9 $PORT_PID 2>/dev/null
    echo "[OK] Server stopped."
else
    echo "[INFO] No process running on port 8765."
fi

echo
echo "======================================================="
echo "  Done."
echo "======================================================="
