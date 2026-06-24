"""
事件总线：业务层 → 日志队列 → SSE 推送前端。

Usage:
    from services.event_bus import emit_log
    emit_log("扫描成功：JT1234567890123")
"""

from __future__ import annotations

import datetime
import queue
import threading
from typing import Any, Dict, Generator, Optional

# SSE 推送用的全局队列
_event_queue: queue.Queue = queue.Queue()

# 保留一份最近日志（供 /api/status 查询）
_recent_logs: list[Dict[str, str]] = []
_recent_logs_lock = threading.Lock()
_MAX_RECENT = 200


def emit_log(msg: str) -> None:
    """向事件队列发送一条日志。线程安全。"""
    item = {
        "time": datetime.datetime.now().strftime("%H:%M:%S"),
        "msg": msg,
    }
    _event_queue.put(item)
    with _recent_logs_lock:
        _recent_logs.append(item)
        if len(_recent_logs) > _MAX_RECENT:
            _recent_logs[:] = _recent_logs[-_MAX_RECENT:]


def get_recent_logs(limit: int = 50) -> list[Dict[str, str]]:
    """获取最近日志（供状态查询）。"""
    with _recent_logs_lock:
        return list(_recent_logs[-limit:])


def sse_event_stream(timeout: int = 15) -> Generator[str, None, None]:
    """SSE 事件流生成器，供 Flask Response 使用。"""
    import json
    while True:
        try:
            item = _event_queue.get(timeout=timeout)
            yield f"data: {json.dumps(item, ensure_ascii=False)}\n\n"
        except queue.Empty:
            yield f"data: {json.dumps({'type': 'ping'})}\n\n"