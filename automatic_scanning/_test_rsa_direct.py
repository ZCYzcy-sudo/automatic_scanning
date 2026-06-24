import sys, os, json
sys.path.insert(0, '.')

# 清理缓存
import shutil
for dir in ['__pycache__', 'services/__pycache__']:
    if os.path.exists(dir):
        shutil.rmtree(dir)

# 直接导入新的库测试
from Crypto.PublicKey import RSA
from Crypto.Signature import pkcs1_15
from Crypto.Hash import SHA256
import base64

# 生成测试密钥
print('=== 测试RSA签名验证 ===')
key = RSA.generate(2048)
private_pem = key.export_key()
public_pem = key.publickey().export_key()

# 测试数据
test_data = {'success': True, 'msg': 'hello'}
json_str = json.dumps(test_data, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
print(f'JSON字符串: {json_str}')

# 签名
h = SHA256.new(json_str.encode('utf-8'))
signature = pkcs1_15.new(RSA.import_key(private_pem)).sign(h)
sig_b64 = base64.b64encode(signature).decode('utf-8')
print(f'签名: {sig_b64[:50]}...')

# 验证
h2 = SHA256.new(json_str.encode('utf-8'))
try:
    pkcs1_15.new(RSA.import_key(public_pem)).verify(h2, signature)
    print('验证结果: 成功 ✓')
except Exception as e:
    print(f'验证结果: 失败 ✗ - {e}')

print()

# 现在测试带timestamp的签名
print('=== 测试带timestamp的签名 ===')
test_data_with_ts = {'success': True, 'msg': 'hello', 'timestamp': 1234567890}
json_str2 = json.dumps(test_data_with_ts, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
print(f'JSON字符串: {json_str2}')

h3 = SHA256.new(json_str2.encode('utf-8'))
signature2 = pkcs1_15.new(RSA.import_key(private_pem)).sign(h3)
sig_b64_2 = base64.b64encode(signature2).decode('utf-8')
print(f'签名: {sig_b64_2[:50]}...')

# 验证
h4 = SHA256.new(json_str2.encode('utf-8'))
try:
    pkcs1_15.new(RSA.import_key(public_pem)).verify(h4, signature2)
    print('验证结果: 成功 ✓')
except Exception as e:
    print(f'验证结果: 失败 ✗ - {e}')
