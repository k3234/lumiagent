"""yuanheng/guard_policy.py — 网关失败时的分层策略

三档，全部保留，按场景选：
    strict   高危场景：失败即拒绝（fail-closed）
    balanced 默认：失败按 secret 处理，只准本地（分级 fail-closed）
    open     低风险场景：失败放行（fail-open，保留原行为）

选择方式：环境变量 YUANHENG_GUARD_POLICY；非法值回落到 balanced。
"""

from __future__ import annotations

import os

__version__ = "0.2.0"  # 2026-12-06：新增 set_mode（CLI /guard 切换，进程内生效）

MODES = {"strict": "deny", "balanced": "secret", "open": "allow"}
DEFAULT_MODE = "balanced"


def mode():
    """当前策略名；未设置或非法值用 balanced"""
    raw = (os.environ.get("YUANHENG_GUARD_POLICY") or DEFAULT_MODE).strip().lower()
    return raw if raw in MODES else DEFAULT_MODE


def on_guard_error(mode_name=None):
    """网关不可用时的动作：deny / secret / allow"""
    return MODES.get(mode_name or mode(), MODES[DEFAULT_MODE])


def set_mode(name):
    """切换策略并写入环境变量（仅当前进程生效）；非法名返回 False 且不改动"""
    key = (name or "").strip().lower()
    if key not in MODES:
        return False
    os.environ["YUANHENG_GUARD_POLICY"] = key
    return True
