import sys, os
sys.path.insert(0, '.')

# 清理缓存，确保加载新代码
import shutil
for dir in ['__pycache__', 'services/__pycache__']:
    if os.path.exists(dir):
        shutil.rmtree(dir)
print('已清理缓存')

# 重新导入
import importlib
import services.crypto_service
importlib.reload(services.crypto_service)

from services.crypto_service import get_crypto_service

crypto = get_crypto_service()

print(f'\n公钥长度: {len(crypto.get_public_key())}')
print(f'公钥前100字符:\n{crypto.get_public_key()[:100]}...\n')

# 测试签名
test_data = {'success': True, 'msg': 'hello'}
signed = crypto.sign_response(test_data)

print('=== 服务端签名结果 ===')
print('原始数据:', test_data)
print()
print('签名后数据:')
for k, v in signed.items():
    if k == 'public_key':
        print(f'  {k}: {v[:60]}...')
    elif k == 'signature':
        print(f'  {k}: {v[:60]}...')
    else:
        print(f'  {k}: {v}')
print()

# 验证签名（服务端内部验证）
print('=== 服务端验证签名 ===')
verify_data = {k: v for k, v in signed.items() if k != 'signature'}
result = crypto.verify_signature(verify_data, signed['signature'])
print(f'验证结果: {result}')
