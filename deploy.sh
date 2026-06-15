#!/bin/bash
# 自动扫描 API Server 部署脚本

set -e

echo "========================================"
echo "  自动扫描 API Server 部署脚本"
echo "========================================"
echo ""

# 检查Python
if ! command -v python3 &> /dev/null; then
    echo "[错误] 未找到Python3，请先安装"
    exit 1
fi

echo "[1/4] Python版本: $(python3 --version)"

# 创建虚拟环境（推荐）
if [ ! -d "venv" ]; then
    echo "[2/4] 创建虚拟环境..."
    python3 -m venv venv
fi

# 激活虚拟环境
source venv/bin/activate

# 安装依赖
echo "[3/4] 安装Python依赖..."
pip install --upgrade pip
pip install -r requirements.txt

# 创建数据目录
if [ ! -d "data" ]; then
    mkdir -p data
fi

echo "[4/4] 部署完成！"
echo ""
echo "启动服务: source venv/bin/activate && python3 api_server.py"
echo "或使用后台运行: nohup python3 api_server.py &"
echo ""
