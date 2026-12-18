"""yuanheng/model_probe.py — 模型连接测试与可达记录

只测两件事，不做真实推理（避免探测本身产生费用）：
  1. 主机/端点是否可达：本地 GET {base}/api/tags；云端 GET 域名根（任何 HTTP 响应都算活着）
  2. 是否配了 key 环境变量：只看变量名是否存在，绝不读取或落盘变量值

记录写 `data/model_reachability.jsonl`，一行一次探测。
纪律：记录只含模型名/类型/可达/耗时，不写 URL、IP、凭据。
"""

from __future__ import annotations

import json
import os
import time
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit

import requests

__version__ = "0.1.1"  # 2026-12-05：落盘失败不阻断可达性探测

RECORD_PATH = Path(__file__).resolve().parents[1] / "data" / "model_reachability.jsonl"
DEFAULT_TTL_S = 60.0


def probe_target(info):
    """探测地址：本地走 Ollama 标签接口，云端只看域名根是否响应"""
    url = info.get("api_url", "")
    if info.get("type") == "cloud":
        parts = urlsplit(url)
        return f"{parts.scheme}://{parts.netloc}"
    base = url.rsplit("/api/", 1)[0] if "/api/" in url else url
    return base.rstrip("/") + "/api/tags"


def probe_model(info, timeout=2.0, http_get=None):
    """测一个模型条目；返回可直接写入事件流的一行 dict"""
    getter = http_get or requests.get
    local = info.get("type") != "cloud"
    t0 = time.perf_counter()
    reachable = False
    detail = ""
    try:
        resp = getter(probe_target(info), timeout=timeout)
        status = getattr(resp, "status_code", None)
        # 本地必须 200 才算 Ollama 活着；云端有任何 HTTP 响应就说明主机可达
        reachable = status == 200 if local else status is not None
        detail = f"status={status}"
    except Exception as exc:
        detail = type(exc).__name__
    latency_ms = round((time.perf_counter() - t0) * 1000, 2)

    env_name = info.get("api_key_env")
    return {
        "ts": datetime.now().astimezone().isoformat(timespec="seconds"),
        "name": info.get("name", ""),
        "type": info.get("type", "local"),
        "reachable": reachable,
        "latency_ms": latency_ms,
        "auth_configured": (bool(os.environ.get(env_name)) if env_name else None),
        "detail": detail,
    }


def record_probes(rows, path=None):
    """追加写可达记录；返回落盘路径"""
    target = Path(path) if path else RECORD_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("a", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    return target


class ReachabilityCache:
    """带 TTL 的可达性缓存：同一分钟内多次编排只探测一轮"""

    def __init__(self, ttl=DEFAULT_TTL_S, path=None, http_get=None):
        self.ttl = ttl
        self.path = path
        self.http_get = http_get
        self._at = 0.0
        self._rows = []

    def probe(self, models, force=False):
        now = time.time()
        if not force and self._rows and now - self._at < self.ttl:
            return list(self._rows)
        rows = [probe_model(m, http_get=self.http_get) for m in models]
        try:
            record_probes(rows, self.path)
        except Exception:
            pass  # 记录失败只影响数据积累，不得阻断编排
        self._rows = rows
        self._at = now
        return list(rows)

    @staticmethod
    def usable(rows):
        """准入条件：可达，且（本地 或 已配 key）。返回模型名列表，保持原顺序。"""
        return [
            r["name"] for r in rows
            if r.get("reachable") and r.get("auth_configured") is not False
        ]
