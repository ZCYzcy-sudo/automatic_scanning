"""
处理退回转运打印列表（pringListPage）接口返回数据。

按 applyTime 升序排序，输出「列表套字典」：每项为 {运单号: 业务字段}。
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Iterable

APPLY_TIME_FMT = "%Y-%m-%d %H:%M:%S"

# 单号字典中保留的字段（与接口 records 项一致，可按需增删）
RECORD_FIELDS = (
    "waybillNo",
    "transferWaybillNo",
    "applyTypeCode",
    "applyTypeName",
    "applyTime",
    "examineTime",
    "status",
    "statusName",
    "applyNetworkId",
    "applyNetworkCode",
    "applyNetworkName",
    "applyStaffCode",
    "applyStaffName",
    "applySource",
    "applySourceName",
    "examineStaffName",
    "examineStaffCode",
    "examineNetworkId",
    "examineNetworkName",
    "rebackTransferNetworkId",
    "rebackTransferNetworkCode",
    "rebackTransferNetworkName",
    "senderNetworkName",
    "senderNetworkCode",
    "senderNetworkId",
    "newSenderName",
    "newSenderMobilePhone",
    "newSenderProvinceName",
    "newSenderCityName",
    "newSenderAreaName",
    "newSenderDetailedAddress",
    "newReceiverName",
    "newReceiverMobilePhone",
    "newReceiverProvinceName",
    "newReceiverCityName",
    "newReceiverAreaName",
    "newReceiverDetailedAddress",
    "packageChargeWeight",
    "newPackageChargeWeight",
    "settlementCode",
    "settlementName",
    "newSettlementCode",
    "newSettlementName",
    "customerName",
    "customerCode",
    "entryType",
    "entryTypeDesc",
    "reason",
    "rebackTransferReason",
    "printFlag",
    "printCount",
    "printNetworkName",
    "printUserName",
    "printTime",
    "afterDeliveryInterceptDesc",
    "isWarehousingIntercept",
    "goodsTypeCode",
)


def records_from_reback_list_page(resp: dict[str, Any]) -> list[dict[str, Any]]:
    """从 pringListPage 整包 JSON 中取出 records；失败时抛出 ValueError。"""
    code = resp.get("code")
    if code != 1 and not resp.get("success"):
        raise ValueError(f"接口未成功: code={code!r} msg={resp.get('msg')!r}")
    data = resp.get("data")
    if not isinstance(data, dict):
        raise ValueError("响应缺少 data 对象")
    recs = data.get("records")
    if not isinstance(recs, list):
        raise ValueError("data.records 不是列表")
    return [x for x in recs if isinstance(x, dict)]


def record_from_print_waybill(resp: dict[str, Any]) -> dict[str, Any]:
    """
    从 printWaybill 整包 JSON 取出单条面单 data。
    printWaybill 的 data 为单个对象，不是 records 列表。
    """
    code = resp.get("code")
    if code != 1 and not resp.get("success"):
        raise ValueError(f"接口未成功: code={code!r} msg={resp.get('msg')!r}")
    data = resp.get("data")
    if not isinstance(data, dict):
        raise ValueError("响应缺少 data 对象")
    if isinstance(data.get("records"), list):
        recs = [x for x in data["records"] if isinstance(x, dict)]
        if not recs:
            raise ValueError("data.records 为空")
        return recs[0]
    return data


def print_item_from_print_waybill(
    resp: dict[str, Any],
    code: str = "",
) -> dict[str, Any]:
    """将 printWaybill 响应转为 {waybillNo, print_data}。"""
    record = record_from_print_waybill(resp)
    waybill = (
        record.get("waybillNo")
        or record.get("waybillId")
        or code
    )
    waybill_no = str(waybill).strip() if waybill else str(code).strip()
    if not waybill_no:
        raise ValueError("响应中缺少运单号")
    return {
        "waybillNo": waybill_no,
        "print_data": to_print_data_dict(record),
    }


def parse_apply_time(value: Any) -> datetime | None:
    if value is None or not isinstance(value, str):
        return None
    s = value.strip()
    if not s:
        return None
    try:
        return datetime.strptime(s, APPLY_TIME_FMT)
    except ValueError:
        return None


def _sort_key_apply_time(record: dict[str, Any]) -> tuple[bool, datetime]:
    dt = parse_apply_time(record.get("applyTime"))
    return (dt is None, dt or datetime.min)


def sort_records_by_apply_time(
    records: Iterable[dict[str, Any]],
    *,
    reverse: bool = False,
) -> list[dict[str, Any]]:
    """按 applyTime 排序；默认从早到晚。无合法时间的记录排在末尾。"""
    return sorted(records, key=_sort_key_apply_time, reverse=reverse)


def extract_record_params(
    record: dict[str, Any],
    *,
    fields: Iterable[str] = RECORD_FIELDS,
) -> dict[str, Any]:
    """从单条 record 提取指定字段（缺失则为 None）。"""
    return {name: record.get(name) for name in fields}


def waybill_keyed_dict(record: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """
    单条记录转为 {运单号: 参数字典}。
    无 waybillNo 时返回空 dict。
    """
    waybill = record.get("waybillNo")
    if waybill is None:
        return {}
    key = str(waybill).strip()
    if not key:
        return {}
    return {key: extract_record_params(record)}


def sorted_waybill_dict_list(
    resp_or_records: dict[str, Any] | list[dict[str, Any]],
    *,
    reverse: bool = False,
) -> list[dict[str, dict[str, Any]]]:
    """
    主入口：按 applyTime 排序后，返回列表，每项为 {单号: 参数}。

    示例::
        [
            {"JT5487581275967": {"applyTime": "...", "newSenderName": "...", ...}},
            {"JT2186999554838": {"applyTime": "...", ...}},
        ]
    """
    if isinstance(resp_or_records, list):
        records = resp_or_records
    else:
        records = records_from_reback_list_page(resp_or_records)

    sorted_recs = sort_records_by_apply_time(records, reverse=reverse)
    out: list[dict[str, dict[str, Any]]] = []
    for rec in sorted_recs:
        item = waybill_keyed_dict(rec)
        if item:
            out.append(item)
    return out


def merged_waybill_map(
    resp_or_records: dict[str, Any] | list[dict[str, Any]],
    *,
    reverse: bool = False,
) -> dict[str, dict[str, Any]]:
    """
    合并为一个大字典 {单号: 参数}（仍按 applyTime 顺序写入，后者同号会覆盖前者）。
    """
    result: dict[str, dict[str, Any]] = {}
    for item in sorted_waybill_dict_list(resp_or_records, reverse=reverse):
        result.update(item)
    return result


def _pick_str(record: dict[str, Any], *keys: str) -> str:
    """按优先级取第一个非空字段。"""
    for key in keys:
        value = record.get(key)
        if value is None:
            continue
        text = str(value).strip()
        if text:
            return text
    return ""


def _format_address(record: dict[str, Any], prefix: str) -> str:
    """拼接省市区/街道/详细地址。"""
    parts = (
        record.get(f"{prefix}ProvinceName"),
        record.get(f"{prefix}CityName"),
        record.get(f"{prefix}AreaName"),
        record.get(f"{prefix}Township"),
        record.get(f"{prefix}Street"),
        record.get(f"{prefix}DetailedAddress"),
    )
    return "".join(str(p) for p in parts if p)


def _format_address_from_prefixes(
    record: dict[str, Any],
    *prefixes: str,
) -> str:
    for prefix in prefixes:
        addr = _format_address(record, prefix)
        if addr:
            return addr
    return ""


def _format_print_datetime(record: dict[str, Any]) -> str:
    """printWaybill 操作时间：优先 printDateTime，否则 printDate + printTime。"""
    dt = _pick_str(record, "printDateTime")
    if dt:
        return dt
    date_part = _pick_str(record, "printDate")
    time_part = _pick_str(record, "printTime")
    if date_part and time_part:
        return f"{date_part} {time_part}"
    return date_part or time_part


def to_print_data_dict(record: dict[str, Any]) -> dict[str, str]:
    """
    映射为 webskt 面单填充用的 data_dict 结构（值为字符串）。

    兼容两种来源：
    - pringListPage：newReceiver* / newSender* / applyTime 等
    - printWaybill：receiver* / sender* / terminalDispatchCode / remark 等
    """
    return {
        "three-code": _pick_str(record, "terminalDispatchCode"),
        "wd_name": _pick_str(
            record,
            "rebackNetworkName",
            "applyNetworkName",
            "rebackTransferNetworkName",
        ),
        "sjr_name": _pick_str(record, "receiverName", "newReceiverName"),
        "sjr_phone": _pick_str(record, "receiverMobilePhone", "newReceiverMobilePhone"),
        "sjr_addr": _format_address_from_prefixes(record, "receiver", "newReceiver"),
        "jjr_name": _pick_str(record, "newSenderName", "senderName"),
        "jjr_phone": _pick_str(
            record,
            "newSenderMobilePhone",
            "senderMobilePhone",
            "sendMobilePhone",
        ),
        "jjr_addr": _format_address_from_prefixes(record, "newSender", "sender"),
        "kh_name": _pick_str(record, "customerName"),
        "pjy_name": _pick_str(record, "collectStaffName", "applyStaffName"),
        "cz_name": _pick_str(
            record,
            "printNetworkName",
            "examineNetworkName",
            "applyNetworkName",
        ),
        "cz_date": (
            _format_print_datetime(record)
            or _pick_str(record, "examineTime", "applyTime")
        ),
        "bz": _pick_str(record, "remark", "rebackTransferReason", "reason"),
        "weight": _pick_str(record, "weight", "goodsWeight", "actualWeight", "weightKg"),
    }


def waybill_exists_in_list_page(resp: dict[str, Any], code: str) -> bool:
    """检查运单是否出现在 pringListPage 返回的 records 中。"""
    target = str(code).strip()
    if not target or not resp:
        return False
    try:
        records = records_from_reback_list_page(resp)
    except ValueError as e:
        print(f"❌ 判断运单是否在打印列表失败：{e}")
        return False
    return any(str(r.get("waybillNo", "")).strip() == target for r in records)


def find_print_item_for_code(
    resp_or_records: dict[str, Any] | list[dict[str, Any]],
    code: str,
) -> dict[str, Any] | None:
    """
    按运单号解析打印数据，返回 {waybillNo, print_data}。

    支持两种接口响应：
    - pringListPage：data.records 列表
    - printWaybill：data 为单个对象
    """
    target = str(code).strip()
    if not target:
        return None

    if isinstance(resp_or_records, list):
        for item in sorted_print_data_list(resp_or_records):
            if item.get("waybillNo") == target:
                return item
        return None

    if not isinstance(resp_or_records, dict) or not resp_or_records:
        return None

    data = resp_or_records.get("data")
    if isinstance(data, dict) and isinstance(data.get("records"), list):
        for item in sorted_print_data_list(resp_or_records):
            if item.get("waybillNo") == target:
                return item
        return None

    try:
        return print_item_from_print_waybill(resp_or_records, code=target)
    except ValueError:
        return None


def sorted_print_data_list(
    resp_or_records: dict[str, Any] | list[dict[str, Any]],
    *,
    reverse: bool = False,
) -> list[dict[str, Any]]:
    """按 applyTime 排序后，返回 [{waybillNo, print_data}, ...] 便于打印流水线使用。"""
    if isinstance(resp_or_records, list):
        records = resp_or_records
    else:
        records = records_from_reback_list_page(resp_or_records)

    out: list[dict[str, Any]] = []
    for rec in sort_records_by_apply_time(records, reverse=reverse):
        waybill = rec.get("waybillNo")
        if not waybill:
            continue
        out.append(
            {
                "waybillNo": str(waybill).strip(),
                "print_data": to_print_data_dict(rec),
            }
        )
    return out
