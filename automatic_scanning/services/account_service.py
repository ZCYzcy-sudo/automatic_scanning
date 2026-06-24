"""
账号服务：揽收PC账号管理 / 登录 / 会话解析。

单例模式，服务启动时初始化一次，后续各模块通过 get_account_service() 复用。
"""

from __future__ import annotations

import datetime
import json
import threading
from typing import Any, Dict, Optional, Tuple

from db import (
    fetch_all_jms_pc_accounts,
    get_account_token,
    load_saved_account_credentials,
    update_jms_pc_cookie,
    upsert_account,
    upsert_account_jms_pc,
)
from lanshuo import LanshuoApi

from services.event_bus import emit_log

# Token 过期时间（小时）
TOKEN_EXPIRE_HOURS = 4


class AccountService:
    """揽收账号生命周期管理。"""

    def __init__(self) -> None:
        self.lanshuo_api = LanshuoApi()
        self.accounts: Dict[str, dict] = {}
        self._lock = threading.Lock()
        emit_log("🔧 AccountService 初始化完成")

    # ------------------------------------------------------------------
    # 初始化
    # ------------------------------------------------------------------
    def init(self) -> dict:
        """启动时调用：加载所有 PC 账号并尝试登录。"""
        emit_log("🔧 init() 被调用")
        with self._lock:
            # 不自动登录，等待客户端发送账号
            emit_log("🔧 初始化完成，等待客户端发送账号...")
        return self.accounts

    @property
    def all_accounts(self) -> dict:
        with self._lock:
            return dict(self.accounts)

    # ------------------------------------------------------------------
    # 揽收登录（从 main.py lanshou_login 抽离）
    # ------------------------------------------------------------------
    def _lanshou_login(self) -> dict:
        emit_log("🔧 _lanshou_login() 被调用")
        rows = fetch_all_jms_pc_accounts()
        emit_log(f"🔧 从数据库读取到 {len(rows)} 条账号")
        if not rows:
            msg = "注意! ! ! 没有添加揽收账号"
            emit_log(f"⚠️ {msg}")
            return {}

        accounts: Dict[str, dict] = {}
        ok_count = 0
        skipped = 0
        for site, account, password, cookie_raw, flag, weight in rows:
            site = (site or "").strip()
            account = (account or "").strip()
            password = password or ""

            # 安全过滤：跳过测试账号，不尝试登录
            if self._is_test_account(account):
                emit_log(f"🚫 数据库中的测试账号被跳过：{site} / {account}")
                skipped += 1
                continue

            emit_log(f"🔧 处理账号: site={site!r}, account={account!r}")
            session = self._parse_lanshou_session(cookie_raw)

            if session is None and account and password:
                success, result = self.lanshuo_api.login_pc(account, password)
                if success:
                    session = result
                    cookie_json = json.dumps(session, ensure_ascii=False)
                    if update_jms_pc_cookie(site, account, cookie_json):
                        emit_log(f"✅ 揽收登录成功并已缓存：{site} / {account}")
                    else:
                        emit_log(f"✅ 揽收登录成功：{site} / {account}（未写入 cookie 列）")
                    # 同步更新 account 表的 token
                    jms_token = session.get("token", "")
                    if jms_token and site:
                        try:
                            upsert_account(site, jms_token)
                            emit_log(f"✅ 已同步 account.token：{site}")
                        except Exception as e:
                            emit_log(f"⚠️ 同步 account.token 失败：{e}")
                    ok_count += 1
                else:
                    emit_log(f"❌ 揽收登录失败：{site} / {account} | {result}")
            elif session is not None:
                ok_count += 1

            accounts[site] = {
                "account": account,
                "password": password,
                "session": session,
                "flag": flag,
                "weight": weight,
            }

        emit_log(f"▶ 揽收账号加载完成：共 {len(rows)} 条，跳过测试账号 {skipped} 条，有效 session {ok_count} 条")
        return accounts

    @staticmethod
    def _parse_lanshou_session(cookie_raw: str) -> Optional[dict]:
        if not cookie_raw or not str(cookie_raw).strip():
            return None
        try:
            data = json.loads(cookie_raw)
            if isinstance(data, dict) and data.get("token"):
                return data
        except (json.JSONDecodeError, TypeError):
            pass
        return None

    @staticmethod
    def _is_token_expired(session: dict) -> bool:
        """检查 JMS token 是否过期（超过 TOKEN_EXPIRE_HOURS 小时）"""
        if not session or not session.get("login_time"):
            return True

        try:
            login_time = datetime.datetime.strptime(
                session["login_time"], "%Y-%m-%d %H:%M:%S"
            )
            elapsed = datetime.datetime.now() - login_time
            return elapsed.total_seconds() > TOKEN_EXPIRE_HOURS * 3600
        except (ValueError, TypeError):
            return True

    def ensure_valid_session(self, site: str, entry: dict) -> dict:
        """确保 session 有效，如果过期则自动刷新"""
        if not entry or not entry.get("session"):
            return entry

        session = entry["session"]

        # 检查 token 是否过期
        if self._is_token_expired(session):
            account = entry.get("account", "")
            password = entry.get("password", "")

            if not account or not password:
                emit_log(f"⚠️ {site} token 已过期，但无账号密码，无法自动刷新")
                return entry

            emit_log(f"🔄 {site} token 已过期（登录时间: {session.get('login_time')}），自动刷新中...")
            new_session = self._login_single(site, account, password)

            if new_session:
                emit_log(f"✅ {site} token 刷新成功")
                entry["session"] = new_session
            else:
                emit_log(f"❌ {site} token 刷新失败，继续使用旧 token")

        return entry

    # ------------------------------------------------------------------
    # 账号解析（从 main.py _resolve_lanshou_entry 抽离）
    # ------------------------------------------------------------------
    def resolve_entry(self, site_hint: str = "") -> Tuple[Optional[str], Optional[dict]]:
        """按揽收网点 / flag=1 选择可用揽收账号，并自动检查 token 过期"""
        with self._lock:
            accts = dict(self.accounts)
        hint = (site_hint or "").strip()

        # 精确匹配
        if hint and hint in accts and accts[hint].get("session"):
            entry = self.ensure_valid_session(hint, accts[hint])
            with self._lock:
                self.accounts[hint] = entry
            return hint, entry

        # 模糊匹配
        if hint:
            for site, entry in accts.items():
                if entry.get("session") and (hint in site or site in hint):
                    entry = self.ensure_valid_session(site, entry)
                    with self._lock:
                        self.accounts[site] = entry
                    return site, entry

        # 默认匹配（flag=1）
        for site, entry in accts.items():
            if entry.get("flag") == 1 and entry.get("session"):
                entry = self.ensure_valid_session(site, entry)
                with self._lock:
                    self.accounts[site] = entry
                return site, entry

        # 任意可用账号
        for site, entry in accts.items():
            if entry.get("session"):
                entry = self.ensure_valid_session(site, entry)
                with self._lock:
                    self.accounts[site] = entry
                return site, entry

        return None, None

    def get_lanshuo_api(self) -> LanshuoApi:
        return self.lanshuo_api

    # ------------------------------------------------------------------
    # 单账号登录（不触发全量重登）
    # ------------------------------------------------------------------
    def _login_single(self, site: str, account: str, password: str) -> Optional[dict]:
        """登录单个揽收账号，仅更新 self.accounts[site]，不动其他账号。"""
        site = (site or "").strip()
        account = (account or "").strip()
        password = password or ""
        emit_log(f"🔧 _login_single() 被调用: site={site!r}, account={account!r}")

        if not account or not password:
            emit_log(f"🔧 账号或密码为空，跳过登录")
            return None

        # 安全过滤：排除明显的测试账号
        if self._is_test_account(account):
            emit_log(f"🚫 测试账号被过滤（不尝试登录）：{site} / {account}")
            return None

        success, result = self.lanshuo_api.login_pc(account, password)
        if success:
            cookie_json = json.dumps(result, ensure_ascii=False)
            update_jms_pc_cookie(site, account, cookie_json)
            # 不再同步 account.token，token 由前端回传
            emit_log(f"✅ 揽收登录成功并已缓存：{site} / {account}")
            session = result
        else:
            emit_log(f"❌ 揽收登录失败：{site} / {account} | {result}")
            session = None

        with self._lock:
            existing = self.accounts.get(site, {})
            self.accounts[site] = {
                "account": account,
                "password": password,
                "session": session,
                "flag": existing.get("flag", 0),
                "weight": existing.get("weight", 0),
            }
        return session

    @staticmethod
    def _is_test_account(account: str) -> bool:
        """判断是否为测试账号（返回 True 表示需要被过滤）。"""
        a = (account or "").strip().lower()
        if not a:
            return True
        # 常见测试账号 / 占位字符 / 明显的占位符
        test_patterns = ["test", "demo", "sample", "??????", "123456"]
        if any(p in a for p in test_patterns):
            return True
        # 纯数字且长度 <= 4（太像占位符了）
        if a.isdigit() and len(a) <= 4:
            return True
        return False

    # ------------------------------------------------------------------
    # 账号 CRUD
    # ------------------------------------------------------------------
    def save_account(self, site: str, jms_account: str, jms_password: str, token: str) -> str:
        """保存主账号配置。返回结果说明字符串。"""
        emit_log(f"🔧 save_account() 被调用: site={site!r}, jms_account={jms_account!r}")
        parts: list[str] = []

        if jms_account and jms_password:
            try:
                upsert_account_jms_pc(site, jms_account, jms_password, flag=1)
                parts.append(f"JMS账号已保存")
            except Exception as e:
                parts.append(f"JMS保存失败:{e}")
        else:
            parts.append("JMS账号或密码为空")

        if token:
            try:
                upsert_account(site, token)
                parts.append("token已保存")
            except Exception as e:
                parts.append(f"token保存失败:{e}")
        else:
            parts.append("token为空")

        result = f"{site}: " + " | ".join(parts)
        emit_log(f"✅ {result}")

        # 仅登录当前保存的账号，不再全量重登
        if jms_account and jms_password:
            self._login_single(site, jms_account, jms_password)

        return result

    def save_sub_account(self, site: str, jms_account: str, jms_password: str) -> str:
        """新增集散下网点账号。返回结果说明字符串。"""
        try:
            upsert_account_jms_pc(site, jms_account, jms_password)
            emit_log(f"✅ {site!r} 已存入数据库")

            # 仅登录当前保存的账号，不再全量重登
            self._login_single(site, jms_account, jms_password)

            return f"新增网点账号成功: {site}"
        except Exception as e:
            msg = f"新增网点账号保存失败：{e}"
            emit_log(f"❌ {msg}")
            return msg

    def get_default_site_config(self) -> Dict[str, str]:
        """获取已保存的默认站点配置。"""
        try:
            creds = load_saved_account_credentials()
        except Exception:
            creds = {"site": "", "jms_account": "", "jms_password": "", "token": ""}
        return creds

    def get_default_token(self) -> str:
        site = self.get_default_site_config().get("site", "")
        return get_account_token(site) or ""


# ------------------------------------------------------------------
# 单例
# ------------------------------------------------------------------
_account_service: Optional[AccountService] = None
_account_service_lock = threading.Lock()


def get_account_service() -> AccountService:
    global _account_service
    if _account_service is None:
        with _account_service_lock:
            if _account_service is None:
                _account_service = AccountService()
    return _account_service