import sys, os
sys.path.insert(0, '.')

# 清理所有缓存
import shutil
for dir in ['__pycache__', 'services/__pycache__']:
    if os.path.exists(dir):
        shutil.rmtree(dir)

# 重置密钥
import sqlite3
db = 'scan_data.db'
conn = sqlite3.connect(db)
cursor = conn.cursor()
cursor.execute('DELETE FROM service_secrets')
conn.commit()
conn.close()
print('已重置密钥\n')

# 现在导入并测试（不使用Flask）
from services.crypto_service import get_crypto_service
crypto = get_crypto_service()

print(f'公钥长度: {len(crypto.get_public_key())}')
print(f'公钥是否为PEM格式: {"BEGIN PUBLIC KEY" in crypto.get_public_key()}')
print()
print('公钥内容:')
print(crypto.get_public_key())
print()

# 测试签名
test_data = {'success': True, 'msg': 'hello'}
signed = crypto.sign_response(test_data)
print('签名结果:')
print(f'  signature: {signed["signature"][:60]}...')
print(f'  timestamp: {signed["timestamp"]}')

# 验证签名
verify_data = {k: v for k, v in signed.items() if k != 'signature'}
result = crypto.verify_signature(verify_data, signed['signature'])
print()
print(f'验证结果: {"成功 ✓" if result else "失败 ✗"}')
