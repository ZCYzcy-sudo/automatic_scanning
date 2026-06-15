import requests
import json
import time

base_url = 'http://127.0.0.1:8765'

# 等待服务启动
print("等待服务启动...")
time.sleep(3)

# 先测试健康检查
print('\n测试健康检查...')
try:
    r = requests.get(f'{base_url}/api/health', timeout=5)
    print(f'状态码: {r.status_code}')
    print(f'响应: {r.text}')
except Exception as e:
    print(f'请求失败: {e}')

# 测试根路径
print('\n测试根路径...')
try:
    r = requests.get(f'{base_url}/', timeout=5)
    print(f'状态码: {r.status_code}')
    print(f'响应: {r.text[:500]}')
except Exception as e:
    print(f'请求失败: {e}')
