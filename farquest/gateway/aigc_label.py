#!/usr/bin/env python3
"""AIGC 标识预留 —— SPRC Task 10（生成合成内容标识能力 + 备案登记台账）

定位（对齐《人工智能生成合成内容标识办法》的义务方向，能力先行、按需启用）：
  - 显式标识：生成文本尾部附加"AI 生成"提示（公众展示场景的义务位）
  - 隐式标识：生成事件元数据携带来源信息（model/trace_id/时间戳），随审计落盘
  - 备案登记台账：每次 AIGC 能力启用/变更追加登记，JSONL 留痕可回查

服务边界（验收硬要求）：
  SERVICE_SCOPE = "internal-prototype"，PUBLIC_SERVICE = False ——
  本项目当前是内部原型，**不承诺公众服务**；显式标识默认不启用，
  转公众服务时需显式置 PUBLIC_SERVICE = True 并同步台账登记。

范围边界（避免过度膨胀）：
  - 只做"标识能力 + 台账"两件事；不做内容检测（判断某文本是否 AIGC 属 V2）。
  - 纯本地写文件，零网络；台账默认落 output/（运行产物，不入 git）。
"""
from __future__ import annotations

import json
import os
import time
import uuid
from pathlib import Path
from typing import List, Optional

# ---- 服务边界与标识文案（集中一处，公众化时只改这里） --------------------------
SERVICE_SCOPE = "internal-prototype"     # 内部原型：不承诺公众服务
PUBLIC_SERVICE = False                   # 转公众服务前必须显式改 True 并登记台账
EXPLICIT_LABEL = "本内容由人工智能生成（AIGC）"
LABEL_VERSION = "v1"                     # 标识文案版本（文案变更须连带版本，防旧标识回放）


def _default_registry_path() -> Path:
    env = os.environ.get("AIGC_REGISTRY_PATH")
    if env:
        return Path(env)
    return Path(__file__).resolve().parent.parent.parent / "output" / "aigc_registry.jsonl"


def append_explicit_label(text: str, enabled: Optional[bool] = None) -> str:
    """显式标识：文本尾部附加 AIGC 提示。

    enabled 缺省跟随 PUBLIC_SERVICE——内部原型默认不加（能力就位、按需启用），
    调用方可显式传 True 强制加标（如演示公众形态时）。
    """
    if enabled is None:
        enabled = PUBLIC_SERVICE
    if not enabled:
        return text
    if not text:
        return EXPLICIT_LABEL
    return f"{text}\n\n{EXPLICIT_LABEL}"


def implicit_label(model: str, trace_id: Optional[str] = None,
                   **extra) -> dict:
    """隐式标识：生成一条随事件落盘的来源元数据块（不改动正文本身）。"""
    return {
        "aigc": True,
        "label_version": LABEL_VERSION,
        "service_scope": SERVICE_SCOPE,
        "model": model,
        "trace_id": trace_id or uuid.uuid4().hex[:12],
        "ts": time.strftime("%Y-%m-%dT%H:%M:%S"),
        **extra,
    }


def register_record(model: str, trace_id: Optional[str] = None,
                    note: str = "", path: Optional[Path] = None) -> dict:
    """备案登记台账：追加一条 AIGC 能力启用/使用登记（JSONL 留痕）。"""
    rec = implicit_label(model, trace_id)
    rec["note"] = note
    target = path or _default_registry_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    with open(target, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return rec


def load_records(path: Optional[Path] = None) -> List[dict]:
    """读回台账全部登记（坏行跳过并打印——审计文件宁缺勿断）。"""
    target = path or _default_registry_path()
    if not target.exists():
        return []
    records = []
    with open(target, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                records.append(json.loads(line))
            except json.JSONDecodeError as e:
                print(f"[台账告警] {target.name} 存在坏行，已跳过: {e}")
    return records
