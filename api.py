"""面单等业务相关的 HTTP 接口。"""

import json
from datetime import datetime
from typing import Any, Dict, Iterable, List, Optional, Tuple

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

PRINT_LIST_PAGE_URL = (
    "https://wdgw.jtexpress.com.cn/ops/wdbutler/rebackTransferExpress/pringListPage"
)
POD_TRACKING_KEYWORD_LIST_URL = (
    "https://wdgw.jtexpress.com.cn/ops/wdbutler/podTracking/inner/query/keywordList"
)
ORDER_GET_ORDER_DETAIL_URL = (
    "https://wdgw.jtexpress.com.cn/ops/wdbutler/order/getOrderDetail"
)

SCAN_TYPE_INBOUND = "入仓扫描"
_INTERCEPT_KEYWORDS = ("拦截", "拦截件")

_ORIGIN = "https://wd.jtexpress.com.cn"
_ROUTE_NAME = "returnAndForwardMaintain"
_ROUTE_TRACKING = "trackingExpress"
_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/148.0.0.0 Safari/537.36"
)
_JSON_HEADERS = {
    "Accept": "application/json, text/plain, */*",
    "Content-Type": "application/json;charset=UTF-8",
    "Origin": _ORIGIN,
    "User-Agent": _USER_AGENT,
    "authToken": "",  # 由实例填充
    "routeName": _ROUTE_NAME,
}


def _today_apply_range() -> Tuple[str, str]:
    day = datetime.now().strftime("%Y-%m-%d")
    return f"{day} 00:00:00", f"{day} 23:59:59"


def order_detail_from_response(resp: Dict[str, Any]) -> Dict[str, Any]:
    """从 getOrderDetail 整包 JSON 中取出 data.details；失败时抛出 ValueError。"""
    code = resp.get("code")
    if code != 1 and not resp.get("success"):
        raise ValueError(f"接口未成功: code={code!r} msg={resp.get('msg')!r}")
    data = resp.get("data")
    if not isinstance(data, dict):
        raise ValueError("响应缺少 data 对象")
    details = data.get("details")
    if not isinstance(details, dict):
        raise ValueError("data.details 不是对象")
    return details


def pick_network_name_from_order_detail(resp: Dict[str, Any]) -> str:
    """
    从 getOrderDetail 响应中提取揽收网点名称（如「义乌义亭镇网点」）。
    优先 pickNetworkName，其次 realPickNetworkName。
    """
    details = order_detail_from_response(resp)
    for key in ("pickNetworkName", "realPickNetworkName"):
        value = details.get(key)
        if value is not None and str(value).strip():
            return str(value).strip()
    return ""


def _pod_tracking_request_ok(resp: Dict[str, Any]) -> bool:
    if not resp:
        return False
    if resp.get("code") == 1 or resp.get("success") is True:
        return True
    return "请求成功" in str(resp.get("msg", ""))


def _iter_pod_tracking_details(resp: Dict[str, Any]) -> Iterable[Dict[str, Any]]:
    """从 keywordList 响应中迭代轨迹明细节点。"""
    if not isinstance(resp, dict):
        return
    data = resp.get("data")
    if not isinstance(data, dict):
        return

    details = data.get("details")
    if isinstance(details, list):
        for item in details:
            if isinstance(item, dict):
                yield item

    for value in data.values():
        if not isinstance(value, list):
            continue
        for item in value:
            if isinstance(item, dict) and (
                "scanTypeName" in item
                or "scanType" in item
                or "waybillTrackingContent" in item
            ):
                yield item


def _detail_has_intercept(node: Dict[str, Any]) -> bool:
    parts = (
        node.get("scanTypeName"),
        node.get("scanType"),
        node.get("waybillTrackingContent"),
        node.get("remark1"),
        node.get("status"),
    )
    text = " ".join(str(p) for p in parts if p)
    return any(kw in text for kw in _INTERCEPT_KEYWORDS)


def _detail_has_inbound(node: Dict[str, Any]) -> bool:
    scan_type = str(node.get("scanTypeName") or node.get("scanType") or "")
    return scan_type == SCAN_TYPE_INBOUND or SCAN_TYPE_INBOUND in scan_type


def parse_pod_tracking_flags(resp: Dict[str, Any]) -> Dict[str, bool]:
    """
    解析 podTracking keywordList 轨迹：是否含拦截、是否已有入仓扫描。

    返回: {"ok": 请求是否成功, "has_intercept": 是否拦截, "has_inbound": 是否入仓}
    """
    flags = {"ok": _pod_tracking_request_ok(resp), "has_intercept": False, "has_inbound": False}
    if not resp:
        return flags

    for node in _iter_pod_tracking_details(resp):
        if _detail_has_intercept(node):
            flags["has_intercept"] = True
        if _detail_has_inbound(node):
            flags["has_inbound"] = True

    if flags["ok"] and not flags["has_intercept"] and not flags["has_inbound"]:
        blob = json.dumps(resp, ensure_ascii=False)
        if any(kw in blob for kw in _INTERCEPT_KEYWORDS):
            flags["has_intercept"] = True
        if SCAN_TYPE_INBOUND in blob:
            flags["has_inbound"] = True

    return flags


def pod_tracking_contains_intercept(resp: Dict[str, Any]) -> bool:
    """判断 podTracking keywordList 返回内容中是否包含「拦截」。"""
    return parse_pod_tracking_flags(resp)["has_intercept"]


class RebackApi:
    """极兔 wdgw 相关接口（退回面单、轨迹查询等）。"""

    def __init__(
        self,
        *,
        auth_token: str,
        print_api: Optional[str] = None,
        list_page_api: str = PRINT_LIST_PAGE_URL,
        pod_tracking_keyword_list_api: str = POD_TRACKING_KEYWORD_LIST_URL,
        order_detail_api: str = ORDER_GET_ORDER_DETAIL_URL,
        default_timeout: float = 10.0,
        session: Optional[requests.Session] = None,
    ) -> None:
        self.auth_token = auth_token
        self.print_api = print_api
        self.list_page_api = list_page_api
        self.pod_tracking_keyword_list_api = pod_tracking_keyword_list_api
        self.order_detail_api = order_detail_api
        self.default_timeout = default_timeout
        self._owns_session = session is None
        self._session = session or self._create_session()

    @staticmethod
    def _create_session() -> requests.Session:
        session = requests.Session()
        retry = Retry(
            total=3,
            backoff_factor=0.5,
            status_forcelist=(502, 503, 504),
            allowed_methods=("POST",),
        )
        adapter = HTTPAdapter(max_retries=retry)
        session.mount("https://", adapter)
        session.mount("http://", adapter)
        return session

    def close(self) -> None:
        if self._owns_session:
            self._session.close()

    def __enter__(self) -> "RebackApi":
        return self

    def __exit__(self, *args: object) -> None:
        self.close()

    def _resolve_timeout(self, timeout: Optional[float]) -> float:
        return self.default_timeout if timeout is None else timeout

    def _headers(
        self,
        *,
        extended: bool = False,
        route_name: Optional[str] = None,
    ) -> Dict[str, str]:
        headers = {**_JSON_HEADERS, "authToken": self.auth_token}
        if route_name:
            headers["routeName"] = route_name
        if not extended:
            return headers
        headers.update(
            {
                "Accept-Language": "zh-TW,zh;q=0.9,en-US;q=0.8,en;q=0.7",
                "Cache-Control": "max-age=2, must-revalidate",
                "Connection": "keep-alive",
                "Referer": f"{_ORIGIN}/",
                "Sec-Fetch-Dest": "empty",
                "Sec-Fetch-Mode": "cors",
                "Sec-Fetch-Site": "same-site",
                "lang": "zh_CN",
                "sec-ch-ua": (
                    '"Chromium";v="148", "Google Chrome";v="148", "Not/A)Brand";v="99"'
                ),
                "sec-ch-ua-mobile": "?0",
                "sec-ch-ua-platform": '"Windows"',
            }
        )
        return headers

    def _post_json(
        self,
        url: str,
        payload: Dict[str, Any],
        *,
        timeout: float,
        headers: Dict[str, str],
        error_prefix: str,
    ) -> Dict[str, Any]:
        try:
            resp = self._session.post(
                url, headers=headers, json=payload, timeout=timeout
            )
            resp.raise_for_status()
        except requests.Timeout as e:
            print(f"❌ {error_prefix}请求超时：{e}")
            return {"_error": "timeout", "detail": str(e)}
        except requests.ConnectionError as e:
            print(f"❌ {error_prefix}网络连接失败：{e}")
            return {"_error": "connection_error", "detail": str(e)}
        except requests.HTTPError as e:
            status_code = e.response.status_code if hasattr(e, "response") and e.response is not None else "?"
            body_snippet = ""
            if hasattr(e, "response") and e.response is not None:
                try:
                    body_snippet = (e.response.text or "")[:500]
                except Exception:
                    pass
            print(f"❌ {error_prefix}HTTP {status_code}：{e}")
            if body_snippet:
                print(f"   响应体：{body_snippet}")
            if status_code in (401, 403):
                return {"_error": "auth_failed", "status_code": status_code, "detail": body_snippet}
            return {"_error": "http_error", "status_code": status_code, "detail": body_snippet}
        except requests.RequestException as e:
            print(f"❌ {error_prefix}请求失败：{e}")
            return {"_error": "request_failed", "detail": str(e)}

        try:
            return resp.json()
        except ValueError:
            snippet = (resp.text or "")[:500]
            print(f"❌ {error_prefix}返回非 JSON：{snippet}")
            return {"_error": "non_json", "detail": snippet}

    def fetch_reback_print_waybill(
        self,
        waybill_id: str,
        *,
        timeout: Optional[float] = None,
    ) -> Dict[str, Any]:
        """调用极兔退回面单打印接口；失败时打印原因并返回 {}。"""
        if not self.print_api:
            print("❌ 未配置 print_api，无法请求面单打印接口")
            return {}

        payload = {
            "waybillId": waybill_id,
            "applyTypeCode": 3,
            "countryId": "1",
        }
        return self._post_json(
            self.print_api,
            payload,
            timeout=self._resolve_timeout(timeout),
            headers=self._headers(),
            error_prefix="获取面单数据",
        )

    def fetch_reback_print_list_page(
        self,
        *,
        waybill_ids: List[str],
        list_page_api: Optional[str] = None,
        current: int = 1,
        size: int = 20,
        apply_network_id: int = 0,
        pring_flag: int = 0,
        apply_time_from: Optional[str] = None,
        apply_time_to: Optional[str] = None,
        pring_type: int = 1,
        country_id: str = "1",
        timeout: Optional[float] = None,
    ) -> Dict[str, Any]:
        """退回面单打印列表分页查询（pringListPage）；失败时返回 {}。"""
        if apply_time_from is None or apply_time_to is None:
            default_from, default_to = _today_apply_range()
            apply_time_from = apply_time_from or default_from
            apply_time_to = apply_time_to or default_to

        url = list_page_api if list_page_api is not None else self.list_page_api
        payload = {
            "current": current,
            "size": size,
            "applyNetworkId": apply_network_id,
            "pringFlag": pring_flag,
            "waybillIds": waybill_ids,
            "applyTimeFrom": apply_time_from,
            "applyTimeTo": apply_time_to,
            "pringType": pring_type,
            "countryId": country_id,
        }
        return self._post_json(
            url,
            payload,
            timeout=self._resolve_timeout(timeout),
            headers=self._headers(extended=True),
            error_prefix="打印列表接口",
        )

    def fetch_pod_tracking_keyword_list(
        self,
        keyword_list: List[str],
        *,
        tracking_type_enum: str = "WAYBILL",
        country_id: str = "1",
        api_url: Optional[str] = None,
        timeout: Optional[float] = None,
    ) -> Dict[str, Any]:
        """
        运单轨迹 keywordList 查询（podTracking/inner/query/keywordList）。
        对应 curl routeName=trackingExpress；失败时返回 {}。
        """
        keywords = [str(x).strip() for x in keyword_list if str(x).strip()]
        if not keywords:
            print("❌ keywordList 为空，无法查询运单轨迹")
            return {}

        url = api_url if api_url is not None else self.pod_tracking_keyword_list_api
        payload = {
            "keywordList": keywords,
            "trackingTypeEnum": tracking_type_enum,
            "countryId": country_id,
        }
        return self._post_json(
            url,
            payload,
            timeout=self._resolve_timeout(timeout),
            headers=self._headers(extended=True, route_name=_ROUTE_TRACKING),
            error_prefix="运单轨迹查询",
        )

    def fetch_order_detail(
        self,
        waybill_no: str,
        *,
        country_id: str = "1",
        api_url: Optional[str] = None,
        timeout: Optional[float] = None,
    ) -> Dict[str, Any]:
        """
        订单详情查询（order/getOrderDetail）。
        对应 curl routeName=trackingExpress；失败时返回 {}。
        """
        waybill = str(waybill_no).strip()
        if not waybill:
            print("❌ waybillNo 为空，无法查询订单详情")
            return {}

        url = api_url if api_url is not None else self.order_detail_api
        payload = {
            "waybillNo": waybill,
            "countryId": country_id,
        }
        return self._post_json(
            url,
            payload,
            timeout=self._resolve_timeout(timeout),
            headers=self._headers(extended=True, route_name=_ROUTE_TRACKING),
            error_prefix="订单详情查询",
        )

    def fetch_pick_network_name(
        self,
        waybill_no: str,
        *,
        country_id: str = "1",
        timeout: Optional[float] = None,
    ) -> str:
        """查询运单揽收网点名称（pickNetworkName），失败时返回空字符串。"""
        resp = self.fetch_order_detail(
            waybill_no,
            country_id=country_id,
            timeout=timeout,
        )
        if not resp or resp.get("_error"):
            return ""
        try:
            return pick_network_name_from_order_detail(resp)
        except ValueError as e:
            print(f"❌ 解析揽收网点失败：{e}")
            return ""
