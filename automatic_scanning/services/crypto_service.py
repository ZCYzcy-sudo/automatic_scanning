"""
密钥管理服务 - 负责RSA密钥对生成、存储和响应签名
使用RSA非对称加密：服务端用私钥签名，前端用公钥验证
"""
import json
import os
import sqlite3
import threading
from datetime import datetime
from typing import Tuple

from Crypto.PublicKey import RSA
from Crypto.Signature import pkcs1_15
from Crypto.Hash import SHA256

from services.event_bus import emit_log

# 全局服务实例
_crypto_service = None
_crypto_lock = threading.Lock()


class CryptoService:
    """密钥服务：生成RSA密钥对和签名响应"""

    def __init__(self):
        # 加载或生成RSA密钥对
        self._private_key, self._public_key_pem = self._load_or_create_rsa_keypair()
        # 提取公钥字符串（用于返回给前端）
        self._public_key_str = self._extract_public_key_str()
        emit_log(f"🔑 CryptoService 初始化完成，RSA公钥长度: {len(self._public_key_str)}")

    def _load_or_create_rsa_keypair(self) -> Tuple[str, str]:
        """加载或创建RSA密钥对（兼容旧表结构）"""
        db_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scan_data.db")
        db_path = os.path.abspath(db_path)

        try:
            conn = sqlite3.connect(db_path)
            cursor = conn.cursor()

            # 检查现有表结构
            cursor.execute("PRAGMA table_info(service_secrets)")
            columns = cursor.fetchall()
            col_names = [col[1] for col in columns]
            
            # 如果是旧结构（secret_key），删除旧表重建
            if 'secret_key' in col_names and 'private_key' not in col_names:
                cursor.execute("DROP TABLE IF EXISTS service_secrets")
                conn.commit()
                emit_log("🔄 检测到旧表结构，已删除重建")

            # 创建新表结构
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS service_secrets (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    private_key TEXT NOT NULL,
                    public_key TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    version INTEGER NOT NULL DEFAULT 2
                )
            """)
            conn.commit()

            # 查询现有密钥
            cursor.execute("SELECT private_key, public_key FROM service_secrets ORDER BY id DESC LIMIT 1")
            row = cursor.fetchone()

            # 检查是否是有效的RSA PEM格式密钥
            if row and row[0] and "-----BEGIN RSA PRIVATE KEY-----" in row[0]:
                conn.close()
                emit_log("🔑 已加载RSA密钥对")
                return row[0], row[1]

            # 生成新RSA密钥对 (2048位)
            key = RSA.generate(2048)
            private_pem = key.export_key().decode('utf-8')
            public_pem = key.publickey().export_key().decode('utf-8')
            created_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

            cursor.execute(
                "INSERT INTO service_secrets (private_key, public_key, created_at) VALUES (?, ?, ?)",
                (private_pem, public_pem, created_at)
            )
            conn.commit()
            conn.close()

            emit_log("🔑 生成新的RSA密钥对 (2048位)")
            return private_pem, public_pem

        except Exception as e:
            emit_log(f"⚠️ RSA密钥存储失败: {e}")
            # 回退：生成临时密钥（内存中，重启后失效）
            key = RSA.generate(2048)
            return key.export_key().decode('utf-8'), key.publickey().export_key().decode('utf-8')

    def _extract_public_key_str(self) -> str:
        """提取公钥字符串（用于返回给前端）"""
        # 直接返回PEM格式的公钥，前端可以使用它验证签名
        return self._public_key_pem

    def get_public_key(self) -> str:
        """获取公钥（返回给前端用于验证签名）"""
        return self._public_key_str

    def sign_data(self, data: dict) -> str:
        """对数据进行RSA签名

        Args:
            data: 要签名的数据字典

        Returns:
            签名字符串 (Base64编码)
        """
        try:
            # 导入RSA密钥
            key = RSA.import_key(self._private_key)

            # 将数据转为标准JSON字符串
            json_str = json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":"))

            # 计算SHA256哈希
            h = SHA256.new(json_str.encode('utf-8'))

            # 使用私钥签名
            signature = pkcs1_15.new(key).sign(h)

            # 返回Base64编码
            import base64
            return base64.b64encode(signature).decode('utf-8')

        except Exception as e:
            emit_log(f"⚠️ 签名失败: {e}")
            return ""

    def verify_signature(self, data: dict, signature: str) -> bool:
        """验证签名（服务端内部使用）

        Args:
            data: 已签名的数据
            signature: 签名字符串

        Returns:
            True表示验证通过
        """
        try:
            # 导入公钥
            key = RSA.import_key(self._public_key_pem)

            # 移除signature和public_key字段后重新计算（与sign_body一致）
            data_copy = {k: v for k, v in data.items() if k not in ("signature", "public_key")}

            json_str = json.dumps(data_copy, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
            h = SHA256.new(json_str.encode('utf-8'))

            # 解码签名
            import base64
            sig_bytes = base64.b64decode(signature)

            # 验证签名
            pkcs1_15.new(key).verify(h, sig_bytes)
            return True

        except Exception as e:
            emit_log(f"⚠️ 签名验证失败: {e}")
            return False

    def sign_response(self, response_data: dict) -> dict:
        """对API响应添加签名

        在原始数据基础上添加 signature 和 timestamp 字段
        """
        timestamp = int(datetime.now().timestamp())

        # 创建签名数据体（不包含signature和public_key，只包含业务数据和timestamp）
        sign_body = {
            **{k: v for k, v in response_data.items() if k not in ('signature', 'public_key')},
            "timestamp": timestamp
        }

        # 计算签名
        signature = self.sign_data(sign_body)

        # 返回带签名的响应
        return {
            **response_data,
            "signature": signature,
            "timestamp": timestamp,
            "public_key": self._public_key_str
        }


def get_crypto_service() -> CryptoService:
    """获取单例的CryptoService"""
    global _crypto_service
    if _crypto_service is None:
        with _crypto_lock:
            if _crypto_service is None:
                _crypto_service = CryptoService()
    return _crypto_service
