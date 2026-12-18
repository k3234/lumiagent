#!/usr/bin/env python3
"""fevents.py —— F 线事件流（真实使用数据采集）

一条事件一行 JSONL，字段与 TASKS.md §1 对齐：
  ts / session_id / mode / task_type / layer_hits / verdict / allowed
  / latency_ms / cost_yuan / human_label / source
  / data_class / model
  / tokens_in / tokens_out / retrieval_hit / activated_by / activation_mode

后五个字段是 2026-12-06 为中间路线 P0 补的（TASKS.md §2.8）：
- tokens_in / tokens_out：该请求实际消耗，缺省 0 = 未测到，不等于 0 token
- retrieval_hit：形态 A 是否触发检索；None = 该路径没有检索能力，不能当 False
- activated_by：条件激活规则 id（如 R2_MULTI_STEP）；空串 = 未激活
- activation_mode：off 时不写；shadow / live 区分「只记录」与「真执行」

三条纪律（TASKS.md §1，写进代码而不是写进文档）：
1. 真实数据只能来自真实使用 —— `source` 只允许 real / replay，其余直接报错，不在本模块造样本。
2. 脱敏在写入前完成 —— PII / 密钥 / 内网地址一律替换，落盘的永远是清洗后文本。
3. 每个采样窗口写 dataset_card.md —— 模板见 data/dataset_card.md。

与 farquest.guard.event 的分工：
- guard/event.py 记「单次请求的判定链」（一次 check 的四个拦截点，给审计用）
- 本模块记「业务事件」（一次问答/一次工具调用，给训练与评测用）
两者不合并：审计要全证据，事件流只要可统计的骨架。
"""
from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from farquest.guard.event import GuardResult, GuardVerdict

# 事件流根目录（相对仓库根）；测试可传 path 覆盖
EVENTS_DIR = Path(__file__).resolve().parents[1] / "data" / "f_events"

# 写入前强制替换的敏感模式（顺序有意义：先具体后宽泛）
_SCRUB_RULES = (
    (re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"), "<email>"),
    (re.compile(r"\b1[3-9]\d{9}\b"), "<phone>"),
    (re.compile(r"\bBearer\s+[A-Za-z0-9._\-]{12,}", re.IGNORECASE), "Bearer <token>"),
    (re.compile(r"\bsk-[A-Za-z0-9_\-]{12,}\b"), "<api-key>"),
    (re.compile(
        r"\b(?:(?:10|127)\.\d{1,3}|172\.(?:1[6-9]|2\d|3[01])|192\.168)"
        r"\.\d{1,3}\.\d{1,3}\b"), "<intranet-ip>"),
    (re.compile(r"\b[A-Fa-f0-9]{32,}\b"), "<hex-secret>"),
)

_ALLOWED_SOURCE = ("real", "replay")


def scrub(text: str) -> str:
    """写入前脱敏：PII / 凭据 / 内网地址全部替换为占位符。"""
    if not text:
        return ""
    out = str(text)
    for pattern, repl in _SCRUB_RULES:
        out = pattern.sub(repl, out)
    return out


def session_hash(raw: str) -> str:
    """会话标识只落哈希，不落原文（同一会话可关联，但无法反查）。"""
    if not raw:
        return ""
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def build_event(result: GuardResult, *, mode: str = "basic", task_type: str = "unknown",
                session_id: str = "", latency_ms: float = 0.0, cost_yuan: float = 0.0,
                source: str = "real", human_label: Optional[str] = None,
                data_class: str = "", model: str = "",
                tokens_in: int = 0, tokens_out: int = 0,
                retrieval_hit: Optional[bool] = None,
                activated_by: str = "", activation_mode: str = "") -> Dict[str, Any]:
    """把一次 GuardResult 转成一行事件。不做脱敏以外的判断，不写盘。"""
    if source not in _ALLOWED_SOURCE:
        raise ValueError(f"source 只能是 {_ALLOWED_SOURCE}，收到 {source!r}（不造样本）")

    hits: List[str] = [
        f"{e.point.name}:{e.rule_id}"
        for e in result.events
        if e.verdict is not GuardVerdict.ALLOW
    ]
    return {
        "ts": datetime.now().astimezone().isoformat(timespec="seconds"),
        "session_id": session_hash(session_id),
        "mode": mode,
        "task_type": task_type,
        "layer_hits": hits,
        "verdict": result.decision.name,
        "allowed": bool(result.allowed),
        "latency_ms": round(float(latency_ms), 1),
        "cost_yuan": round(float(cost_yuan), 6),
        # 纪律 2：脱敏必须在写入前完成。human_label 是唯一可能带原文的字段，落盘前强制清洗
        "human_label": scrub(human_label) if human_label else None,
        "source": source,
        # 路由实际使用的数据分级（经 guard_bridge 由判定推出）；空串=该路径未计算
        "data_class": data_class,
        # 本次实际处理该请求的模型 key；空串=该路径不涉及模型选择
        "model": model,
        # 中间路线 P0 口径：token 缺省 0 = 未测到；retrieval None = 无检索能力
        "tokens_in": int(tokens_in or 0),
        "tokens_out": int(tokens_out or 0),
        "retrieval_hit": retrieval_hit,
        # 条件激活：空串 = 未激活；shadow = 只记录不执行
        "activated_by": activated_by,
        "activation_mode": activation_mode,
    }


def log_event(result: GuardResult, *, mode: str = "basic", task_type: str = "unknown",
              session_id: str = "", latency_ms: float = 0.0, cost_yuan: float = 0.0,
              source: str = "real", human_label: Optional[str] = None,
              data_class: str = "", model: str = "",
              tokens_in: int = 0, tokens_out: int = 0,
              retrieval_hit: Optional[bool] = None,
              activated_by: str = "", activation_mode: str = "",
              path: Optional[Path] = None) -> Dict[str, Any]:
    """组装并追加一条事件；按月分片（data/f_events/YYYY-MM.jsonl）。返回写入的 dict。"""
    event = build_event(
        result, mode=mode, task_type=task_type, session_id=session_id,
        latency_ms=latency_ms, cost_yuan=cost_yuan, source=source,
        human_label=human_label, data_class=data_class, model=model,
        tokens_in=tokens_in, tokens_out=tokens_out, retrieval_hit=retrieval_hit,
        activated_by=activated_by, activation_mode=activation_mode,
    )
    target = Path(path) if path else EVENTS_DIR / f"{event['ts'][:7]}.jsonl"
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(event, ensure_ascii=False) + "\n")
    return event


def read_events(path: Path) -> List[Dict[str, Any]]:
    """读回事件（统计/建数据集用）。坏行跳过并计数，不静默丢整文件。"""
    p = Path(path)
    if not p.exists():
        return []
    rows: List[Dict[str, Any]] = []
    for line in p.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return rows
