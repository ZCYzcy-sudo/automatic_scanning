import sys, os, json
sys.path.insert(0, '.')

# 清理缓存
import shutil
for dir in ['__pycache__', 'services/__pycache__']:
    if os.path.exists(dir):
        shutil.rmtree(dir)

# 重新加载模块
import importlib
import services.crypto_service
importlib.reload(services.crypto_service)

from services.crypto_service import get_crypto_service
crypto = get_crypto_service()

print(f'公钥长度: {len(crypto.get_public_key())}')
print(f'公钥格式: {crypto.get_public_key()[:50]}...\n')

# 测试签名
test_data = {'success': True, 'msg': 'hello'}
signed = crypto.sign_response(test_data)

print('=== 签名结果 ===')
for k, v in signed.items():
    if k == 'public_key':
        print(f'  {k}: {v[:60]}...')
    elif k == 'signature':
        print(f'  {k}: {v[:60]}...')
    else:
        print(f'  {k}: {v}')
print()

# 服务端验证
print('=== 服务端验证 ===')
verify_data = {k: v for k, v in signed.items() if k != 'signature'}
result = crypto.verify_signature(verify_data, signed['signature'])
print(f'验证结果: {"成功 ✓" if result else "失败 ✗"}')

# 测试被篡改的数据
print()
print('=== 测试数据被篡改 ===')
signed['msg'] = 'hacked'
verify_data2 = {k: v for k, v in signed.items() if k != 'signature'}
result2 = crypto.verify_signature(verify_data2, signed['signature'])
print(f'验证结果: {"成功 ✓（应该失败！）" if result2 else "失败 ✗（正确）"}')
