"""
前后端分离 API Server — 替代 flask_print_api.py（Mock）和 main.py（Tkinter）。

启动：
    python api_server.py

访问：
    http://127.0.0.1:8765/api/health
"""

from __future__ import annotations

import json
import os
import socket
import threading
from typing import Dict

from flask import Flask, Response, jsonify, request

# ---- 数据库初始化 ----
from db import init_db, fetch_unprinted_records
from api import RebackApi
from reback_transfer_process import find_print_item_for_code
from webskt import CONFIG as WEBSKT_CONFIG, WebSkt

# ---- 服务层 ----
from services.event_bus import emit_log, get_recent_logs, sse_event_stream
from services.scan_service import get_scan_service
from services.account_service import get_account_service
from services.auth_service import get_auth_service
from services.crypto_service import get_crypto_service

# ======================================================================
# Flask 应用
# ======================================================================
app = Flask(__name__)

DEFAULT_HOST = "0.0.0.0"
DEFAULT_PORT = 8765


# ---- CORS ----
@app.after_request
def add_cors_headers(response):
    response.headers["Access-Control-Allow-Origin"] = "*"
    response.headers["Access-Control-Allow-Methods"] = "GET, POST, PUT, DELETE, OPTIONS"
    response.headers["Access-Control-Allow-Headers"] = "Content-Type, Authorization"
    return response


# ---- 响应签名辅助函数 ----
def jsonify_signed(data: dict):
    """返回带签名的JSON响应。

    对输入数据添加signature, timestamp, public_key字段。
    """
    try:
        crypto = get_crypto_service()
        signed = crypto.sign_response(data)
        return jsonify(signed)
    except Exception as e:
        emit_log(f"⚠️ 签名失败，返回原始数据: {e}")
        return jsonify(data)


# ---- 响应签名（使用中间件方式，修改direct_response_data）----
@app.after_request
def sign_response(response):
    """对JSON响应添加签名。用户管理接口跳过签名。"""
    try:
        # 用户管理接口不需要签名
        if request.path.startswith("/api/user"):
            return response
        
        if response.content_type and "application/json" in response.content_type:
            raw = response.get_data(as_text=True)
            if raw and raw.strip():
                try:
                    data = json.loads(raw)
                    if isinstance(data, dict) and "signature" not in data:
                        crypto = get_crypto_service()
                        signed = crypto.sign_response(data)
                        new_body = json.dumps(signed, ensure_ascii=False)
                        response.set_data(new_body)
                        response.headers["Content-Length"] = str(len(new_body.encode("utf-8")))
                        response.headers["X-Signature"] = signed.get("signature", "")
                        response.headers["X-Public-Key"] = signed.get("public_key", "")
                except (json.JSONDecodeError, Exception):
                    pass
    except Exception:
        pass
    return response


# ---- 认证装饰器 ----
def require_auth(f):
    """装饰器：验证请求中的token。"""
    from functools import wraps
    
    # 获取被装饰函数的context标记
    context = getattr(f, '_auth_context', 'default')
    
    @wraps(f)
    def decorated_function(*args, **kwargs):
        token = request.headers.get("Authorization", "")
        if token.startswith("Bearer "):
            token = token[7:]
        
        auth_service = get_auth_service()
        result = auth_service.verify_token(token, context=context)
        
        if not result["valid"]:
            # 直接使用验证服务返回的 error_type
            return jsonify_signed({
                "success": False, 
                "msg": result["msg"], 
                "error_type": result.get("error_type", "auth_failed"),
                "print_data": {}
            }), 200
        
        request.user_info = result
        return f(*args, **kwargs)
    return decorated_function


def require_auth_waybill(f):
    """装饰器：验证拉面单请求中的token，返回waybill场景的错误信息。"""
    from functools import wraps
    
    @wraps(f)
    def decorated_function(*args, **kwargs):
        token = request.headers.get("Authorization", "")
        if token.startswith("Bearer "):
            token = token[7:]
        
        auth_service = get_auth_service()
        result = auth_service.verify_token(token, context="waybill")
        
        if not result["valid"]:
            # 根据 error_type 映射错误码
            error_codes = {
                "token_empty": 400,
                "token_invalid": 401,
                "token_expired": 401,
                "account_expired": 403,
            }
            # 前端示例:
            # {"success":false,"code":401,"msg":"账号在其他地方登录","error_type":"token_invalid","print_data":{}}
            # {"success":false,"code":400,"msg":"Token为空，请重新获取Token","error_type":"token_empty","print_data":{}}
            # {"success":false,"code":401,"msg":"Token已过期，请重新获取Token","error_type":"token_expired","print_data":{}}
            # {"success":false,"code":403,"msg":"账号已过期，请联系管理员续费","error_type":"account_expired","print_data":{}}
            return jsonify_signed({
                "success": False, 
                "code": error_codes.get(result.get("error_type"), 400),
                "msg": result["msg"], 
                "error_type": result.get("error_type", "auth_failed"),
                "print_data": {}
            }), 200
        
        request.user_info = result
        return f(*args, **kwargs)
    return decorated_function


# ---- 公开接口（不需要认证）----
PUBLIC_ENDPOINTS = ["/api/login", "/api/health"]


# ======================================================================
# 公共工具
# ======================================================================
def get_lan_ip() -> str:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.connect(("8.8.8.8", 80))
            return sock.getsockname()[0]
    except OSError:
        return "127.0.0.1"


# ======================================================================
# 端点
# ======================================================================

@app.route("/", methods=["GET"])
def index():
    return jsonify_signed({
        "service": "automatic-scanning-api",
        "version": "2.1",
        "endpoints": {
            "auth_login":  "POST /api/auth/login    登录 → 返回token",
            "auth_logout": "POST /api/auth/logout   登出（需认证）",
            "user":        "POST /api/user          创建/更新用户（需认证，有id则更新）",
            "users":       "GET  /api/users         获取用户列表（需认证）",
            "users_del":   "DELETE /api/users/<id>  删除用户（需认证）",
            "scan":        "POST /api/scan          扫码入库（需认证）",
            "account":     "POST /api/account       保存账号配置（需认证）",
            "status":      "GET  /api/status        系统状态（含健康检查）",
            "health":      "GET  /api/health        健康检查（简化版，向后兼容）",
            "events":      "GET  /api/events        SSE实时日志",
        },
    })


# ---- 统一认证接口 ----
@app.route("/api/auth/login", methods=["POST"])
def api_auth_login():
    """用户登录。"""
    data = request.get_json(silent=True) or {}
    username = (data.get("username") or "").strip()
    password = data.get("password") or ""
    
    emit_log(f"🔐 登录请求 - username: {username}, password_len: {len(password)}")
    
    auth_service = get_auth_service()
    result = auth_service.login(username, password)
    
    emit_log(f"🔐 登录结果 - success: {result.get('success')}, msg: {result.get('msg')}")
    
    if result["success"]:
        return jsonify_signed(result), 200
    else:
        # 登录失败时也返回200但带错误提示，前端统一处理
        result["print_data"] = {}
        return jsonify_signed(result), 200


@app.route("/api/auth/logout", methods=["POST"])
@require_auth
def api_auth_logout():
    """用户登出。"""
    token = request.headers.get("Authorization", "")
    if token.startswith("Bearer "):
        token = token[7:]
    
    auth_service = get_auth_service()
    auth_service.logout(token)
    
    return jsonify_signed({"success": True, "msg": "登出成功"})


# ---- 用户管理（合并创建/更新）----
@app.route("/api/user", methods=["POST"])
def api_user():
    """创建或更新用户。有user_id则更新，无则创建。"""
    data = request.get_json(silent=True) or {}
    user_id = data.get("user_id") or data.get("id")  # 支持两种字段名
    
    username = (data.get("username") or "").strip()
    password = data.get("password") or ""
    site = (data.get("site") or "").strip() or None
    site_name = (data.get("site_name") or "").strip() or None
    expire_at = (data.get("expire_at") or "").strip() or None
    notes = (data.get("notes") or "").strip() or None
    
    auth_service = get_auth_service()
    
    if user_id:
        # 更新用户
        username_update = username or None
        result = auth_service.update_user(
            int(user_id),
            password=password or None,
            site=site,
            site_name=site_name,
            expire_at=expire_at,
            username=username_update,
            notes=notes,
        )
        status_code = 200 if result["success"] else 400
    else:
        # 创建用户
        if not username or not password:
            return jsonify({"success": False, "msg": "创建用户需要用户名和密码"}), 400
        result = auth_service.register(username, password, site, expire_at, notes, site_name)
        status_code = 201 if result["success"] else 400
    
    return jsonify(result), status_code


# ---- 用户列表 + 删除用户（合并）----
@app.route("/api/users", methods=["GET", "DELETE"])
@app.route("/api/users/<int:user_id>", methods=["GET", "DELETE"])
def api_users(user_id=None):
    """获取用户列表或删除用户。"""
    auth_service = get_auth_service()
    
    if request.method == "DELETE":
        if not user_id:
            return jsonify({"success": False, "msg": "缺少用户ID"}), 400
        result = auth_service.delete_user(user_id)
        return jsonify(result), 200 if result["success"] else 404
    
    # GET - 获取用户列表（支持分页和网点筛选）
    page_num = request.args.get("pageNum", type=int, default=1)
    page_size = request.args.get("pageSize", type=int, default=10)
    site_name = request.args.get("site_name") or None

    users, total = auth_service.list_users(page_num=page_num, page_size=page_size, site_name=site_name)
    return jsonify({
        "success": True,
        "data": users,
        "total": total,
    })


# ---- 扫码 ----
@app.route("/api/scan", methods=["POST"])
@require_auth
def api_scan():
    data = request.get_json(silent=True) or {}
    code = (data.get("code") or "").strip()
    print(f"[SCAN] 收到参数: {data}")
    svc = get_scan_service()
    result = svc.scan(code)
    status_code = 200 if result["success"] else 422
    return jsonify_signed(result), status_code


# ---- 账号管理 ----
@app.route("/api/account", methods=["POST"])
@require_auth_waybill
def api_account():
    raw_data = request.get_json(silent=True) or {}
    emit_log(f"📥 收到账号请求，原始数据类型: {type(raw_data).__name__}")
    
    # 如果是数组，只取第一条有效数据
    if isinstance(raw_data, list):
        emit_log(f"📥 请求是数组，包含 {len(raw_data)} 条数据")
        # 找到第一条包含有效信息的数据
        data = {}
        for i, item in enumerate(raw_data):
            if isinstance(item, dict):
                site = (item.get("site") or item.get("网点名称") or item.get("网点") or item.get("wd_name") or "").strip()
                if site:
                    data = item
                    emit_log(f"📥 选择第 {i+1} 条数据（含网点名称: {site}）")
                    break
        if not data:
            return jsonify_signed({"success": False, "msg": "请求数组中没有有效数据"}), 400
    else:
        data = raw_data
    
    # 打印完整的请求数据用于调试
    emit_log(f"📥 处理数据: keys={list(data.keys())}")
    
    # 兼容中英文字段名（支持多种中文变体）
    site = (
        data.get("site") or 
        data.get("网点名称") or 
        data.get("网点") or 
        data.get("wd_name") or 
        ""
    ).strip()
    
    # 查找账号字段 - 可能是列表或字符串
    jms_account = ""
    for key in ["jms_account", "jms账号", "账号", "jms", "account", "jmsAcc"]:
        val = data.get(key)
        if isinstance(val, list) and len(val) > 0:
            jms_account = str(val[0]).strip()
            emit_log(f"📥 {key} 是列表，取第一个: {jms_account}")
            break
        elif isinstance(val, str) and val.strip():
            jms_account = val.strip()
            break
    
    # 查找密码字段 - 可能是列表或字符串
    jms_password = ""
    for key in ["jms_password", "密码", "password", "jmsPwd"]:
        val = data.get(key)
        if isinstance(val, list) and len(val) > 0:
            jms_password = str(val[0]).strip()
            emit_log(f"📥 {key} 是列表，取第一个: {jms_password}")
            break
        elif isinstance(val, str) and val.strip():
            jms_password = val.strip()
            break
    
    # token 可能也是列表，兼容前端 win_token / token 两种字段名
    token_val = data.get("win_token") or data.get("token") or ""
    if isinstance(token_val, list):
        token = str(token_val[0]).strip() if len(token_val) > 0 else ""
        emit_log(f"📥 token 是列表，取第一个")
    else:
        token = str(token_val).strip()
    
    emit_log(f"📥 解析后: site={site!r}, account={jms_account!r}, password={'*'*len(jms_password)}")
    
    if not site:
        return jsonify_signed({"success": False, "msg": "请填写网点名称"}), 400

    acct_svc = get_account_service()
    # token 不存数据库，前端每次请求带过来直接用
    result = acct_svc.save_account(site, jms_account, jms_password, "")
    
    # 在终端输出客户端连接日志
    emit_log(f"📱 客户端连接：网点「{site}」账号配置已保存")
    
    # 如果前端传了 code，则拉取面单数据（使用前端回传的 token）
    code = (data.get("code") or "").strip()
    weight = (data.get("weight") or "").strip()
    print_data = {}
    auth_error = None  # 记录认证错误
    if code:
        print(f"[ACCOUNT] 收到运单号: {code}, weight: {weight}")
        use_token = token  # 前端直接传token，不读数据库
        if not use_token:
            emit_log(f"❌ 未配置极兔Token，无法拉取面单数据")
            auth_error = "未配置极兔Token"
        else:
            try:
                from api import RebackApi
                api = RebackApi(auth_token=use_token, print_api=WEBSKT_CONFIG.get("print_api"))
                resp = api.fetch_reback_print_waybill(waybill_id=code)
                print(resp)
                if not resp:
                    emit_log(f"⚠️  面单接口返回为空")
                    print_data = {}
                elif resp.get("_error") == "auth_failed":
                    error_msg = "极兔Token已过期或无效"
                    emit_log(f"❌ 面单接口认证失败 (HTTP {resp.get('status_code')})，{error_msg}")
                    auth_error = error_msg
                    print_data = {}
                elif resp.get("_error"):
                    emit_log(f"❌ 面单接口错误 [{resp.get('_error')}] HTTP {resp.get('status_code')}")
                    print_data = {}
                else:
                    item = find_print_item_for_code(resp, code)
                    if not item:
                        emit_log(f"⚠️  面单数据中未解析到该运单")
                        print_data = {}
                    else:
                        print_data = item.get("print_data") or {}
                        # 如果前端传了 weight，覆盖接口返回的重量
                        if weight:
                            print_data["weight"] = weight
                        emit_log(f"✅  拉取面单数据成功，字段数: {len(print_data)}")
            except Exception as e:
                emit_log(f"❌  拉取面单数据异常: {e}")
                print_data = {}
    else:
        # 默认空结构
        print_data = {
            "three_code": "",
            "waybill_id": "",
            "wd_name": site or "未设置",
            "sjr_name": "",
            "sjr_phone": "",
            "sjr_addr": "",
            "jjr_name": "",
            "jjr_phone": "",
            "jjr_addr": "",
            "kh_name": "",
            "pjy_name": "",
            "cz_name": "",
            "cz_date": "",
            "bz": "",
            "weight": weight or "",  # 重量（kg）
            "msg": "",
            "status": "",
            "print_time": None,
            "error_message": None
        }
    
    # 如果有认证错误，返回失败状态
    if auth_error:
        # 前端示例:
        # 系统认证token错误(require_auth_waybill装饰器):
        #   {"success":false,"code":401,"msg":"账号在其他地方登录","error_type":"token_invalid","print_data":{}}
        #   {"success":false,"code":400,"msg":"Token为空，请重新获取Token","error_type":"token_empty","print_data":{}}
        #   {"success":false,"code":401,"msg":"Token已过期，请重新获取Token","error_type":"token_expired","print_data":{}}
        # JMS面单token错误:
        #   {"success":false,"code":502,"msg":"极兔Token已过期或无效","error_type":"jms_auth_failed","print_data":{}}
        #   {"success":false,"code":400,"msg":"未配置极兔Token","error_type":"jms_token_missing","print_data":{}}
        if "未配置" in auth_error:
            code = 400
            error_type = "jms_token_missing"
        else:
            code = 502
            error_type = "jms_auth_failed"
        return jsonify_signed({
            "success": False,
            "code": code,
            "msg": auth_error,
            "error_type": error_type,
            "print_data": print_data
        })
    
    return jsonify_signed({
        "success": True,
        "msg": result,
        "print_data": print_data
    })


# ---- 状态查询（合并健康检查）----
@app.route("/api/status", methods=["GET"])
def api_status():
    """系统状态查询（包含健康检查信息）。"""
    acct_svc = get_account_service()
    svc = get_scan_service()

    unprinted = fetch_unprinted_records()
    accounts = acct_svc.all_accounts

    return jsonify_signed({
        "success": True,
        "service": "automatic-scanning-api",
        "status": "running",
        "health": "healthy",
        "scan_count": svc.get_count(),
        "unprinted_count": len(unprinted),
        "account_count": len(accounts),
        "account_sites": list(accounts.keys()),
        "default_account": acct_svc.get_default_site_config(),
        "recent_logs": get_recent_logs(20),
    })


# ---- 健康检查（简化版，向后兼容）----
@app.route("/api/health", methods=["GET"])
def api_health():
    """健康检查（简化版，用于探活）。"""
    return jsonify_signed({"success": True, "service": "automatic-scanning-api", "status": "running", "health": "healthy"})


# ---- 实时日志 (SSE) ----
@app.route("/api/events", methods=["GET"])
def api_events():
    return Response(
        sse_event_stream(),
        mimetype="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no-cache",
        },
    )


# ---- 打印图片生成 ----
@app.route("/api/print/generate", methods=["POST"])
@require_auth_waybill
def api_print_generate():
    data = request.get_json(silent=True) or {}
    
    waybill_id = (data.get("waybill_id") or "").strip()
    if not waybill_id:
        return jsonify_signed({"success": False, "msg": "缺少运单号 waybill_id", "print_data": {}}), 400
    
    print_data = {
        "three_code": (data.get("three_code") or "").strip(),
        "wd_name": (data.get("wd_name") or "").strip(),
        "sjr_name": (data.get("sjr_name") or "").strip(),
        "sjr_phone": (data.get("sjr_phone") or "").strip(),
        "sjr_addr": (data.get("sjr_addr") or "").strip(),
        "jjr_name": (data.get("jjr_name") or "").strip(),
        "jjr_phone": (data.get("jjr_phone") or "").strip(),
        "jjr_addr": (data.get("jjr_addr") or "").strip(),
        "kh_name": (data.get("kh_name") or "").strip(),
        "pjy_name": (data.get("pjy_name") or "").strip(),
        "cz_name": (data.get("cz_name") or "").strip(),
        "cz_date": (data.get("cz_date") or "").strip(),
        "bz": (data.get("bz") or "").strip(),
    }
    
    emit_log(f"🖨️  收到打印图片生成请求: waybill_id={waybill_id}")
    
    try:
        import base64
        import traceback
        
        webskt = WebSkt()
        html = webskt._load_waybill_html_template()
        html = webskt._inject_print_sharpness_css(html)
        html = webskt.apply_print_data_to_html(html, print_data)
        html = webskt.inject_two_code_barcode(html, str(waybill_id))
        img_bytes = webskt.html_to_image(html)
        
        img_base64 = base64.b64encode(img_bytes).decode("ascii")
        
        emit_log(f"✅ 打印图片生成成功，图片大小: {len(img_bytes)} bytes")
        
        return jsonify_signed({
            "success": True,
            "msg": "图片生成成功",
            "waybill_id": waybill_id,
            "image_base64": img_base64,
            "image_size": len(img_bytes),
            "print_data": print_data,
        })
    except Exception as e:
        import traceback
        error_detail = traceback.format_exc()
        emit_log(f"❌ 打印图片生成失败: {e}")
        emit_log(f"❌ 错误详情: {error_detail}")
        return jsonify_signed({
            "success": False,
            "msg": f"图片生成失败: {str(e)}",
            "error_detail": error_detail,
            "waybill_id": waybill_id,
            "print_data": print_data,
        }), 500


# ======================================================================
# 定时清理过期token
# ======================================================================
def schedule_cleanup():
    """定时清理过期token（每小时）。"""
    def cleanup_task():
        auth_service = get_auth_service()
        auth_service.clean_expired_tokens()
        
        timer = threading.Timer(3600, cleanup_task)
        timer.daemon = True
        timer.start()
    
    cleanup_task()


# ======================================================================
# 启动
# ======================================================================
def main() -> None:
    host = os.environ.get("FLASK_HOST", DEFAULT_HOST)
    port = int(os.environ.get("FLASK_PORT", DEFAULT_PORT))

    print("=" * 55)
    print("  自动扫描 API Server 启动中...")
    print(f"  数据库初始化...")
    init_db()
    print(f"  认证服务初始化...")
    get_auth_service()
    print(f"  揽收账号登录...")
    get_account_service().init()
    print(f"  启动定时任务...")
    schedule_cleanup()
    print("=" * 55)
    lan_ip = get_lan_ip()
    print(f"  本机:    http://127.0.0.1:{port}")
    print(f"  局域网:   http://{lan_ip}:{port}")
    print(f"  健康检查: http://127.0.0.1:{port}/api/health")
    print(f"  状态查询: http://127.0.0.1:{port}/api/status")
    print(f"  实时日志: http://127.0.0.1:{port}/api/events")
    print("  登录接口: POST http://127.0.0.1:{port}/api/auth/login")
    print("=" * 55)

    app.run(host=host, port=port, debug=False, threaded=True)


if __name__ == "__main__":
    main()
