"""
极兔 wdgw 扫描记录分页查询接口封装。

请求对应 curl:
  POST https://wdgw.jtexpress.com.cn/ops/wdbutler/scanRecordQuery/listPage

鉴权：优先读环境变量 JT_WDGW_AUTH_TOKEN；未设置时本地调试可读 JT__TOKEN（勿将 token 写入代码或提交版本库）。
"""

from __future__ import annotations

import json
import os
import ssl
import urllib.error
import urllib.request
from typing import Any, Literal

from scan_record_process import (
    SCAN_TYPE_INBOUND,
    SCAN_TYPE_UNLOAD,
    print_inbound_unload_summary,
    print_summary_text,
    records_from_list_page,
    summarize_by_bill_no,
    summarize_inbound_vs_unload,
)

LIST_PAGE_URL = "https://wdgw.jtexpress.com.cn/ops/wdbutler/scanRecordQuery/listPage"


def _auth_token_from_env() -> str:
    """JT_WDGW_AUTH_TOKEN 优先；本地调试可用 JT__TOKEN。"""
    return '58211733fb89474e9092dc623129c06c'

DEFAULT_HEADERS = {
    "Accept": "application/json, text/plain, */*",
    "Content-Type": "application/json;charset=UTF-8",
    "lang": "zh_CN",
    "routeName": "scanQueryConstantlyNew",
    "Referer": "https://wd.jtexpress.com.cn/",
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/148.0.0.0 Safari/537.36"
    ),
    "Cache-Control": "max-age=2, must-revalidate",
}


def build_payload(
    *,
    bil_nos: list[str],
    start_dates: str,
    end_dates: str,
    current: int = 1,
    size: int = 100,
    sort_name: str = "scanDate",
    sort_order: str = "desc",
    query_terminal_dispatch_code: int = 0,
    query_sub: str = "",
    reach_address_code_list: list[Any] | None = None,
    send_sites: list[Any] | None = None,
    bill_type: int = 1,
    country_id: str = "1",
) -> dict[str, Any]:
    return {
        "current": current,
        "size": size,
        "startDates": start_dates,
        "endDates": end_dates,
        "sortName": sort_name,
        "sortOrder": sort_order,
        "bilNos": bil_nos,
        "queryTerminalDispatchCode": query_terminal_dispatch_code,
        "querySub": query_sub,
        "reachAddressCodeList": reach_address_code_list or [],
        "sendSites": send_sites or [],
        "billType": bill_type,
        "countryId": country_id,
    }


def list_page(
    auth_token: str | None = None,
    payload: dict[str, Any] | None = None,
    *,
    timeout: float = 30.0,
) -> dict[str, Any]:
    """
    调用 listPage 接口，返回解析后的 JSON 对象（dict）。

    :param auth_token: 请求头 authToken；未传时依次读 JT_WDGW_AUTH_TOKEN、JT__TOKEN
    :param payload: 请求体；为 None 时使用与示例 curl 等价的默认参数（仅作演示）
    """
    token = (auth_token or _auth_token_from_env()).strip()
    if not token:
        raise ValueError(
            "缺少 authToken：请传入 auth_token=...，或设置环境变量 "
            "JT_WDGW_AUTH_TOKEN（或本地调试用 JT__TOKEN）"
        )

    body = payload if payload is not None else build_payload(
        bil_nos=["JT5477181917110"],
        start_dates="2026-05-14 00:00:00",
        end_dates="2026-05-14 23:59:59",
    )

    data = json.dumps(body, ensure_ascii=False).encode("utf-8")
    headers = {**DEFAULT_HEADERS, "authToken": token}

    req = urllib.request.Request(
        LIST_PAGE_URL,
        data=data,
        headers=headers,
        method="POST",
    )
    ctx = ssl.create_default_context()
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as e:
        err_body = e.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"HTTP {e.code}: {err_body}") from e

    try:
        return json.loads(raw)
    except json.JSONDecodeError as e:
        raise RuntimeError(f"响应非 JSON：{raw[:500]}") from e


def _pages_from_data(data: dict[str, Any], page_size: int) -> int | None:
    """从分页字段推断总页数；无法推断时返回 None。"""
    p = data.get("pages")
    if isinstance(p, int) and p >= 1:
        return p
    total = data.get("total")
    if isinstance(total, int) and total >= 0 and page_size > 0:
        return max(1, (total + page_size - 1) // page_size)
    return None


def list_page_merge_all_records(
    auth_token: str | None = None,
    payload: dict[str, Any] | None = None,
    *,
    timeout: float = 30.0,
    max_pages: int = 500,
) -> list[dict[str, Any]]:
    """
    按 current 逐页请求并合并全部 records。

    listPage 有 size 上限、多 billNo 时单页条数有限；只打一页会导致大量单号
    在返回里「没有轨迹行」，从而误判。合并多页后再解析可避免该问题。
    """
    if payload is None:
        raise ValueError("payload 不能为空")

    page_size = max(1, int(payload.get("size") or 100))
    merged: list[dict[str, Any]] = []
    current = 1

    for _ in range(max_pages):
        page_payload = {**payload, "current": current, "size": page_size}
        resp = list_page(auth_token=auth_token, payload=page_payload, timeout=timeout)
        chunk = records_from_list_page(resp)
        merged.extend(chunk)

        data = resp.get("data") if isinstance(resp.get("data"), dict) else {}
        pages = _pages_from_data(data, page_size)

        if pages is not None and current >= pages:
            break
        if len(chunk) == 0:
            break
        if len(chunk) < page_size:
            break
        current += 1

    return merged


def list_page_and_summarize(
    auth_token: str | None = None,
    payload: dict[str, Any] | None = None,
    *,
    parse_mode: Literal["inbound_unload", "full"] = "inbound_unload",
    inbound_type: str = SCAN_TYPE_INBOUND,
    unload_type: str = SCAN_TYPE_UNLOAD,
    timeout: float = 30.0,
) -> dict[str, Any]:
    """
    先调用 list_page 拉取数据，再按 scan_record_process 规则解析汇总。

    :param parse_mode:
        - inbound_unload: 每单输出「最晚入仓」+「最早卸车」+ delta_sec（秒）
        - full: 全部 scanType 的时间线 / 间隔等
    """
    resp = list_page(auth_token=auth_token, payload=payload, timeout=timeout)
    if parse_mode == "inbound_unload":
        return summarize_inbound_vs_unload(
            resp, inbound_type=inbound_type, unload_type=unload_type
        )
    if parse_mode == "full":
        return summarize_by_bill_no(resp)
    raise ValueError(f"未知 parse_mode: {parse_mode!r}")


if __name__ == "__main__":
    import sys

    # 使用前请设置其一: $env:JT_WDGW_AUTH_TOKEN = "..."  或  $env:JT__TOKEN = "..."（本地调试）
    # --raw       只打印接口原始 JSON
    # --full      解析为「全类型」汇总
    # 默认        最晚入仓 + 最早卸车（简短摘要）
    # --json      与默认或 --full 搭配，输出结构化 JSON 而非控制台摘要
    argv = [a for a in sys.argv[1:] if a]
    raw = "--raw" in argv
    want_json = "--json" in argv
    full = "--full" in argv
    argv = [a for a in argv if a not in ("--raw", "--json", "--full")]

    if argv:
        raise SystemExit("未知参数：" + " ".join(argv))

    if raw:
        result = list_page()
        # print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        mode: Literal["inbound_unload", "full"] = "full" if full else "inbound_unload"
        summary = list_page_and_summarize(parse_mode=mode)
        if want_json:
            print(json.dumps(summary, ensure_ascii=False, indent=2))
        elif mode == "full":
            print_summary_text(summary)
        else:
            print_inbound_unload_summary(summary)
