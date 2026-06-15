"""
扫码服务：单号校验 + 入库。

Usage:
    from services.scan_service import ScanService
    svc = ScanService()
    result = svc.scan("JT1234567890123")
"""

from __future__ import annotations

import re
from typing import Dict

from db import save_to_db
from services.event_bus import emit_log

# 极兔快递 / 拼多多规则：JT + 13位数字 = 14位
JT_PATTERN = re.compile(r"^JT\d{13}$")


def check_code_type(code: str) -> str:
    if JT_PATTERN.match(code):
        return "极兔快递"
    return "普通单号"


class ScanService:
    """扫码入库。"""

    def __init__(self):
        self.count: int = 0

    def scan(self, code: str) -> Dict:
        """
        接收扫码单号，校验并入库。

        返回: {"ok": bool, "code": str, "platform": str, "id": int|null, "msg": str}
        """
        code = (code or "").strip()
        if not code:
            return {"ok": False, "code": "", "platform": "", "id": None, "msg": "单号为空"}

        platform = check_code_type(code)
        if platform != "极兔快递":
            emit_log(f"❌ 注意: 仅支持极兔快递 → {code}")
            return {"ok": False, "code": code, "platform": platform, "id": None, "msg": "仅支持极兔快递单号"}

        record_id = save_to_db(code, platform)
        self.count += 1
        emit_log(f"✅ 扫描成功：{code} | {platform} | 已保存 (id={record_id})")
        return {
            "ok": True,
            "code": code,
            "platform": platform,
            "id": record_id,
            "msg": f"扫描成功 #{self.count}",
        }

    def get_count(self) -> int:
        return self.count


# 单例
_scan_service: ScanService | None = None


def get_scan_service() -> ScanService:
    global _scan_service
    if _scan_service is None:
        _scan_service = ScanService()
    return _scan_service