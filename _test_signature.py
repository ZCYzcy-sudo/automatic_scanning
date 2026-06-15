import sys
import os
sys.path.insert(0, '.')

# 清理缓存
import shutil
if os.path.exists('__pycache__'):
    shutil.rmtree('__pycache__')
    print('已清理 __pycache__')
if os.path.exists('services/__pycache__'):
    shutil.rmtree('services/__pycache__')
    print('已清理 services/__pycache__')

# 直接导入 api_server
print('正在导入 api_server...')
import api_server
print('app:', api_server.app)
print('jsonify_signed 存在:', hasattr(api_server, 'jsonify_signed'))

# 测试函数
with api_server.app.app_context():
    print()
    print('测试 jsonify_signed:')
    result = api_server.jsonify_signed({'test': 'data'})
    body = result.get_data(as_text=True)
    print('响应内容:', body[:300])
    print('包含 signature:', 'signature' in body)
    print('包含 public_key:', 'public_key' in body)
