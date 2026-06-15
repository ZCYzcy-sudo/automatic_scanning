"""极兔 PC 端揽收、入仓扫描等接口封装。"""

import base64
import datetime
import hashlib
import json
import random
import time
from collections import OrderedDict
from typing import Any, Dict, List, Optional, Tuple, Union

import requests
from curl_cffi import requests as cffi_requests
from requests import Session
from requests.exceptions import ConnectionError, HTTPError, Timeout
from requests.adapters import HTTPAdapter
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

from commons.Error_Api import error_log
from configUtil import IniConfigMgr

UPLOAD_RECEIPT_URL = (
    "https://pc.jtexpress.com.cn/opt/v2/scanList/uploadReceiptData"
)
UPLOAD_ENTER_WAREHOUSE_URL = (
    "https://pc.jtexpress.com.cn/opt/v2/scanList/uploadEnterWarehouseData"
)
LOGIN_PC_URL = "https://pc.jtexpress.com.cn/opt/loginNew"
LIST_ID = "PC2022072816491800129070online"


class LanshuoApi:
    """极兔 PC 扫描：揽收、入仓等。"""

    jms_token = ""

    def __init__(self) -> None:
        cfg = IniConfigMgr.初始化()
        self.开启揽收 = int(cfg.get_config_value("inform", "ls_flag", 0))
        self.开启入仓 = int(cfg.get_config_value("inform", "rc_flag", 0))
        self.scan_pda = [
            "PC-00A3B4C5D6E7",
            "PC-001F2D3E4C5B",
            "PC-006890ABCDEF",
            "PC-00728394A5B6",
            "PC-00C1D2E3F405",
            "PC-002738495A6B",
            "PC-00D9E0F12345",
            "PC-008C9DAEBFC0",
            "PC-0034567890AB",
            "PC-00EF01234567",
            "PC-00A9B8C7D6E5",
            "PC-001726354453",
            "PC-006F7E8D9C0B",
            "PC-00B3C2D1E0F9",
            "PC-002D3E4F5A69",
            "PC-008192A3B4C6",
            "PC-003C4D5E6F78",
            "PC-00F203142536",
            "PC-00A5B6C7D8E9",
            "PC-001E2F3D4C5A",
        ]

    @staticmethod
    def str2md52(passwd: str) -> str:
        m = hashlib.md5()
        m.update(passwd.encode(encoding="utf-8"))
        return m.hexdigest()

    @staticmethod
    def _province_city_from_financial_center(desc: str) -> Tuple[str, str]:
        """从财务中心描述解析省、市；优先 cpca，失败则留空。"""
        if not desc:
            return "", ""
        try:
            import cpca

            df = cpca.transform([desc])
            return str(df.iloc[0]["省"] or ""), str(df.iloc[0]["市"] or "")
        except Exception:
            return "", desc

    def login_pc(self, user: str, passwd: str) -> Tuple[bool, Union[Dict[str, Any], str]]:
        """
        极兔 PC 端 JMS 登录，返回 (成功, session 字典或错误信息)。

        session 含 token、EmpCode、scanEMP、scanSITE 等，供 jsmls/jsrc 使用。
        """
        try:
            pwd_md5 = self.str2md52(passwd)
            headers = {
                "Accept": "application/json, text/plain, */*",
                "Accept-Language": "zh-CN,zh;q=0.8,zh-TW;q=0.7,zh-HK;q=0.5,en-US;q=0.3,en;q=0.2",
                "Content-Type": "application/json",
                "routeName": "ordinaryOrder",
                "Connection": "keep-alive",
                "appId": "202100001",
                "timestamp": str(int(time.time())),
                "Host": "pc.jtexpress.com.cn",
                "Accept-Encoding": "identity",
                "User-Agent": "Mozilla/3.0 (compatible; Indy Library)",
            }
            response = requests.post(
                LOGIN_PC_URL,
                headers=headers,
                json={"account": user, "password": pwd_md5},
                verify=False,
                timeout=10,
            )
            if response.status_code != 200:
                return False, f"HTTP {response.status_code}"

            res = response.json()
            if "输入错误超过5次将锁定账户" in response.text:
                return False, res.get("msg", "登录失败")

            if not res.get("data"):
                return False, res.get("msg", "登录返回无 data")

            data = res["data"]
            province, city = self._province_city_from_financial_center(
                data.get("financialCenterDesc", "")
            )
            session = {
                "code": data["id"],
                "token": data["token"],
                "EmpCode": data["staffNo"],
                "scanEMP": data["name"],
                "scanSITE": data["networkName"],
                "scanNetworkTypeId": data["institutionalLevelId"],
                "scanNetworkTypeName": data["institutionalLevelDesc"],
                "scanNetworkCity": data.get("institutionalLevelDesc", ""),
                "scanNetworkContact": data.get("mobile", ""),
                "login_time": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "province": province,
                "city": city,
            }
            return True, session
        except (ConnectionError, Timeout) as e:
            error_log(e)
            return False, "网络超时或连接失败"
        except (ValueError, KeyError, TypeError) as e:
            error_log(e)
            return False, "登入错误"

    def get_keyenc(self, waybill: str, scan_time: Union[str, datetime.datetime]) -> str:
        if isinstance(scan_time, str):
            scan_time = datetime.datetime.strptime(scan_time, "%Y-%m-%d %H:%M:%S")
        key_str = f"{scan_time}{waybill}{scan_time}"
        return hashlib.md5(key_str.encode("utf-8")).hexdigest()

    def new_get_keyenc(self, body: dict, timestamp: Union[int, str]) -> str:
        app_id = "202100001"
        sign_secret = "QTHEDOMG+Y0SEVPXIMGURQ=="
        body_json = json.dumps(body, ensure_ascii=False, separators=(",", ":"), sort_keys=False)
        raw_str = f"{body_json}{app_id}{sign_secret}{timestamp}"
        key_enc = hashlib.md5(raw_str.encode("utf-8")).hexdigest().upper()
        return base64.b64encode(key_enc.encode("utf-8")).decode("utf-8")

    @staticmethod
    def _normalize_scan_time(datetime_ls: Optional[Union[str, datetime.datetime]]) -> str:
        if datetime_ls is None:
            return datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        if isinstance(datetime_ls, datetime.datetime):
            return datetime_ls.strftime("%Y-%m-%d %H:%M:%S")
        return str(datetime_ls)

    def _build_upload_headers(
        self,
        row: Dict[str, Any],
        scan_time: str,
    ) -> Dict[str, str]:
        return {
            "Accept": "application/json, text/plain, */*",
            "Accept-Language": "zh-CN,zh;q=0.8,zh-TW;q=0.7,zh-HK;q=0.5,en-US;q=0.3,en;q=0.2",
            "Content-Type": "application/json",
            "routeName": "ordinaryOrder",
            "Connection": "keep-alive",
            "appId": "202100001",
            "timestamp": scan_time,
            "Host": "pc.jtexpress.com.cn",
            "Accept-Encoding": "identity",
            "User-Agent": "Mozilla/3.0 (compatible; Indy Library)",
            "authToken": row["token"],
        }

    def _build_scan_payload_item(
        self,
        row: Dict[str, Any],
        billcode: str,
        weight: Union[str, float, int],
        scan_time: str,
        *,
        scan_type: str,
    ) -> Dict[str, Any]:
        item = {
            "xz": "1",
            "listId": LIST_ID,
            "waybillId": billcode,
            "scanTime": scan_time,
            "scanPda": random.choice(self.scan_pda),
            "articleTypeName": "",
            "salesmanId": row["code"],
            "salesmanCode": row["EmpCode"],
            "salesmanName": row["scanEMP"],
            "weight": weight,
            "length": "0",
            "wide": "0",
            "high": "0",
            "articleTypeId": "",
            "articleTypeCode": "",
            "productTypeId": "",
            "productTypeCode": "",
            "productTypeName": "",
            "pickupByName": "",
            "volume": "0",
            "EmpCode": row["EmpCode"],
            "scanEMP": row["scanEMP"],
            "scanSITE": row["scanSITE"],
            "scanNetworkTypeName": row["scanNetworkTypeName"],
            "scanNetworkTypeId": row["scanNetworkTypeId"],
            "scanNetworkCity": row["city"],
            "scanNetworkProvince": row["province"],
            "scanNetworkContact": row["scanNetworkContact"],
            "scanType": scan_type,
            "packageNumber": "",
            "ID": "",
            "DeleType": "",
            "weightFlag": "2",
            "Potency": "1",
            "waybillInputType": "",
            "pathsList": "",
        }
        item["KEYENC"] = self.get_keyenc(billcode, scan_time)
        return item

    def _upload_scan_data(
        self,
        row: Dict[str, Any],
        order_lst: List[Tuple[Any, ...]],
        *,
        url: str,
        scan_type: str,
        datetime_ls: Optional[Union[str, datetime.datetime]] = None,
        dry_run_flag: int,
        log_prefix: str,
    ) -> bool:
        scan_time = self._normalize_scan_time(datetime_ls)
        print(f"{log_prefix}开始", scan_time)

        data = []
        for item in order_lst:
            billcode = item[0]
            weight = item[1] if len(item) > 1 else "0"
            data.append(
                self._build_scan_payload_item(
                    row, str(billcode), weight, scan_time, scan_type=scan_type
                )
            )

        headers = self._build_upload_headers(row, scan_time)

        with Session() as session:
            session.mount("http://", HTTPAdapter(max_retries=5))
            session.mount("https://", HTTPAdapter(max_retries=5))
            session.trust_env = False
            session.keep_alive = False

            if dry_run_flag == 0:
                result = session.post(
                    url,
                    headers=headers,
                    data=json.dumps(data),
                    verify=False,
                    timeout=30,
                )
                result.raise_for_status()
                res = result.json()
                msg = res.get("msg", "")
                status_code = result.status_code
            else:
                from unittest.mock import Mock

                result = Mock()
                result.status_code = 200
                res = {"code": 1, "msg": "请求成功", "data": []}
                msg = res["msg"]
                status_code = result.status_code

        try:
            date = datetime.datetime.now().date()
            with open(f"log{date}{log_prefix}详细日志.txt", "a", encoding="utf-8") as f:
                f.write(
                    f"{datetime.datetime.now()} ---- {str(row)}\n{res}\n{order_lst}-----\n"
                )
        except OSError:
            pass

        return status_code == 200 and "请求成功" in str(msg)

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=10),
        retry=retry_if_exception_type((ConnectionError, Timeout, HTTPError)),
    )
    def jsmls(
        self,
        row: Dict[str, Any],
        order_lst: List[Tuple[Any, ...]],
        datetime_ls: Optional[Union[str, datetime.datetime]] = None,
    ) -> bool:
        """
        批量揽收（uploadReceiptData）。

        :param row: 参数字典（含 token、EmpCode、scanEMP 等）
        :param order_lst: [(单号, 重量, ...), ...]
        :param datetime_ls: 可选扫描时间
        """
        return self._upload_scan_data(
            row,
            order_lst,
            url=UPLOAD_RECEIPT_URL,
            scan_type="1",
            datetime_ls=datetime_ls,
            dry_run_flag=self.开启揽收,
            log_prefix="揽收",
        )

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=10),
        retry=retry_if_exception_type((ConnectionError, Timeout, HTTPError)),
    )
    def jsrc(
        self,
        row: Dict[str, Any],
        order_lst: List[Tuple[Any, ...]],
        datetime_ls: Optional[Union[str, datetime.datetime]] = None,
    ) -> bool:
        """
        批量入仓扫描（uploadEnterWarehouseData）。

        :param row: 参数字典（含 token、EmpCode、scanEMP 等）
        :param order_lst: [(单号, 重量, ...), ...]
        :param datetime_ls: 可选扫描时间
        """
        return self._upload_scan_data(
            row,
            order_lst,
            url=UPLOAD_ENTER_WAREHOUSE_URL,
            scan_type="2",
            datetime_ls=datetime_ls,
            dry_run_flag=self.开启入仓,
            log_prefix="入仓",
        )

    def set_jms_token(self, token: str) -> None:
        """设置 JMS token，供 lj_scan 等需要 AuthToken 的接口使用。"""
        self.jms_token = token or ""

    def lj_scan(self, waybill: str, session: Optional[Dict[str, Any]] = None) -> str:
        """拦截件扫描/查询（intervene/queryIntervene）。"""
        if not self.jms_token:
            return "失败: 未设置JMS Token"
        if not waybill:
            return "失败: 运单号为空"

        sess = session or {}
        body = {
            "waybillNo": str(waybill).strip(),
            "orgCode": str(sess.get("code", "")),
            "staffNo": str(sess.get("EmpCode", "")),
        }

        try:
            timestamp = int(time.time() * 1000)
            sign_b64 = self.new_get_keyenc(body, timestamp)
            timestamp = str(timestamp)
            headers = OrderedDict()
            headers["Content-Type"] = "application/json"
            headers["AuthToken"] = self.jms_token
            headers["langType"] = "CN"
            headers["appId"] = "202100001"
            headers["timestamp"] = timestamp
            headers["signature"] = sign_b64
            headers["Accept"] = (
                "application/json, text/json, text/x-json, text/javascript, "
                "application/xml, text/xml"
            )
            headers["User-Agent"] = "RestSharp/106.15.0.0"
            headers["Host"] = "intervene.jtexpress.com.cn"
            headers["Connection"] = "Keep-Alive"
            headers["Accept-Encoding"] = "gzip, deflate"

            url = "https://intervene.jtexpress.com.cn/intervene/client/queryIntervene"
            response = cffi_requests.post(url, headers=headers, json=body, verify=False)
            if response.status_code == 200:
                res_json = json.loads(response.text)
                if res_json.get("msg") == "success":
                    return "拦截件" if "拦截" in res_json.get("msg", "") else "正常件"
                return f"失败: {res_json.get('msg', '未知')}"
            return f"失败: HTTP {response.status_code}"
        except Exception as e:
            error_log(e)
            return f"失败: {e}"


# 兼容旧类名
JTAPI = LanshuoApi


if __name__ == "__main__":
    api = LanshuoApi()
    row = {
        "code": 3542079,
        "token": "1f4d1491018644e7839e410081b4d289",
        "EmpCode": "LS0579048031",
        "scanEMP": "王东阳",
        "scanSITE": "义乌新凌云集散点",
        "scanNetworkTypeId": 336,
        "scanNetworkTypeName": "网点",
        "scanNetworkCity": "网点",
        "scanNetworkContact": "18868559554",
        "login_time": "2025-12-01 13:11:05",
        "province": "浙江省",
        "city": "金华市",
    }
    order = [("JT3165357711069", "0.01", "", "")]
    print("揽收:", api.jsmls(row, order))
    print("入仓:", api.jsrc(row, order))
