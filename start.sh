#!/bin/bash
# 启动API服务

cd "$(dirname "$0")"

# 激活虚拟环境
if [ -d "venv" ]; then
    source venv/bin/activate
fi

# 后台运行
nohup python3 api_server.py > api.log 2>&1 &

echo "服务已启动，PID: $!"
echo "日志文件: api.log"
