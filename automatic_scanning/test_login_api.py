import requests
import json
import time

base_url = 'http://127.0.0.1:8765'

# 等待服务启动
time.sleep(2)

# 1. 测试登录
print('=' * 50)
print('1. 测试登录接口')
print('=' * 50)
r = requests.post(f'{base_url}/api/login', json={'username': 'testuser', 'password': '123456'})
print(f'状态码: {r.status_code}')
result = r.json()
print(f'响应: {json.dumps(result, ensure_ascii=False, indent=2)}')

if result.get('ok') and result.get('token'):
    token = result['token']
    print(f'\n获取到 Token: {token[:30]}...')

    # 2. 测试带认证的扫码请求
    print('\n' + '=' * 50)
    print('2. 测试带认证的扫码请求')
    print('=' * 50)
    headers = {'Authorization': f'Bearer {token}'}
    r2 = requests.post(f'{base_url}/api/scan', json={'code': 'JT1234567890123'}, headers=headers)
    print(f'状态码: {r2.status_code}')
    print(f'响应: {json.dumps(r2.json(), ensure_ascii=False, indent=2)}')

    # 3. 测试不带认证的扫码请求（应该被拒绝）
    print('\n' + '=' * 50)
    print('3. 测试不带认证的扫码请求（应该被拒绝）')
    print('=' * 50)
    r3 = requests.post(f'{base_url}/api/scan', json={'code': 'JT1234567890123'})
    print(f'状态码: {r3.status_code}')
    print(f'响应: {json.dumps(r3.json(), ensure_ascii=False, indent=2)}')

    # 4. 测试登出
    print('\n' + '=' * 50)
    print('4. 测试登出')
    print('=' * 50)
    r5 = requests.post(f'{base_url}/api/logout', headers=headers)
    print(f'状态码: {r5.status_code}')
    print(f'响应: {json.dumps(r5.json(), ensure_ascii=False, indent=2)}')

    # 5. 测试登出后的请求（应该被拒绝）
    print('\n' + '=' * 50)
    print('5. 测试登出后的扫码请求（应该被拒绝）')
    print('=' * 50)
    r6 = requests.post(f'{base_url}/api/scan', json={'code': 'JT1234567890123'}, headers=headers)
    print(f'状态码: {r6.status_code}')
    print(f'响应: {json.dumps(r6.json(), ensure_ascii=False, indent=2)}')

# 6. 测试健康检查（不需要认证）
print('\n' + '=' * 50)
print('6. 测试健康检查（不需要认证）')
print('=' * 50)
r7 = requests.get(f'{base_url}/api/health')
print(f'状态码: {r7.status_code}')
print(f'响应: {json.dumps(r7.json(), ensure_ascii=False, indent=2)}')

print('\n' + '=' * 50)
print('测试完成！')
print('=' * 50)
