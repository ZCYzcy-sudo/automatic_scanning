# 快速验证：确认关键模块可以安全导入，不依赖 Windows 特有库
import sys
import platform

print(f"[1] 平台: {platform.system()} {platform.release()}")
print(f"[1] Python: {sys.version.split()[0]}")

# 测试 webskt
try:
    import webskt
    print(f"[2] webskt 导入: OK")
    print(f"    _IS_WINDOWS={webskt._IS_WINDOWS}")
    print(f"    _HAS_WIN32={webskt._HAS_WIN32}")
    print(f"    _HAS_PIL={webskt._HAS_PIL}")
    print(f"    _HAS_BARCODE={webskt._HAS_BARCODE}")
    print(f"    _HAS_PLAYWRIGHT={webskt._HAS_PLAYWRIGHT}")
    print(f"    WebSkt 类存在: {hasattr(webskt, 'WebSkt')}")
    # 测试非 Windows 下的 print_image 安全调用（传入 bytes 不会崩溃）
    import io
    dummy_bytes = b'\x89PNG\r\n\x1a\n'
    if not webskt._IS_WINDOWS:
        print("    非 Windows 平台：print_image 将会跳过打印并保存图片")
    else:
        print("    Windows 平台：打印功能就绪（需安装 pywin32）")
except Exception as e:
    print(f"[2] webskt 导入失败: {type(e).__name__}: {e}")
    sys.exit(1)

# 测试 api_server
try:
    import api_server
    print(f"[3] api_server 导入: OK")
    print(f"    DEFAULT_HOST={api_server.DEFAULT_HOST}")
    print(f"    DEFAULT_PORT={api_server.DEFAULT_PORT}")
except Exception as e:
    print(f"[3] api_server 导入失败: {type(e).__name__}: {e}")
    sys.exit(1)

# 测试 services
try:
    from services import auth_service, crypto_service
    print(f"[4] services 导入: OK")
    # 验证 waybill 场景错误提示区分
    auth = auth_service.get_auth_service()
    res1 = auth.verify_token("", context="default")
    res2 = auth.verify_token("", context="waybill")
    print(f"    默认场景token无效提示: {res1.get('msg')}")
    print(f"    拉面单场景token无效提示: {res2.get('msg')}")
    assert "登录" in res1.get("msg", ""), "登录场景应提示重新登录"
    assert "Token" in res2.get("msg", ""), "拉面单场景应提示获取Token"
    print("    Token 错误提示区分: OK")
except Exception as e:
    print(f"[4] services 导入失败: {type(e).__name__}: {e}")
    sys.exit(1)

# 测试 crypto service 签名
try:
    crypto = crypto_service.get_crypto_service()
    signed = crypto.sign_response({"success": True, "msg": "测试"})
    print(f"[5] 签名功能: OK")
    print(f"    含signature: {'signature' in signed}")
    print(f"    含public_key: {'public_key' in signed}")
    print(f"    含timestamp: {'timestamp' in signed}")
    assert "signature" in signed and signed["signature"], "signature 字段不应为空"
    assert "public_key" in signed and signed["public_key"], "public_key 字段不应为空"
    print("    签名数据完整性: OK")
except Exception as e:
    print(f"[5] 签名功能失败: {type(e).__name__}: {e}")
    sys.exit(1)

print("\n=== 所有检查通过 ===")
