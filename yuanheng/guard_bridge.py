#!/usr/bin/env python3
"""guard_bridge.py —— 把网关判定翻译成路由约束（F 线方向一第 2 件）

分工：farquest.guard 负责「能不能发」，yuanheng.router 负责「发给谁」。
本模块是两者之间唯一的翻译层，避免 router 直接依赖网关实现细节。

规则（永远取更严的一方，调用方声明的分级不会被放宽）：

  网关判定   路由用的数据分级
  ALLOW      沿用调用方声明的分级
  REVIEW     internal
  RESTRICT   secret（强制留在本地）
  BLOCK      secret（调用方应直接返回，不该继续路由）
  未知判定   secret（fail-closed）
"""
from __future__ import annotations

__version__ = "0.1.0"

# 分级序号：越小越封闭
_RANK = {"secret": 0, "internal": 1, "public": 2}

# ALLOW 用 None 表示「不额外收紧，沿用声明值」
_MAP = {"ALLOW": None, "REVIEW": "internal", "RESTRICT": "secret", "BLOCK": "secret"}


def rank(data_class: str) -> int:
    """分级序号；未知分级按 0（最严）。"""
    return _RANK.get(data_class, 0)


def stricter(a: str, b: str) -> str:
    """返回两者中更封闭的那个。"""
    return a if rank(a) <= rank(b) else b


def data_class_for(verdict: str, declared: str = "public") -> str:
    """网关判定 + 调用方声明的分级 → 实际传给 rank_models 的分级。"""
    if verdict not in _MAP:
        return "secret"
    mapped = _MAP[verdict]
    if mapped is None:
        return declared
    return stricter(mapped, declared)
