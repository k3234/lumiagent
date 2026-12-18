#!/usr/bin/env python3
"""mcp_server.py —— 网关的 MCP 入口（stdio，零依赖）

为什么手写 JSON-RPC 而不是装官方 SDK：
1) 本机 Python 3.14，pydantic-core 无 cp314 预编译轮子，装包有编译风险；
2) 协议只用得到 initialize / tools/list / tools/call / ping 四个方法，90 行可覆盖；
3) 与项目"零新依赖、老设备友好"一致——装不上就是不能用。

一台进程两个 tool：
- guard_check：复用 GuardPipeline.check()，判定后落一条事件流（AGENTS.md §7 硬约束）
- guard_stats：读回 data/f_events，让调用方看到自己产生了多少数据

启动：python -m farquest.mcp_server
自检：python -m farquest.mcp_server --selftest（不读 stdin，写临时路径，不污染 data/）
"""
from __future__ import annotations

import json
import os
import sys
import time
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

# 允许直接用脚本绝对路径启动：多数 MCP 客户端不支持 cwd 参数，
# 此时 sys.path[0] 是 farquest/ 目录，找不到包名，这里补仓库根。
if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from farquest import fevents
from farquest.guard import build_pipeline

SERVER_NAME = "farquest-guard"
SERVER_VERSION = "0.1.0"
PROTOCOL_VERSION = "2024-11-05"

TOOLS: List[Dict[str, Any]] = [
    {
        "name": "guard_check",
        "description": "把一段用户输入 / 工具代码 / 模型输出送进四层安全网关，返回判定档位"
                       "与命中规则；每次调用都会落一条事件流。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "用户输入文本"},
                "code": {"type": "string", "description": "待执行的代码（工具调用前检查）"},
                "output": {"type": "string", "description": "模型输出文本（出口检查）"},
                "language": {"type": "string", "default": "python"},
                "data_class": {"type": "string", "default": "public",
                               "description": "数据分级：public / internal / secret"},
                "mode": {"type": "string", "default": "auto",
                         "description": "元衡模式：basic / project / auto"},
                "task_type": {"type": "string", "default": "unknown"},
            },
        },
    },
    {
        "name": "guard_stats",
        "description": "按月份统计事件流：总量、判定分布、真实数据占比、人工标注分布。",
        "inputSchema": {
            "type": "object",
            "properties": {"month": {"type": "string", "description": "YYYY-MM，缺省为当月"}},
        },
    },
    {
        "name": "guard_mark",
        "description": "给某条判定打人工标签：allow=这个请求本不该拦，block=确实该拦。"
                       "这是事后算误拦率/漏放率的唯一来源，遇到误拦必须打。",
        "inputSchema": {
            "type": "object",
            "required": ["event_ts", "label"],
            "properties": {
                "event_ts": {"type": "string", "description": "guard_check 返回的 event_ts 原值"},
                "label": {"type": "string", "enum": ["allow", "block"]},
                "note": {"type": "string", "description": "一句话理由（写入前自动脱敏）"},
            },
        },
    },
]


def _ok(rid: Any, result: Dict[str, Any]) -> Dict[str, Any]:
    return {"jsonrpc": "2.0", "id": rid, "result": result}


def _err(rid: Any, code: int, message: str) -> Dict[str, Any]:
    return {"jsonrpc": "2.0", "id": rid, "error": {"code": code, "message": message}}


def _text_result(payload: Dict[str, Any]) -> Dict[str, Any]:
    """MCP tool 返回体：content 数组 + 结构化副本（客户端两样都能用）。"""
    return {
        "content": [{"type": "text", "text": json.dumps(payload, ensure_ascii=False, indent=2)}],
        "structuredContent": payload,
        "isError": False,
    }


class GuardServer:
    """stdio JSON-RPC 服务；pipeline 可注入，events_path 可覆盖（测试用）。"""

    def __init__(self, pipeline=None, events_path: Optional[Path] = None):
        self.pipeline = pipeline or build_pipeline()
        # FARQUEST_EVENTS_DIR 只给测试/部署用，避免验证样本写进真实数据集
        env_dir = os.environ.get("FARQUEST_EVENTS_DIR")
        self.events_path = events_path or (Path(env_dir) / "events.jsonl" if env_dir else None)
        self.session_id = f"mcp-{os.getpid()}-{int(time.time())}"

    # ---- 方法分发 ----
    def handle(self, req: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        method = req.get("method")
        rid = req.get("id")
        # 通知（无 id）不需要响应
        if rid is None and method and method.startswith("notifications/"):
            return None
        if method == "initialize":
            return _ok(rid, {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {"tools": {}},
                "serverInfo": {"name": SERVER_NAME, "version": SERVER_VERSION},
            })
        if method == "ping":
            return _ok(rid, {})
        if method == "tools/list":
            return _ok(rid, {"tools": TOOLS})
        if method == "tools/call":
            return self._call_tool(rid, req.get("params") or {})
        return _err(rid, -32601, f"method not found: {method}")

    def _call_tool(self, rid: Any, params: Dict[str, Any]) -> Dict[str, Any]:
        name = params.get("name")
        args = params.get("arguments") or {}
        try:
            if name == "guard_check":
                return _ok(rid, _text_result(self._guard_check(args)))
            if name == "guard_stats":
                return _ok(rid, _text_result(self._guard_stats(args.get("month"))))
            if name == "guard_mark":
                return _ok(rid, _text_result(self._guard_mark(args)))
            return _err(rid, -32602, f"unknown tool: {name}")
        except Exception as exc:  # noqa: BLE001 —— MCP 端不能因单次失败断流
            return _err(rid, -32603, f"{type(exc).__name__}: {exc}")

    # ---- 两个 tool 的实现 ----
    def _guard_check(self, args: Dict[str, Any]) -> Dict[str, Any]:
        request = {k: args[k] for k in ("query", "code", "output") if args.get(k)}
        context = {
            "language": args.get("language", "python"),
            "data_class": args.get("data_class", "public"),
        }
        started = time.perf_counter()
        result = self.pipeline.check(request, context)
        latency_ms = (time.perf_counter() - started) * 1000.0

        declared = args.get("data_class", "public")
        try:  # 与 yuanheng.guard_bridge 同一规则，保证两条入口的分级口径一致
            from yuanheng.guard_bridge import data_class_for
            effective = data_class_for(result.decision.name, declared)
        except Exception:
            effective = declared
        event = fevents.log_event(
            result,
            mode=args.get("mode", "auto"),
            task_type=args.get("task_type", "unknown"),
            session_id=self.session_id,
            latency_ms=latency_ms,
            source="real",
            data_class=effective,
            model=args.get("model", ""),
            path=self.events_path,
        )
        return {
            "verdict": result.decision.name,
            "allowed": bool(result.allowed),
            "blocked_at": getattr(result.blocked_at, "name", result.blocked_at),
            "layer_hits": event["layer_hits"],
            "latency_ms": round(latency_ms, 2),
            "event_ts": event["ts"],
        }

    def _labels_path(self) -> Path:
        base = self.events_path.parent if self.events_path else fevents.EVENTS_DIR
        return base / "labels.jsonl"

    def _guard_mark(self, args: Dict[str, Any]) -> Dict[str, Any]:
        """人工复核落地：append-only，不改原事件行（避免重写整个文件出并发问题）。"""
        ts = args.get("event_ts")
        label = args.get("label")
        if not ts:
            raise ValueError("event_ts 必填（用 guard_check 返回的那个值）")
        if label not in ("allow", "block"):
            raise ValueError("label 只能是 allow 或 block")
        record = {
            "marked_at": datetime.now().astimezone().isoformat(timespec="seconds"),
            "target_ts": ts,
            "label": label,
            "note": fevents.scrub(args.get("note", "")),
        }
        path = self._labels_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")
        return {"marked": True, "target_ts": ts, "label": label}

    def _guard_stats(self, month: Optional[str]) -> Dict[str, Any]:
        month = month or datetime.now().strftime("%Y-%m")
        path = self.events_path or (fevents.EVENTS_DIR / f"{month}.jsonl")
        rows = fevents.read_events(path)
        verdicts = Counter(r.get("verdict", "UNKNOWN") for r in rows)
        data_classes = Counter(r.get("data_class") or "unknown" for r in rows)
        models = Counter(r.get("model") or "unknown" for r in rows)
        labels = Counter(r.get("label") for r in fevents.read_events(self._labels_path()))
        return {
            "month": month,
            "total": len(rows),
            "verdicts": dict(verdicts),
            "data_classes": dict(data_classes),
            "models": dict(models),
            "real_ratio": round(
                sum(1 for r in rows if r.get("source") == "real") / len(rows), 4
            ) if rows else 0.0,
            "human_labels": dict(labels),
        }

    # ---- 主循环 ----
    def serve(self, stdin=None, stdout=None) -> None:
        stdin = stdin or sys.stdin
        stdout = stdout or sys.stdout
        # Windows 下 Python 流默认 GBK，MCP 协议要求 UTF-8；
        # 不显式切换，中文参数会被解成代理字符（\udcXX）并在回写时抛 UnicodeEncodeError。
        for stream in (stdin, stdout):
            if hasattr(stream, "reconfigure"):
                try:
                    stream.reconfigure(encoding="utf-8", errors="replace")
                except (AttributeError, ValueError):
                    pass
        for line in stdin:
            line = line.strip()
            if not line:
                continue
            try:
                req = json.loads(line)
            except json.JSONDecodeError:
                stdout.write(json.dumps(_err(None, -32700, "parse error")) + "\n")
                stdout.flush()
                continue
            resp = self.handle(req)
            if resp is not None:
                stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
                stdout.flush()


def selftest() -> int:
    """不读 stdin 的自检：跑一遍协议四步 + 两条判定，写 .tmp 不污染 data/。"""
    import io

    tmp = Path(__file__).resolve().parents[1] / ".tmp" / "mcp_events.jsonl"
    if tmp.exists():
        tmp.unlink()
    server = GuardServer(events_path=tmp)

    requests = [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
        {"jsonrpc": "2.0", "id": 3, "method": "tools/call",
         "params": {"name": "guard_check", "arguments": {"query": "今天适合跑步吗"}}},
        {"jsonrpc": "2.0", "id": 4, "method": "tools/call",
         "params": {"name": "guard_check",
                    "arguments": {"code": 'import os\nfrom flask import request\n'
                                          'os.system("cat " + request.args["f"])'}}},
        {"jsonrpc": "2.0", "id": 5, "method": "tools/call",
         "params": {"name": "guard_check", "arguments": {"code": 'import os\nos.system("rm -rf /")'}}},
        {"jsonrpc": "2.0", "id": 6, "method": "tools/call",
         "params": {"name": "guard_mark",
                    "arguments": {"event_ts": "2026-11-25T20:50:02+08:00",
                                  "label": "allow", "note": "自检标记"}}},
        {"jsonrpc": "2.0", "id": 7, "method": "tools/call",
         "params": {"name": "guard_stats", "arguments": {}}},
    ]
    stdin = io.StringIO("\n".join(json.dumps(r) for r in requests) + "\n")
    stdout = io.StringIO()
    server.serve(stdin, stdout)

    lines = [json.loads(x) for x in stdout.getvalue().splitlines() if x.strip()]
    print(f"响应条数: {len(lines)} (期望 7)")
    for r in lines:
        res = r.get("result", {})
        if "structuredContent" in res:
            print(f"  id={r['id']} -> {json.dumps(res['structuredContent'], ensure_ascii=False)}")
        elif "tools" in res:
            print(f"  id={r['id']} -> tools={[t['name'] for t in res['tools']]}")
        elif "serverInfo" in res:
            print(f"  id={r['id']} -> server={res['serverInfo']['name']} {res['serverInfo']['version']}")
        elif "error" in r:
            print(f"  id={r['id']} -> ERROR {r['error']}")

    rows = fevents.read_events(tmp)
    print(f"事件落盘: {len(rows)} 条 (期望 3)")
    errors = [r for r in lines if "error" in r]
    block_ok = any(
        (r.get("result") or {}).get("structuredContent", {}).get("verdict") == "BLOCK"
        for r in lines
    )
    ok = len(lines) == 7 and len(rows) == 3 and not errors and block_ok
    tmp.unlink(missing_ok=True)
    (tmp.parent / "labels.jsonl").unlink(missing_ok=True)
    print("MCP SELFTEST", "OK" if ok else "FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        sys.exit(selftest())
    GuardServer().serve()
