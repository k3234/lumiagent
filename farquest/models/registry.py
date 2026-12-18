#!/usr/bin/env python3
"""模型注册表：统一定义第二/三/四层涉及的外部模型元数据。

铁律（对齐 rules/tech-constitution.md「模型无关」）：
- 任何外部模型的差异（endpoint / 模型名 / 隐私档 / 调用形态）都集中在这里，
  调度逻辑（routing/rules.py 查表、dispatcher 调用）不得硬编码某家厂商专属分支。
- 这里只声明「能调什么」与「适配参数」；**不在这里发生真实网络调用**。
  真实调用统一由调用方经 security_meta（guard）约束后发起。

字段说明：
  name          显示名
  provider      厂商/来源
  base_url      厂商 OpenAI 兼容端点（一律使用公开官方域名，禁止内网/本机 IP）
  api_model     发给对方 API 的模型标识（与对方网关一致）
  auth_ref      读取 API Key 的环境变量名（只存名字，绝不存真实凭据/明文 Key）
  extra_body    厂商差异请求体（如 DeepSeek thinking 开关：flash 关 / pro 开）；adapter 统一合并，
                调用方显式传参优先，避免厂商分支散落进调用逻辑
  latency_class 延迟档（low/medium/high），供 router 与其执行类预算对齐
  privacy_class public|cloud_low|cloud_high|local
                public=可外发公开代码；cloud_low=仅为文本分析；local=不出本机
  default_target  是否作为 resolve_target_model 的默认目标
  role         该模型在 Farquest 中的职责（router/planner/executor/guard/scan-review）
"""
import json
from pathlib import Path
from typing import Dict, List, Optional

DEFAULT_REGISTRY = {
    # 第四层守门 · 本地小模型（产品核心，零网络）
    "mark-router": {
        "name": "Mark-Router", "provider": "local", "base_url": "local",
        "api_model": "gateway-router-v8-1.5b", "auth_ref": None,
        "latency_class": "low", "privacy_class": "local",
        "default_target": True, "role": "router",
        "note": "V8 1.5B + LoRA 路由判定（domain/complexity）",
    },
    "mark-guard": {
        "name": "Mark-Guard", "provider": "local", "base_url": "local",
        "api_model": "gateway-guard-1.5b", "auth_ref": None,
        "latency_class": "low", "privacy_class": "local",
        "default_target": False, "role": "guard",
        "note": "守门分级 / 解释 / 证据绑定（V11 起由规则兜底）",
    },
    "qwen-local": {
        "name": "Qwen local", "provider": "local", "base_url": "local",
        "api_model": "qwen2.5-1.5b", "auth_ref": None,
        "latency_class": "low", "privacy_class": "local",
        "default_target": True, "role": "executor",
        "note": "本地离线低配主力",
    },
    # 第二层主力 · DeepSeek（OpenAI 兼容）
    "deepseek-v4-flash": {
        "name": "DeepSeek V4 Flash", "provider": "deepseek",
        "base_url": "https://api.deepseek.com/v1", "auth_ref": "DEEPSEEK_API_KEY",
        "api_model": "deepseek-v4-flash",   # 官方模型名（2026-10-10 定价页核实）；deepseek-chat 别名已于 2026-07-24 弃用
        "latency_class": "low", "privacy_class": "cloud_low",
        "default_target": True, "role": "executor",
        "extra_body": {"thinking": {"type": "disabled"}},
        "note": "非对称 MoE / 1M 上下文，性价比主力（FAST_MODEL 候选）；官方默认思考模式，直答须显式 thinking disabled",
    },
    "deepseek-v4-pro": {
        "name": "DeepSeek V4 Pro", "provider": "deepseek",
        "base_url": "https://api.deepseek.com/v1", "auth_ref": "DEEPSEEK_API_KEY",
        "api_model": "deepseek-v4-pro",   # 官方模型名（2026-10-10 定价页核实）
        "latency_class": "high", "privacy_class": "cloud_low",
        "default_target": False, "role": "executor",
        "extra_body": {"thinking": {"type": "enabled"}},
        "note": "旗舰质量（MAIN/STRONG_MODEL 候选）；保留官方思考模式——实测关闭思考后 7 道多步数值题判错、开启后 7/7 通过（A/B 探针，延迟 2.1–4.2s 仍满足 p50<10s）",
    },
    # 第二层主力 · GLM（OpenAI 兼容，中文增强）
    "glm": {
        "name": "GLM-5.3-Flash", "provider": "zhipu",
        "base_url": "https://open.bigmodel.cn/api/paas/v4", "auth_ref": "ZHIPU_API_KEY",
        "api_model": "glm-5.3-flash", "latency_class": "medium", "privacy_class": "cloud_low",
        "default_target": True, "role": "executor",
        "note": "第二层多模态/通用备用（MAIN_MODEL 候选）；项目经官方赠送的 glm-5.3-flash 专属资源包调用，与 pricing.py 计价口径一致",
    },
    # Qwen 云端（OpenAI 兼容，DashScope）
    "qwen-cloud": {
        "name": "Qwen Cloud", "provider": "aliyun",
        "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "auth_ref": "DASHSCOPE_API_KEY",
        "api_model": "qwen-max", "latency_class": "medium", "privacy_class": "cloud_low",
        "default_target": False, "role": "executor",
        "note": "Qwen 云端主力（FAST/MAIN_MODEL 候选），OpenAI 兼容",
    },
    "kimi": {
        "name": "Kimi(Moonshot)", "provider": "moonshot",
        "base_url": "https://api.moonshot.cn/v1", "auth_ref": "MOONSHOT_API_KEY",
        "api_model": "kimi-k2", "latency_class": "medium", "privacy_class": "cloud_low",
        "default_target": True, "role": "executor",
        "note": "第二层通用备用",
    },
    # 强模型 · 境外需求经远端（STRONG_MODEL 候选；Anthropic 端点）
    "claude-sonnet-5": {
        "name": "Claude Sonnet 5", "provider": "anthropic",
        "base_url": "https://api.anthropic.com/v1", "auth_ref": "ANTHROPIC_API_KEY",
        "api_model": "claude-sonnet-5", "latency_class": "high", "privacy_class": "cloud_high",
        "default_target": False, "role": "executor",
        "note": "强推理；境外需求必须经新加坡远端代理，敏感数据不出境",
    },
    # 扫描/审查配合模型（可选，显式授权下用于 L3 语义复查）
    "scan-review": {
        "name": "Scan Review", "provider": "configurable", "base_url": "local",
        "api_model": None, "auth_ref": None,
        "latency_class": "high", "privacy_class": "cloud_high",
        "default_target": False, "role": "scan-review",
        "note": "L3 强模型复查（需显式授权+数据不出域红线），默认由 L1/L2 本地完成",
    },
}


class Registry:
    """模型注册表；支持 load/save、按 role 或 name 查询。纯配置，不发起网络调用。"""

    def __init__(self, data: Optional[Dict] = None):
        self._models = dict(DEFAULT_REGISTRY if data is None else data)

    # ---- 查询 ----
    def get(self, key: str) -> Optional[dict]:
        return self._models.get(key)

    def all(self) -> Dict[str, dict]:
        return dict(self._models)

    def by_role(self, role: str) -> Dict[str, dict]:
        return {k: v for k, v in self._models.items() if v.get("role") == role}

    def default_targets(self) -> List[str]:
        return [k for k, v in self._models.items() if v.get("default_target")]

    # ---- 持久化 ----
    def save(self, path: str) -> None:
        Path(path).write_text(json.dumps(self._models, ensure_ascii=False, indent=2),
                              encoding="utf-8")

    @classmethod
    def load(cls, path: str) -> "Registry":
        p = Path(path)
        if not p.exists():
            return cls()
        return cls(json.loads(p.read_text(encoding="utf-8")))


DEFAULT_REGISTRY_JSON = json.dumps(DEFAULT_REGISTRY, ensure_ascii=False, indent=2)


def build_registry() -> Registry:
    return Registry()