"""
处理 listPage 返回的扫描记录：按 billNo 分组，对比同一单号下各 scanType 的 scanDate。

另提供「最晚入仓扫描 vs 最早卸车扫描」精简对比（见 summarize_inbound_vs_unload）。
"""

from __future__ import annotations

import json
from collections import defaultdict
from datetime import datetime
from typing import Any, Iterable

SCAN_DATE_FMT = "%Y-%m-%d %H:%M:%S"

# 仅对比这两种 scanType（名称须与接口返回完全一致）
SCAN_TYPE_INBOUND = "入仓扫描"
SCAN_TYPE_UNLOAD = "卸车扫描"


def records_from_list_page(resp: dict[str, Any]) -> list[dict[str, Any]]:
    """从接口整包 JSON 中取出 records；失败时抛出 ValueError。"""
    if not resp.get("success") and resp.get("code") != 1:
        raise ValueError(f"接口未成功: code={resp.get('code')!r} msg={resp.get('msg')!r}")
    data = resp.get("data")
    if not isinstance(data, dict):
        raise ValueError("响应缺少 data 对象")
    recs = data.get("records")
    if not isinstance(recs, list):
        raise ValueError("data.records 不是列表")
    return [x for x in recs if isinstance(x, dict)]


def parse_scan_date(value: Any) -> datetime | None:
    if value is None:
        return None
    if not isinstance(value, str):
        return None
    s = value.strip()
    if not s:
        return None
    try:
        return datetime.strptime(s, SCAN_DATE_FMT)
    except ValueError:
        return None


def filter_records_by_scan_types(
    records: Iterable[dict[str, Any]],
    scan_types: Iterable[str],
) -> list[dict[str, Any]]:
    """只保留 scanType 在给定集合内的记录（字符串完全匹配）。"""
    allowed = {str(x) for x in scan_types}
    out: list[dict[str, Any]] = []
    for r in records:
        st = r.get("scanType")
        if st is None:
            continue
        if str(st) in allowed:
            out.append(r)
    return out


def group_by_bill_no(records: Iterable[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    g: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for r in records:
        bn = r.get("billNo")
        if bn is None or bn == "":
            continue
        g[str(bn)].append(r)
    return dict(g)


def bill_nos_in_records(records: Iterable[dict[str, Any]]) -> set[str]:
    """返回 records 里出现过的运单号集合（字符串、去首尾空格）。"""
    out: set[str] = set()
    for r in records:
        bn = r.get("billNo")
        if bn is None:
            continue
        s = str(bn).strip()
        if s:
            out.add(s)
    return out


def _sort_key_scan_date(r: dict[str, Any]) -> tuple[bool, datetime]:
    dt = parse_scan_date(r.get("scanDate"))
    return (dt is None, dt or datetime.min)


def chronological_timeline(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """同一 billNo 下按 scanDate 升序排列（无合法时间的记录排在最后）。"""
    return sorted(records, key=_sort_key_scan_date)


def scan_type_to_dates(records: list[dict[str, Any]]) -> dict[str, list[str]]:
    """
    同一 billNo 下：每个 scanType 对应的所有 scanDate（升序，保留重复）。
    用于对比「同一类型是否多次扫描」以及与其它类型的时间先后。
    """
    by_type: dict[str, list[tuple[datetime | None, str]]] = defaultdict(list)
    for r in records:
        st = r.get("scanType")
        if st is None or st == "":
            st = "(无类型)"
        raw = r.get("scanDate")
        raw_s = raw if isinstance(raw, str) else ""
        by_type[str(st)].append((parse_scan_date(raw), raw_s))

    out: dict[str, list[str]] = {}
    for st, pairs in by_type.items():
        pairs_sorted = sorted(pairs, key=lambda x: (x[0] is None, x[0] or datetime.min))
        out[st] = [p[1] for p in pairs_sorted]
    return dict(sorted(out.items(), key=lambda kv: kv[0]))


def consecutive_intervals(
    timeline: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """按时间线相邻两条记录之间的时间差（秒），便于对比环节间隔。"""
    intervals: list[dict[str, Any]] = []
    prev: dict[str, Any] | None = None
    prev_dt: datetime | None = None
    for r in timeline:
        dt = parse_scan_date(r.get("scanDate"))
        st = r.get("scanType")
        dept = r.get("inputDept")
        if prev_dt is not None and dt is not None and prev is not None:
            delta = (dt - prev_dt).total_seconds()
            intervals.append(
                {
                    "from_scanDate": prev.get("scanDate"),
                    "from_scanType": prev.get("scanType"),
                    "from_inputDept": prev.get("inputDept"),
                    "to_scanDate": r.get("scanDate"),
                    "to_scanType": r.get("scanType"),
                    "to_inputDept": r.get("inputDept"),
                    "delta_seconds": round(delta, 3),
                }
            )
        if dt is not None:
            prev_dt = dt
            prev = r
    return intervals


_RECORD_PAIR_KEYS = ("scanDate", "inputDept", "scanEmp")


def latest_record_for_scan_type(
    records: list[dict[str, Any]],
    scan_type: str,
) -> dict[str, Any] | None:
    """指定 scanType 下 scanDate 最晚的一条（无合法时间则不计）；返回精简字段 dict。"""
    best_dt: datetime | None = None
    best_row: dict[str, Any] | None = None
    for r in records:
        if str(r.get("scanType") or "") != scan_type:
            continue
        dt = parse_scan_date(r.get("scanDate"))
        if dt is None:
            continue
        if best_dt is None or dt > best_dt:
            best_dt = dt
            best_row = r
    if best_row is None:
        return None
    return {k: best_row.get(k) for k in _RECORD_PAIR_KEYS}


def earliest_record_for_scan_type(
    records: list[dict[str, Any]],
    scan_type: str,
) -> dict[str, Any] | None:
    """指定 scanType 下 scanDate 最早的一条（无合法时间则不计）；返回精简字段 dict。"""
    best_dt: datetime | None = None
    best_row: dict[str, Any] | None = None
    for r in records:
        if str(r.get("scanType") or "") != scan_type:
            continue
        dt = parse_scan_date(r.get("scanDate"))
        if dt is None:
            continue
        if best_dt is None or dt < best_dt:
            best_dt = dt
            best_row = r
    if best_row is None:
        return None
    return {k: best_row.get(k) for k in _RECORD_PAIR_KEYS}


def summarize_inbound_vs_unload(
    resp_or_records: dict[str, Any] | list[dict[str, Any]],
    *,
    inbound_type: str = SCAN_TYPE_INBOUND,
    unload_type: str = SCAN_TYPE_UNLOAD,
) -> dict[str, Any]:
    """
    只保留入仓 / 卸车两类扫描，按 billNo 各取一条做对比（输出尽量精简）。

    每个 billNo:
      - latest_inbound: 最晚一条「入仓扫描」（scanDate、inputDept、scanEmp）
      - earliest_unload: 最早一条「卸车扫描」
      - delta_sec: 最早卸车 scanDate − 最晚入仓 scanDate（秒），缺任一则为 null
    """
    if isinstance(resp_or_records, list):
        records = resp_or_records
    else:
        records = records_from_list_page(resp_or_records)

    filtered = filter_records_by_scan_types(records, (inbound_type, unload_type))
    by_bill = group_by_bill_no(filtered)

    bills: dict[str, Any] = {}
    for bill_no, rs in by_bill.items():
        latest_in = latest_record_for_scan_type(rs, inbound_type)
        earliest_un = earliest_record_for_scan_type(rs, unload_type)
        delta_sec: float | None = None
        if latest_in and earliest_un:
            tin = parse_scan_date(latest_in.get("scanDate"))
            tun = parse_scan_date(earliest_un.get("scanDate"))
            if tin is not None and tun is not None:
                delta_sec = round((tun - tin).total_seconds(), 3)

        bills[bill_no] = {
            "latest_inbound": latest_in,
            "earliest_unload": earliest_un,
            "delta_sec": delta_sec,
        }

    return {
        "mode": "inbound_vs_unload",
        "scan_types": [inbound_type, unload_type],
        "bill_count": len(bills),
        "bills": bills,
    }


def summarize_by_bill_no(resp_or_records: dict[str, Any] | list[dict[str, Any]]) -> dict[str, Any]:
    """
    输入可以是整包接口 JSON，或已是 records 列表。

    返回:
      bills[billNo] = {
        "timeline": [...],           # 按时间升序的精简字段
        "by_scan_type": {...},       # scanType -> [scanDate...]
        "consecutive_intervals": [...],
      }
    """
    if isinstance(resp_or_records, list):
        records = resp_or_records
    else:
        records = records_from_list_page(resp_or_records)

    slim_keys = (
        "scanDate",
        "scanType",
        "inputDept",
        "upOrNextStation",
        "scanEmp",
        "dataSource",
        "belongNo",
        "transferCode",
        "destinationNetworkName",
    )

    def slim(r: dict[str, Any]) -> dict[str, Any]:
        return {k: r.get(k) for k in slim_keys}

    bills: dict[str, Any] = {}
    for bill_no, rs in group_by_bill_no(records).items():
        tl = chronological_timeline(rs)
        bills[bill_no] = {
            "count": len(rs),
            "timeline": [slim(r) for r in tl],
            "by_scan_type": scan_type_to_dates(rs),
            "consecutive_intervals": consecutive_intervals(tl),
        }
    return {"bill_count": len(bills), "bills": bills}


def print_summary_text(summary: dict[str, Any]) -> None:
    """人类可读输出（控制台）。"""
    bills = summary.get("bills") or {}
    print(f"共 {summary.get('bill_count', len(bills))} 个运单号\n")
    for bill_no, info in bills.items():
        print("=" * 72)
        print(f"运单: {bill_no}  记录条数: {info.get('count')}")
        print("-" * 72)
        print("时间线（按 scanDate 升序）:")
        for row in info.get("timeline") or []:
            print(
                f"  {row.get('scanDate')!s:19} | {row.get('scanType')!s:12} | "
                f"{row.get('inputDept')!s}"
            )
        print("-" * 72)
        print("按 scanType 汇总的 scanDate（升序，同类型多条全保留）:")
        for st, dates in (info.get("by_scan_type") or {}).items():
            for d in dates:
                print(f"  [{st}] {d}")
        print("-" * 72)
        print("相邻节点时间间隔（秒）:")
        for it in info.get("consecutive_intervals") or []:
            print(
                f"  {it.get('from_scanType')} -> {it.get('to_scanType')}: "
                f"{it.get('delta_seconds')} s"
            )
        print()


def print_inbound_unload_summary(summary: dict[str, Any]) -> None:
    """入仓/卸车对比：控制台简短输出。"""
    bills = summary.get("bills") or {}
    types = summary.get("scan_types") or [SCAN_TYPE_INBOUND, SCAN_TYPE_UNLOAD]
    print(f"{types[0]}（最晚） + {types[1]}（最早） | 运单数: {len(bills)}\n")
    for bill_no, info in bills.items():
        li = info.get("latest_inbound")
        eu = info.get("earliest_unload")
        ds = info.get("delta_sec")
        print(f"{bill_no}")
        if li:
            print(f"  最晚入仓: {li.get('scanDate')} | {li.get('inputDept')} | {li.get('scanEmp')}")
        else:
            print("  最晚入仓: （无）")
        if eu:
            print(f"  最早卸车: {eu.get('scanDate')} | {eu.get('inputDept')} | {eu.get('scanEmp')}")
        else:
            print("  最早卸车: （无）")
        print(f"  Δ秒(最早卸车−最晚入仓): {ds}\n")


if __name__ == "__main__":
    import sys

    argv = [a for a in sys.argv[1:] if a]
    want_json = "--json" in argv
    inbound_unload = "--inbound-unload" in argv
    argv = [a for a in argv if a not in ("--json", "--inbound-unload")]

    if argv:
        path = argv[0]
        with open(path, "r", encoding="utf-8") as f:
            payload = json.load(f)
    else:
        payload = json.load(sys.stdin)

    if inbound_unload:
        summ = summarize_inbound_vs_unload(payload)
        if want_json:
            print(json.dumps(summ, ensure_ascii=False, indent=2))
        else:
            print_inbound_unload_summary(summ)
    else:
        summ = summarize_by_bill_no(payload)
        if want_json:
            print(json.dumps(summ, ensure_ascii=False, indent=2))
        else:
            print_summary_text(summ)
