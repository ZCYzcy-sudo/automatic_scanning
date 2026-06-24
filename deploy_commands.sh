# 在服务器上执行以下命令

# 1. 创建项目目录
mkdir -p /opt/automatic_scanning
cd /opt/automatic_scanning

# 2. 如果有Git仓库，直接克隆（推荐）
# git clone <你的仓库地址> .

# 或者使用scp从本地上传（在本地执行）
# scp -r /path/to/local/automatic_scanning/* root@106.52.220.189:/opt/automatic_scanning/

# 3. 安装依赖
pip3 install flask pycryptodome requests curl_cffi tenacity cpca

# 4. 启动服务
nohup python3 api_server.py > api.log 2>&1 &

# 5. 查看服务状态
sleep 3
curl http://127.0.0.1:8765/api/health

# 6. 开放端口（防火墙）
firewall-cmd --permanent --add-port=8765/tcp
firewall-cmd --reload