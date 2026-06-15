import sys, os
sys.path.insert(0, '.')

# 清理缓存
import shutil
if os.path.exists('__pycache__'):
    shutil.rmtree('__pycache__')
if os.path.exists('services/__pycache__'):
    shutil.rmtree('services/__pycache__')

import api_server
import json

print('=== 用 Flask test client 测试 ===')
client = api_server.app.test_client()

# 测试 health
resp = client.get('/api/health')
data = json.loads(resp.data.decode('utf-8'))
print('/api/health 字段:', sorted(data.keys()))
print('包含 signature:', 'signature' in data)
print()

# 测试 status
resp2 = client.get('/api/status')
data2 = json.loads(resp2.data.decode('utf-8'))
print('/api/status 字段:', sorted(data2.keys()))
print('包含 signature:', 'signature' in data2)
print()

# 测试 login
resp3 = client.post('/api/auth/login', json={'username': 'admin', 'password': 'admin123'})
data3 = json.loads(resp3.data.decode('utf-8'))
print('/api/auth/login 字段:', sorted(data3.keys()))
print('包含 signature:', 'signature' in data3)
print('包含 public_key:', 'public_key' in data3)
