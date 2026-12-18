"""Farquest 网关路由器 — 权威模型分配规则表（L0 架构）

设计动机（V8 准确率分析）：
- 真实标签中 target_model = f(domain, complexity) 是确定性映射（10400 条训练样本零冲突）
- 但提示词里的"模型分配规则"与实际标签存在 40.5% 的冲突（multimodal 应 GLM 却标 Claude、
  moderate 在部分 domain 标本地模型等），模型被两套互相矛盾的学习信号拉扯，
  导致 target_model 字段独立准确率仅 43.5%
- 结论：target_model 不该让模型学，而应由本规则表在后处理阶段权威生成。
  判定(domain/complexity)与映射(target_model)解耦，是纯函数、0 重训成本。

单一权威来源：产品业务意图。
本表同时修正了旧提示词/旧标签中的不一致（含本地模型命名差异）。
"""
from __future__ import annotations

from typing import Dict, Optional

# 提示词输出里出现过的"本地模型"命名有两种（qwen2.5-1.5b / qwen2.5-3b-q4），
# 统一为业务权威值，消除歧义。
LOCAL_MODEL = "qwen2.5-3b-q4"

# 多模态任务无论复杂度，一律走多模态专用模型
MULTIMODAL_MODEL = "glm-5.3-flash"

# domain 无关、按复杂度分配
_COMPLEXITY_MODEL: Dict[str, str] = {
    "trivial": LOCAL_MODEL,
    "simple": LOCAL_MODEL,
    "moderate": "deepseek-v4-flash",
    "complex": "deepseek-v4-pro",
    "very_complex": "claude-sonnet-5",
}

VALID_DOMAINS = {"code", "analysis", "creation", "tool", "conversation", "multimodal"}
VALID_COMPLEXITY = set(_COMPLEXITY_MODEL)


def resolve_target_model(domain: Optional[str], complexity: Optional[str]) -> Optional[str]:
    """根据 domain + complexity 查表返回权威 target_model。

    返回 None 表示输入字段无效/无法映射（调用方可回退规则引擎）。
    判定与映射解耦：本函数只承担确定性查表，不做任何语义判断。
    """
    if domain not in VALID_DOMAINS:
        return None
    if domain == "multimodal":
        return MULTIMODAL_MODEL
    if complexity not in _COMPLEXITY_MODEL:
        return None
    return _COMPLEXITY_MODEL[complexity]