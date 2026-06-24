"""
运单异常处理：不在打印列表时 → 查轨迹拦截 → 拦截扫描 → 补揽收。
"""

from __future__ import annotations

from typing import Tuple

from api import RebackApi, parse_pod_tracking_flags
from db import mark_record_print_failed
from services.event_bus import emit_log
from services.account_service import get_account_service


def handle_waybill_not_in_list(api: RebackApi, code: str) -> None:
    """
    列表未找到运单：查轨迹拦截/入仓标识。
    无拦截则跳过；有拦截则执行拦截扫描(lj_scan)，且无入仓时补揽收(jsmls)。
    """
    tracking_resp = api.fetch_pod_tracking_keyword_list(keyword_list=[code])
    flags = parse_pod_tracking_flags(tracking_resp)

    if not flags.get("ok"):
        error_detail = tracking_resp.get("_error") or tracking_resp.get("detail") or "接口返回为空"
        memo = f"列表中未找到该运单 | 轨迹查询失败:{error_detail}"
        mark_record_print_failed(code, memo)
        emit_log(f"❌ {code} 轨迹查询失败：{error_detail}，跳过")
        return

    if not flags.get("has_intercept"):
        memo = "列表中未找到该运单 | 轨迹无拦截"
        mark_record_print_failed(code, memo)
        emit_log(f"⏭ {code} 不在打印列表 | 无拦截，跳过")
        return

    pick_network = api.fetch_pick_network_name(code)
    memo_parts = ["列表中未找到该运单", "轨迹含拦截"]
    if pick_network:
        memo_parts.append(f"揽收网点:{pick_network}")

    # 有拦截记录 → 执行拦截扫描
    acct_svc = get_account_service()
    site_name, entry = acct_svc.resolve_entry(pick_network)
    if entry and entry.get("session"):
        token = (entry["session"].get("token") or "")
        lanshuo_api = acct_svc.get_lanshuo_api()
        lanshuo_api.set_jms_token(token)
        lj_result = lanshuo_api.lj_scan(code, entry["session"])
        memo_parts.append(f"拦截扫描:{lj_result}")
        tag = "✅" if "拦截件" in lj_result else "⚠️"
        emit_log(f"{tag} {code} 拦截扫描：{lj_result}")
    else:
        memo_parts.append("拦截扫描:无可用账号")
        emit_log(f"⚠️ {code} 拦截扫描：无可用揽收账号")

    if flags.get("has_inbound"):
        memo_parts.append("已有入仓扫描")
        emit_log(f"⏳ {code} 拦截+入仓 | 网点:{pick_network or '未知'}")
    else:
        memo_parts.append("无入仓扫描")
        ok, detail = _try_intercept_lanshou(code, pick_network)
        memo_parts.append(detail)
        if ok:
            emit_log(f"✅ {code} 拦截无入仓，补揽收成功 | {detail}")
        else:
            emit_log(f"⚠️ {code} 拦截无入仓，补揽收未成功 | {detail}")

    mark_record_print_failed(code, " | ".join(memo_parts))


def _try_intercept_lanshou(code: str, site_hint: str = "") -> Tuple[bool, str]:
    """拦截件且无入仓时补揽收；返回 (是否成功, 说明)。"""
    acct_svc = get_account_service()
    site_name, entry = acct_svc.resolve_entry(site_hint)
    if not site_name or not entry or not entry.get("session"):
        return False, "无可用揽收账号"

    weight = entry.get("weight")
    if weight is None or weight == "":
        weight = 0.01

    order_lst = [(code, weight, "", site_name)]
    try:
        ok = acct_svc.get_lanshuo_api().jsmls(entry["session"], order_lst)
    except Exception as e:
        return False, f"补揽收异常:{e}"

    if ok:
        return True, f"已补揽收({site_name})"
    return False, f"补揽收失败({site_name})"