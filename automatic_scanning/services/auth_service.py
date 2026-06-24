"""
认证服务：用户登录 / Token 生成 / Token 验证 / 自动过期。
"""

from __future__ import annotations

import datetime
import hashlib
import secrets
import threading
from typing import Optional, Dict

from db import (
    create_auth_user,
    get_auth_user_by_username,
    save_auth_token,
    get_auth_token,
    delete_auth_token,
    delete_auth_tokens_by_user,
    delete_expired_tokens,
    update_auth_user,
    delete_auth_user,
    list_auth_users,
)
from services.event_bus import emit_log


class AuthService:
    """用户认证服务。"""

    def __init__(self):
        self._lock = threading.Lock()
        self.token_expire_hours = 72  # Token有效期3天
        emit_log("🔐 AuthService 初始化完成")

    def _hash_password(self, password: str) -> str:
        """密码哈希（使用盐值）。"""
        salt = "autoscanning_salt_2024"
        return hashlib.sha256((password + salt).encode()).hexdigest()

    def _generate_token(self) -> str:
        """生成随机token。"""
        return secrets.token_urlsafe(32)

    def _calculate_expire_time(self, hours: int = None) -> str:
        """计算过期时间。"""
        expire_hours = hours or self.token_expire_hours
        expire_time = datetime.datetime.now() + datetime.timedelta(hours=expire_hours)
        return expire_time.strftime("%Y-%m-%d %H:%M:%S")

    def _is_expired(self, expire_time_str: str) -> bool:
        """检查时间是否已过期。"""
        if not expire_time_str:
            return False
        try:
            expire_time = datetime.datetime.strptime(expire_time_str, "%Y-%m-%d %H:%M:%S")
            return datetime.datetime.now() > expire_time
        except ValueError:
            return False

    def register(self, username: str, password: str, site: str = None, expire_at: str = None, notes: str = None, site_name: str = None) -> dict:
        """注册用户（账号已存在返回失败）。"""
        username = (username or "").strip()
        password = password or ""
        
        if not username or not password:
            return {"success": False, "msg": "用户名或密码不能为空"}
        
        password_hash = self._hash_password(password)
        success = create_auth_user(username, password_hash, site, expire_at, notes, password, site_name)
        
        if success:
            emit_log(f"🔐 用户注册成功: {username}")
            return {"success": True, "msg": "注册成功"}
        else:
            return {"success": False, "msg": "用户名已存在"}

    def login(self, username: str, password: str) -> dict:
        """登录验证，成功返回token。"""
        username = (username or "").strip()
        password = password or ""
        
        if not username or not password:
            return {"success": False, "msg": "用户名或密码不能为空", "error_type": "invalid_request", "print_data": {}}
        
        user = get_auth_user_by_username(username)
        if not user:
            return {"success": False, "msg": "用户不存在", "error_type": "user_not_found", "username": username, "site": None, "expire_at": None, "print_data": {}}
        
        if self._is_expired(user.get("expire_at")):
            return {"success": False, "msg": "账号已过期，请联系管理员", "error_type": "account_expired", "username": username, "site": user.get("site"), "expire_at": user.get("expire_at"), "print_data": {}}
        
        password_hash = self._hash_password(password)
        if password_hash != user.get("password_hash"):
            return {"success": False, "msg": "密码错误", "error_type": "wrong_password", "username": username, "site": user.get("site"), "expire_at": user.get("expire_at"), "print_data": {}}
        
        token = self._generate_token()
        expires_at = self._calculate_expire_time()
        
        # 删除该用户之前的token，确保只有一个有效token
        delete_auth_tokens_by_user(user["id"])
        
        success = save_auth_token(token, user["id"], expires_at)
        if not success:
            return {"success": False, "msg": "Token生成失败"}
        
        emit_log(f"🔐 用户登录成功: {username}")
        result = {
            "success": True,
            "msg": "登录成功",
            "token": token,
            "expires_at": expires_at,
            "username": username,
            "site": user.get("site"),
            "expire_at": user.get("expire_at"),
            "print_data": {}
        }
        # 添加公钥信息
        try:
            from services.crypto_service import get_crypto_service
            crypto = get_crypto_service()
            result["public_key"] = crypto.get_public_key()
        except Exception:
            pass
        return result

    def verify_token(self, token: str, context: str = "default") -> dict:
        """验证token是否有效。
        
        Args:
            token: 要验证的token
            context: 场景上下文，"waybill"表示拉面单场景，其他为通用场景
        """
        # 判断是否为拉面单场景
        is_waybill = context == "waybill"
        
        if not token or not token.strip():
            if is_waybill:
                return {"valid": False, "msg": "Token为空，请重新获取Token", "error_type": "token_empty"}
            else:
                return {"valid": False, "msg": "Token为空，请重新登录", "error_type": "token_empty"}
        
        token_info = get_auth_token(token.strip())
        if not token_info:
            if is_waybill:
                error_msg = "账号在其他地方登录"
            else:
                error_msg = "Token不存在或已失效，请重新登录"
            return {"valid": False, "msg": error_msg, "error_type": "token_invalid"}
        
        if self._is_expired(token_info.get("expires_at")):
            delete_auth_token(token)
            if is_waybill:
                error_msg = "Token已过期，请重新获取Token"
            else:
                error_msg = "Token已过期，请重新登录"
            return {"valid": False, "msg": error_msg, "error_type": "token_expired"}
        
        if self._is_expired(token_info.get("user_expire_at")):
            if is_waybill:
                error_msg = "账号已过期，请联系管理员续费"
            else:
                error_msg = "账号已过期，请联系管理员"
            return {"valid": False, "msg": error_msg, "error_type": "account_expired"}
        
        return {
            "valid": True,
            "msg": "验证通过",
            "user_id": token_info["user_id"],
            "username": token_info["username"],
            "site": token_info["site"],
            "expires_at": token_info["expires_at"],
        }

    def logout(self, token: str) -> bool:
        """登出（删除token）。"""
        if not token:
            return False
        result = delete_auth_token(token.strip())
        if result:
            emit_log(f"🔐 用户登出: token={token[:10]}...")
        return result

    def clean_expired_tokens(self) -> int:
        """清理过期token。"""
        count = delete_expired_tokens()
        if count > 0:
            emit_log(f"🔐 清理过期token: {count} 条")
        return count

    def update_user(self, user_id: int, password: str = None, site: str = None, expire_at: str = None, username: str = None, notes: str = None, site_name: str = None) -> dict:
        """更新用户信息。"""
        updates = {}
        if password:
            updates["password_hash"] = self._hash_password(password)
            updates["password"] = password
        if site is not None:
            updates["site"] = site
        if site_name is not None:
            updates["site_name"] = site_name
        if expire_at is not None:
            updates["expire_at"] = expire_at
        if username is not None:
            updates["username"] = username
        if notes is not None:
            updates["notes"] = notes
        
        if not updates:
            return {"success": False, "msg": "没有需要更新的内容"}
        
        success = update_auth_user(user_id, **updates)
        if success:
            return {"success": True, "msg": "更新成功"}
        else:
            return {"success": False, "msg": "更新失败，用户不存在"}

    def delete_user(self, user_id: int) -> dict:
        """删除用户。"""
        success = delete_auth_user(user_id)
        if success:
            emit_log(f"🔐 用户删除: id={user_id}")
            return {"success": True, "msg": "删除成功"}
        else:
            return {"success": False, "msg": "删除失败，用户不存在"}

    def list_users(self, page_num=None, page_size=None, site_name=None):
        """获取用户列表，支持分页和网点筛选。返回 (rows, total)。"""
        return list_auth_users(page_num=page_num, page_size=page_size, site_name=site_name)


# ------------------------------------------------------------------
# 单例
# ------------------------------------------------------------------
_auth_service: Optional[AuthService] = None
_auth_service_lock = threading.Lock()


def get_auth_service() -> AuthService:
    global _auth_service
    if _auth_service is None:
        with _auth_service_lock:
            if _auth_service is None:
                _auth_service = AuthService()
    return _auth_service