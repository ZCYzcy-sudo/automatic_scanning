import sys, os
sys.path.insert(0, '.')

# 清理缓存
import shutil
for dir in ['__pycache__', 'services/__pycache__']:
    if os.path.exists(dir):
        shutil.rmtree(dir)

# 直接测试 CryptoService
from services.crypto_service import get_crypto_service

print('=== 测试 CryptoService ===')
crypto = get_crypto_service()

print(f'公钥长度: {len(crypto.get_public_key())}')
print(f'公钥格式: {"BEGIN PUBLIC KEY" in crypto.get_public_key()}')
print()

# 检查数据库
import sqlite3
db = 'scan_data.db'
conn = sqlite3.connect(db)
cursor = conn.cursor()

cursor.execute('SELECT COUNT(*) FROM service_secrets')
count = cursor.fetchone()[0]
print(f'数据库密钥记录数: {count}')

if count == 0:
    print('❌ 密钥没有保存到数据库！')
    print()
    print('=== 手动测试密钥保存 ===')
    from Crypto.PublicKey import RSA
    key = RSA.generate(2048)
    private_pem = key.export_key().decode('utf-8')
    public_pem = key.publickey().export_key().decode('utf-8')
    
    try:
        cursor.execute(
            'INSERT INTO service_secrets (private_key, public_key, created_at) VALUES (?, ?, ?)',
            (private_pem, public_pem, 'test')
        )
        conn.commit()
        print('✅ 手动插入成功')
    except Exception as e:
        print(f'❌ 手动插入失败: {e}')

conn.close()
