import sys
sys.path.insert(0, '.')

import json
import hashlib
import hmac
import base64

# 获取服务端签名
from services.crypto_service import get_crypto_service
crypto = get_crypto_service()

# 测试数据
test_data = {'success': True, 'msg': 'hello'}
signed = crypto.sign_response(test_data)

print("=== 服务端签名结果 ===")
print("原始数据:", test_data)
print()
print("签名后数据:")
for k, v in signed.items():
    print(f"  {k}: {v}")
print()

# 提取各部分
original = {k: v for k, v in signed.items() if k != 'signature'}
sig = signed['signature']
pub_key = signed['public_key']
timestamp = signed['timestamp']

print("=== 前端验证流程 ===")

# 1. 构建验证数据（模拟前端：移除signature）
verify_data = {k: v for k, v in signed.items() if k != 'signature'}
print("1. 移除signature后的数据:", verify_data)
print()

# 2. 序列化（关键！必须与服务端一致）
# 服务端使用: json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
json_str = json.dumps(verify_data, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
print("2. JSON序列化结果:")
print(f"   '{json_str}'")
print()

# 3. 使用 public_key 作为密钥计算HMAC
computed_sig = hmac.new(
    pub_key.encode("utf-8"),
    json_str.encode("utf-8"),
    hashlib.sha256
).digest()
computed_sig_b64 = base64.b64encode(computed_sig).decode("utf-8")
print("3. 使用public_key作为密钥计算的签名:")
print(f"   '{computed_sig_b64}'")
print()

# 4. 比对
print("4. 比对结果:")
print(f"   原始签名: {sig}")
print(f"   计算签名: {computed_sig_b64}")
print(f"   是否一致: {sig == computed_sig_b64}")
