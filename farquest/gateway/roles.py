"""模型角色离散化配置（SPRC §3.4 · 不绑死厂商）

铁律：**配置表而非业务代码决定角色 → 模型映射**。
新增/替换模型 = 改本文件（或环境变量覆盖）即被调度选中，业务逻辑零改动。

角色位：
  FAST_MODEL   分类/抽取/改写（性价比主力）
  MAIN_MODEL   常规生成
  STRONG_MODEL 难推理/关键验证（境外需求经远端，敏感数据不出境）
  POLICY_MODEL 安全/合规专项（本地守门实体，只读）

覆盖优先级：环境变量 FARQUEST_ROLE_<角色> > 本表默认值。
环境变量值 = registry 中的模型 key，实现"不改代码换厂商/模型"。
"""
from __future__ import annotations

import os
from typing import Dict

from farquest.models.registry import build_registry

# 默认角色映射（指向 registry 中的模型 key；值为候选，未配 key 也可用，真实调用时才读环境变量）
DEFAULT_MODEL_ROLES: Dict[str, str] = {
    "FAST_MODEL": "deepseek-v4-flash",
    "MAIN_MODEL": "glm",
    "STRONG_MODEL": "claude-sonnet-5",  # ⚠️ 港区不可用：Anthropic 不支持区（含港澳台/中国）且 2025-09 起拒中国主体>50%持股注册；香港落地场景须改选型（如 deepseek-v4-pro）或经新加坡远端代理（敏感数据不出境）
    "POLICY_MODEL": "mark-guard",
}


def resolve_role(role: str) -> str:
    """返回某角色当前应映射到的模型 key（环境变量覆盖优先）。

    例：FARQUEST_ROLE_FAST_MODEL=qwen-cloud 会在不改代码的前提下
    把 FAST_MODEL 切到 Qwen 云端。
    """
    env_val = os.environ.get(f"FARQUEST_ROLE_{role}")
    if env_val:
        return env_val
    if role not in DEFAULT_MODEL_ROLES:
        raise KeyError(f"未知模型角色: {role}（可用: {list(DEFAULT_MODEL_ROLES)})")
    return DEFAULT_MODEL_ROLES[role]


def role_registry() -> Dict[str, dict]:
    """返回 {角色: 模型卡}，供网关/adapter 直接查 base_url/api_model。"""
    reg = build_registry()
    out: Dict[str, dict] = {}
    for role in DEFAULT_MODEL_ROLES:
        model_key = resolve_role(role)
        card = reg.get(model_key)
        if card is None:
            raise ValueError(
                f"角色 {role} 映射的模型 '{model_key}' 未在 registry 中注册。"
                f"请先在 DEFAULT_REGISTRY 注册或修正环境变量 FARQUEST_ROLE_{role}。"
            )
        out[role] = dict(card, key=model_key)
    return out