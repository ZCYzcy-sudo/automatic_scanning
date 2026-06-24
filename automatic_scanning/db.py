import datetime
import sqlite3
import threading
from contextlib import contextmanager
from typing import Iterator

DB_NAME = "scan_data.db"
SCAN_TIME_FMT = "%Y-%m-%d %H:%M:%S"
# 未打印超过该秒数则标记为「打印失败」，不再重试
PRINT_TIMEOUT_SECONDS = 5 * 60

# 打印状态常量
PRINT_STATUS_UNPRINTED = '未打印'
PRINT_STATUS_PRINTED = '已打印'
PRINT_STATUS_FAILED = '打印失败'

# 主线程扫描 + 后台打印轮询会并发访问 SQLite，统一加锁
_db_lock = threading.Lock()


@contextmanager
def _locked_db() -> Iterator[sqlite3.Connection]:
    """线程安全：同一时刻仅一个线程读写数据库。"""
    with _db_lock:
        conn = sqlite3.connect(DB_NAME)
        try:
            yield conn
        finally:
            conn.close()


def init_db():
    with _locked_db() as conn:
        c = conn.cursor()
        c.execute(
            """
            CREATE TABLE IF NOT EXISTS scan_records (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                code TEXT UNIQUE,
                scan_time TEXT,
                platform TEXT DEFAULT '未知',
                memo TEXT DEFAULT '',
                print TEXT DEFAULT '未打印'
            )
            """
        )
        c.execute(
            """
            CREATE TABLE IF NOT EXISTS account (
                site TEXT PRIMARY KEY,
                token TEXT
            )
            """
        )
        c.execute(
            """
            CREATE TABLE IF NOT EXISTS account_jms_pc (
                site TEXT NOT NULL,
                account TEXT NOT NULL,
                password TEXT,
                cookie TEXT,
                flag INTEGER DEFAULT 0,
                weight INTEGER DEFAULT 0,
                PRIMARY KEY (site, account)
            )
            """
        )
        c.execute(
            """
            CREATE TABLE IF NOT EXISTS auth_users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                password TEXT DEFAULT '',
                site TEXT,
                site_name TEXT DEFAULT '',
                notes TEXT DEFAULT '',
                expire_at TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                FOREIGN KEY (site) REFERENCES account(site)
            )
            """
        )
        c.execute(
            """
            CREATE TABLE IF NOT EXISTS auth_tokens (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                token TEXT UNIQUE NOT NULL,
                user_id INTEGER NOT NULL,
                expires_at TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES auth_users(id)
            )
            """
        )
        # 兼容旧库
        for col, defn in [("notes", "TEXT DEFAULT ''"), ("password", "TEXT DEFAULT ''"), ("site_name", "TEXT DEFAULT ''")]:
            try:
                c.execute(f"ALTER TABLE auth_users ADD COLUMN {col} {defn}")
            except sqlite3.OperationalError:
                pass
        conn.commit()


def upsert_account(site, token):
    with _locked_db() as conn:
        c = conn.cursor()
        c.execute(
            "INSERT OR REPLACE INTO account (site, token) VALUES (?, ?)",
            (site, token),
        )
        conn.commit()
        return True


def upsert_account_jms_pc(site, account, password, cookie="", flag=0, weight=0.01):
    with _locked_db() as conn:
        c = conn.cursor()
        c.execute(
            """INSERT OR REPLACE INTO account_jms_pc
               (site, account, password, cookie, flag, weight) VALUES (?, ?, ?, ?, ?, ?)""",
            (site, account, password, cookie or "", flag, weight),
        )
        conn.commit()
        return True


def save_to_db(code, platform="自动识别"):
    """返回插入的 id（INSERT OR IGNORE 时若冲突返回已存在 id）；失败返回 None。"""
    try:
        with _locked_db() as conn:
            c = conn.cursor()
            now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            c.execute(
                "INSERT OR IGNORE INTO scan_records (code, scan_time, platform, print) VALUES (?, ?, ?, ?)",
                (code, now, platform, PRINT_STATUS_UNPRINTED),
            )
            conn.commit()
            if c.lastrowid:
                return c.lastrowid
            # 已存在 → 查 id
            c.execute("SELECT id FROM scan_records WHERE code = ?", (code,))
            row = c.fetchone()
            return row[0] if row else None
    except Exception as e:
        print(e)
        return None


def fetch_unprinted_records(limit=50):
    """查询 print 为「未打印」的记录，按扫描时间升序。"""
    with _locked_db() as conn:
        c = conn.cursor()
        c.execute(
            """
            SELECT id, code, scan_time, platform, memo
            FROM scan_records
            WHERE print = ?
            ORDER BY scan_time ASC
            LIMIT ?
            """,
            (PRINT_STATUS_UNPRINTED, limit),
        )
        rows = c.fetchall()
        return [
            {
                "id": row[0],
                "code": row[1],
                "scan_time": row[2],
                "platform": row[3],
                "memo": row[4],
            }
            for row in rows
        ]


def fetch_all_records(limit=500):
    """查询全部扫描记录，按扫描时间降序。"""
    with _locked_db() as conn:
        c = conn.cursor()
        c.execute(
            """
            SELECT id, code, scan_time, platform, memo, print
            FROM scan_records
            ORDER BY scan_time DESC
            LIMIT ?
            """,
            (limit,),
        )
        rows = c.fetchall()
        return [
            {
                "id": row[0],
                "code": row[1],
                "scan_time": row[2],
                "platform": row[3],
                "memo": row[4],
                "print": row[5],
            }
            for row in rows
        ]


def mark_record_printed(code, memo=None):
    """将未打印单号标记为已打印；可选更新 memo。仅更新 print=PRINT_STATUS_UNPRINTED 的记录。"""
    with _locked_db() as conn:
        c = conn.cursor()
        if memo is not None:
            c.execute(
                """
                UPDATE scan_records
                SET print = ?, memo = ?
                WHERE code = ? AND print = ?
                """,
                (PRINT_STATUS_PRINTED, memo, code, PRINT_STATUS_UNPRINTED),
            )
        else:
            c.execute(
                """
                UPDATE scan_records
                SET print = ?
                WHERE code = ? AND print = ?
                """,
                (PRINT_STATUS_PRINTED, code, PRINT_STATUS_UNPRINTED),
            )
        conn.commit()
        return c.rowcount > 0


def parse_scan_time(value):
    """解析 scan_records.scan_time 字符串。"""
    if not value or not isinstance(value, str):
        return None
    text = value.strip()
    if not text:
        return None
    try:
        return datetime.datetime.strptime(text, SCAN_TIME_FMT)
    except ValueError:
        return None


def is_unprinted_timeout(scan_time, timeout_seconds=PRINT_TIMEOUT_SECONDS):
    """扫描时间距今是否已超过 timeout_seconds（默认 5 分钟）。"""
    scanned_at = parse_scan_time(scan_time)
    if scanned_at is None:
        return False
    elapsed = (datetime.datetime.now() - scanned_at).total_seconds()
    return elapsed >= timeout_seconds


def mark_record_print_timeout(code, reason=None):
    """超过时限仍未打印：标记为「打印失败」，不再参与轮询。"""
    memo = reason or f"超过{PRINT_TIMEOUT_SECONDS // 60}分钟仍未打印"
    with _locked_db() as conn:
        c = conn.cursor()
        c.execute(
            """
            UPDATE scan_records
            SET print = ?, memo = ?
            WHERE code = ? AND print = ?
            """,
            (PRINT_STATUS_FAILED, str(memo)[:500], code, PRINT_STATUS_UNPRINTED),
        )
        conn.commit()
        return c.rowcount > 0


def mark_record_print_failed(code, reason):
    """打印失败时写入 memo，保持未打印以便下次重试（未超时）。"""
    with _locked_db() as conn:
        c = conn.cursor()
        c.execute(
            "UPDATE scan_records SET memo = ? WHERE code = ? AND print = ?",
            (str(reason)[:500], code, PRINT_STATUS_UNPRINTED),
        )
        conn.commit()
        return c.rowcount > 0


def get_account_token(site):
    """按网点名称读取兔 WIN token。"""
    if not site:
        return None
    with _locked_db() as conn:
        c = conn.cursor()
        c.execute("SELECT token FROM account WHERE site = ?", (site.strip(),))
        row = c.fetchone()
        return row[0] if row else None


def fetch_all_jms_pc_accounts():
    """读取全部揽收/JMS PC 账号（account_jms_pc）。"""
    with _locked_db() as conn:
        c = conn.cursor()
        c.execute(
            """
            SELECT site, account, password, cookie, flag, weight
            FROM account_jms_pc
            ORDER BY site, account
            """
        )
        return c.fetchall()


def update_jms_pc_cookie(site: str, account: str, cookie_json: str) -> bool:
    """更新指定网点账号的登录 session（JSON 字符串）。"""
    with _locked_db() as conn:
        c = conn.cursor()
        c.execute(
            "UPDATE account_jms_pc SET cookie = ? WHERE site = ? AND account = ?",
            (cookie_json, site.strip(), account.strip()),
        )
        conn.commit()
        return c.rowcount > 0


def load_saved_account_credentials():
    """
    读取已保存的默认账号，用于启动时回填界面。
    优先 account_jms_pc 中 flag=1 的记录，否则取第一条 JMS 记录；
    token 按网点名称从 account 表匹配，若无网点则取 account 表第一条。
    """
    with _locked_db() as conn:
        c = conn.cursor()
        c.execute(
            """
            SELECT site, account, password FROM account_jms_pc
            WHERE flag = 1
            ORDER BY site, account
            LIMIT 1
            """
        )
        jms_row = c.fetchone()
        if not jms_row:
            c.execute(
                """
                SELECT site, account, password FROM account_jms_pc
                ORDER BY site, account
                LIMIT 1
                """
            )
            jms_row = c.fetchone()

        site = ""
        jms_account = ""
        jms_password = ""
        if jms_row:
            site = (jms_row[0] or "").strip()
            jms_account = (jms_row[1] or "").strip()
            jms_password = (jms_row[2] or "").strip()

        token = ""
        if site:
            c.execute("SELECT token FROM account WHERE site = ?", (site,))
            tok_row = c.fetchone()
            if tok_row and tok_row[0]:
                token = str(tok_row[0]).strip()

        if not site and not token:
            c.execute(
                "SELECT site, token FROM account ORDER BY site LIMIT 1"
            )
            acc_row = c.fetchone()
            if acc_row:
                site = (acc_row[0] or "").strip()
                token = (acc_row[1] or "").strip() if acc_row[1] else ""

        return {
            "site": site,
            "token": token,
            "jms_account": jms_account,
            "jms_password": jms_password,
        }


# ======================================================================
# 认证相关数据库操作
# ======================================================================

def create_auth_user(username: str, password_hash: str, site: str = None, expire_at: str = None, notes: str = None, password: str = None, site_name: str = None) -> bool:
    """创建认证用户。"""
    now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with _locked_db() as conn:
        c = conn.cursor()
        try:
            c.execute(
                """
                INSERT INTO auth_users (username, password_hash, password, site, site_name, notes, expire_at, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (username, password_hash, password or "", site, site_name or "", notes or "", expire_at, now, now),
            )
            conn.commit()
            return True
        except sqlite3.IntegrityError:
            return False


def get_auth_user_by_username(username: str):
    """根据用户名获取用户信息。"""
    with _locked_db() as conn:
        c = conn.cursor()
        c.execute(
            "SELECT id, username, password_hash, site, notes, expire_at FROM auth_users WHERE username = ?",
            (username,),
        )
        row = c.fetchone()
        if row:
            return {
                "id": row[0],
                "username": row[1],
                "password_hash": row[2],
                "site": row[3],
                "notes": row[4],
                "expire_at": row[5],
            }
        return None


def update_auth_user(user_id: int, password_hash: str = None, password: str = None, site: str = None, site_name: str = None, expire_at: str = None, username: str = None, notes: str = None) -> bool:
    """更新用户信息。"""
    now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with _locked_db() as conn:
        c = conn.cursor()
        updates = []
        params = []
        
        if password_hash:
            updates.append("password_hash = ?")
            params.append(password_hash)
        if password is not None:
            updates.append("password = ?")
            params.append(password)
        if site is not None:
            updates.append("site = ?")
            params.append(site)
        if site_name is not None:
            updates.append("site_name = ?")
            params.append(site_name)
        if expire_at is not None:
            updates.append("expire_at = ?")
            params.append(expire_at)
        if username is not None:
            updates.append("username = ?")
            params.append(username)
        if notes is not None:
            updates.append("notes = ?")
            params.append(notes)
        updates.append("updated_at = ?")
        params.append(now)
        params.append(user_id)
        
        if not updates:
            return False
        
        c.execute(
            f"UPDATE auth_users SET {', '.join(updates)} WHERE id = ?",
            params,
        )
        conn.commit()
        return c.rowcount > 0


def delete_auth_user(user_id: int) -> bool:
    """删除用户。"""
    with _locked_db() as conn:
        c = conn.cursor()
        c.execute("DELETE FROM auth_users WHERE id = ?", (user_id,))
        conn.commit()
        return c.rowcount > 0


def save_auth_token(token: str, user_id: int, expires_at: str) -> bool:
    """保存认证token。"""
    now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with _locked_db() as conn:
        c = conn.cursor()
        try:
            c.execute(
                """
                INSERT INTO auth_tokens (token, user_id, expires_at, created_at)
                VALUES (?, ?, ?, ?)
                """,
                (token, user_id, expires_at, now),
            )
            conn.commit()
            return True
        except sqlite3.IntegrityError:
            return False


def get_auth_token(token: str):
    """根据token获取token信息。"""
    with _locked_db() as conn:
        c = conn.cursor()
        c.execute(
            """
            SELECT t.token, t.user_id, t.expires_at, t.created_at,
                   u.username, u.site, u.expire_at as user_expire_at
            FROM auth_tokens t
            JOIN auth_users u ON t.user_id = u.id
            WHERE t.token = ?
            """,
            (token,),
        )
        row = c.fetchone()
        if row:
            return {
                "token": row[0],
                "user_id": row[1],
                "expires_at": row[2],
                "created_at": row[3],
                "username": row[4],
                "site": row[5],
                "user_expire_at": row[6],
            }
        return None


def delete_auth_token(token: str) -> bool:
    """删除token。"""
    with _locked_db() as conn:
        c = conn.cursor()
        c.execute("DELETE FROM auth_tokens WHERE token = ?", (token,))
        conn.commit()
        return c.rowcount > 0


def delete_auth_tokens_by_user(user_id: int) -> int:
    """删除用户的所有token，返回删除数量。"""
    with _locked_db() as conn:
        c = conn.cursor()
        c.execute("DELETE FROM auth_tokens WHERE user_id = ?", (user_id,))
        conn.commit()
        return c.rowcount


def delete_expired_tokens() -> int:
    """删除过期的token，返回删除数量。"""
    now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with _locked_db() as conn:
        c = conn.cursor()
        c.execute("DELETE FROM auth_tokens WHERE expires_at < ?", (now,))
        conn.commit()
        return c.rowcount


def list_auth_users(page_num=None, page_size=None, site_name=None):
    """获取认证用户列表，支持分页和网点筛选。返回 (rows, total)。"""
    with _locked_db() as conn:
        c = conn.cursor()

        where_clause = ""
        params: list = []
        if site_name:
            where_clause = "WHERE site_name LIKE ?"
            params.append(f"%{site_name}%")

        # 总数
        c.execute(f"SELECT COUNT(*) FROM auth_users {where_clause}", params)
        total = c.fetchone()[0]

        # 分页查询
        if page_num is not None and page_size is not None:
            offset = (page_num - 1) * page_size
            c.execute(
                f"""SELECT id, username, password, site_name, notes, expire_at, created_at, updated_at
                FROM auth_users {where_clause}
                ORDER BY created_at DESC
                LIMIT ? OFFSET ?""",
                params + [page_size, offset],
            )
        else:
            c.execute(
                f"""SELECT id, username, password, site_name, notes, expire_at, created_at, updated_at
                FROM auth_users {where_clause}
                ORDER BY created_at DESC""",
                params,
            )

        rows = c.fetchall()
        result = [
            {
                "id": row[0],
                "username": row[1],
                "password": row[2],
                "site_name": row[3],
                "notes": row[4],
                "expire_at": row[5],
                "created_at": row[6],
                "updated_at": row[7],
            }
            for row in rows
        ]
        return result, total
