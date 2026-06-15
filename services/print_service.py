"""
打印轮询服务：每 10 秒查未打印单号 → 校验打印列表 → 拉面单 → 热敏打印。

独立后台线程，不依赖 GUI。
"""

from __future__ import annotations

import threading
from typing import Optional

from api import RebackApi, parse_pod_tracking_flags
from db import (
    fetch_unprinted_records,
    get_account_token,
    is_unprinted_timeout,
    mark_record_print_failed,
    mark_record_printed,
    mark_record_print_timeout,
)
from reback_transfer_process import find_print_item_for_code, waybill_exists_in_list_page
from webskt import WebSkt, CONFIG as WEBSKT_CONFIG
from services.event_bus import emit_log
from services.waybill_handler import handle_waybill_not_in_list


class PrintPoller:
    """10 秒间隔轮询未打印单号并处理。"""

    def __init__(self, interval: float = 10.0) -> None:
        self.interval = interval
        self.running = False
        self._timer: Optional[threading.Timer] = None
        self._busy = False

    def start(self) -> None:
        if self.running:
            return
        self.running = True
        emit_log("▶ 已启动未打印面单轮询（每 10 秒）")
        self._schedule()

    def stop(self) -> None:
        self.running = False
        if self._timer:
            self._timer.cancel()
            self._timer = None
        emit_log("⏸ 已停止打印轮询")

    def _schedule(self) -> None:
        if not self.running:
            return
        self._timer = threading.Timer(self.interval, self._on_tick)
        self._timer.daemon = True
        self._timer.start()

    def _on_tick(self) -> None:
        if not self._busy:
            t = threading.Thread(target=self._process_unprinted_records, daemon=True)
            t.start()
        self._schedule()

    def _process_unprinted_records(self) -> None:
        self._busy = True
        try:
            records = fetch_unprinted_records()
            if not records:
                return

            emit_log(f"🖨 待打印 {len(records)} 单，开始处理…")

            site = self._get_default_site()
            token = get_account_token(site)
            if not token:
                token = WEBSKT_CONFIG.get("authToken", "")
            if not token or not token.strip():
                emit_log("❌ Token 为空，无法请求面单接口，请先录入兔WIN authToken")
                return

            api = RebackApi(auth_token=token, print_api=WEBSKT_CONFIG.get("print_api"))
            webskt = WebSkt(WEBSKT_CONFIG)

            for row in records:
                code = (row.get("code") or "").strip()
                if not code:
                    continue

                if is_unprinted_timeout(row.get("scan_time")):
                    if mark_record_print_timeout(code):
                        emit_log(f"❌ 打印失败（超时）：{code} | 扫描后超过5分钟仍未打印")
                    continue

                try:
                    list_resp = api.fetch_reback_print_list_page(waybill_ids=[code])
                    if isinstance(list_resp, dict) and list_resp.get("_error") == "auth_failed":
                        emit_log(f"❌ Token 认证失败（HTTP {list_resp.get('status_code')}），停止本轮轮询")
                        return
                    if isinstance(list_resp, dict) and list_resp.get("_error"):
                        raise ValueError(f"打印列表接口错误 [{list_resp.get('_error')}]: {str(list_resp.get('detail', ''))[:200]}")
                    if not list_resp:
                        raise ValueError("打印列表接口返回为空")
                    if not waybill_exists_in_list_page(list_resp, code):
                        handle_waybill_not_in_list(api, code)
                        continue

                    resp = api.fetch_reback_print_waybill(waybill_id=code)
                    if not resp:
                        raise ValueError("面单打印接口返回为空")
                    if isinstance(resp, dict) and resp.get("_error") == "auth_failed":
                        emit_log(f"❌ 面单接口认证失败 (HTTP {resp.get('status_code')})，停止本轮轮询")
                        return
                    if isinstance(resp, dict) and resp.get("_error"):
                        raise ValueError(f"面单接口错误 [{resp.get('_error')}]: {str(resp.get('detail', ''))[:200]}")

                    item = find_print_item_for_code(resp, code)
                    if not item:
                        raise ValueError("面单数据中未解析到该运单")

                    print_data = item.get("print_data") or {}
                    webskt.config["two_code_barcode"] = code
                    webskt.auto_print_with_data(code, print_data)
                    memo = (
                        f"申请:{print_data.get('cz_date', '')} "
                        f"客户:{print_data.get('kh_name', '')}"
                    ).strip()
                    if not mark_record_printed(code, memo=memo[:500] if memo else None):
                        raise ValueError("打印已完成，但数据库未更新为已打印")

                    emit_log(
                        f"✅ 已打印：{code} | 收件:{print_data.get('sjr_name', '')} "
                        f"| 寄件:{print_data.get('jjr_name', '')} | 状态:未打印→已打印"
                    )
                except Exception as e:
                    mark_record_print_failed(code, str(e))
                    emit_log(f"❌ 打印失败 {code}：{e}")
        except Exception as e:
            emit_log(f"❌ 未打印轮询异常：{e}")
        finally:
            self._busy = False

    @staticmethod
    def _get_default_site() -> str:
        try:
            from db import load_saved_account_credentials
            return load_saved_account_credentials().get("site", "")
        except Exception:
            return ""

    @property
    def is_busy(self) -> bool:
        return self._busy


# 单例
_print_poller: Optional[PrintPoller] = None
_poller_lock = threading.Lock()


def get_print_poller() -> PrintPoller:
    global _print_poller
    if _print_poller is None:
        with _poller_lock:
            if _print_poller is None:
                _print_poller = PrintPoller()
    return _print_poller