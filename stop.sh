#!/bin/bash
# 停止API服务

echo "正在停止服务..."

# 查找并停止占用8765端口的进程
pid=$(lsof -ti:8765)

if [ -n "$pid" ]; then
    kill $pid
    echo "已停止服务，PID: $pid"
else
    echo "未找到运行中的服务"
fi
