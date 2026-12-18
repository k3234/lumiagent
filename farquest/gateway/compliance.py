#!/usr/bin/env python3
"""Compliance/Policy Gate —— SPRC Task 2（第一层硬边界）

职责（对齐 SPRC §3.4 / Appendix A Task 2）：
  - 提供 **provider 合规注册表**：记录每家厂商的部署区域/数据驻留/备案状态/
    提示词策略版本/允许用途，只读，集中一处维护。
  - 每个外部调用在出网关前必须过门：**未登记 model/provider 100% 拒接；
    数据驻留不满足的出域前拦截**，拦截一律落审计日志。

范围边界（避免过度膨胀）：
  - 这里只做「合规模块」——查注册表 + 静态数据敏感度规则，不判定内容是否
    真的包含机密（那属于 Task 6 安全审查模块）。数据类别由调用方经
    data_class 显式声明，本模块据此做 fail-closed 拦截。
  - 不改动 registry/roles/业务路由；仅在既有网关上「加一层闸」。
  - 纯本地判定，零网络调用；不出现任何真实凭据（只查表）。

数据敏感度（升序）：private→pi→secret
  public  公开/可外发内容
  pi      个人敏感信息 / 文本分析（sensitive-PI）
  secret  机密代码 / 密钥 / token（最高，默认只允许留在本地）
铁律：数据驻留不满足即拒，fail-closed——宁可误拦，不冒险出域。
"""
from __future__ import annotations

import json
import os
import time
import uuid
from pathlib import Path
from typing import Dict, List, Optional

# ---- provider 合规注册表（只读事实表，集中维护） -------------------------------
# deployment_region        部署区域
# data_residency          数据驻留（in-country=境内 / overseas=境外 / local=不涉外）
# max_data_class          该 provider 可承载的**最高**数据敏感度
# compliance_status       合规状态：registered(登记)/pending(备案中)/blocked(禁止)
# filing_number           备案号（**占位**，真实编号未获取，不得对外当已备案引用）
# registration_number     登记号（占位同上）
# prompt_policy_version   提示词策略版本（提示升级时须连带版本，防旧策略回放）
# approved_use_cases      登记的允许用途
PROVIDER_COMPLIANCE: Dict[str, dict] = {
    "local": {
        "deployment_region": "local", "data_residency": "local",
        "max_data_class": "secret", "compliance_status": "registered",
        "filing_number": None, "registration_number": "internal-local",
        "prompt_policy_version": "v1", "approved_use_cases": ["router", "guard", "executor", "scan-review"],
    },
    "deepseek": {
        "deployment_region": "cn-mainland", "data_residency": "in-country",
        "max_data_class": "pi", "compliance_status": "registered",  # 国产模型，按已过备案/拟备案登记
        "filing_number": "TBD", "registration_number": "TBD",
        "prompt_policy_version": "v1", "approved_use_cases": ["executor", "verifier"],
    },
    "zhipu": {
        "deployment_region": "cn-mainland", "data_residency": "in-country",
        "max_data_class": "pi", "compliance_status": "registered",
        "filing_number": "TBD", "registration_number": "TBD",
        "prompt_policy_version": "v1", "approved_use_cases": ["executor", "verifier"],
    },
    "aliyun": {
        "deployment_region": "cn-mainland", "data_residency": "in-country",
        "max_data_class": "pi", "compliance_status": "registered",
        "filing_number": "TBD", "registration_number": "TBD",
        "prompt_policy_version": "v1", "approved_use_cases": ["executor", "verifier"],
    },
    "moonshot": {
        "deployment_region": "cn-mainland", "data_residency": "in-country",
        "max_data_class": "pi", "compliance_status": "registered",
        "filing_number": "TBD", "registration_number": "TBD",
        "prompt_policy_version": "v1", "approved_use_cases": ["executor"],
    },
    # 境外：未获授权出域 → 只承载公开数据；传 pi/secret 一律拦截（数据驻留不满足）
    "anthropic": {
        "deployment_region": "global", "data_residency": "overseas",
        "max_data_class": "public", "compliance_status": "registered",
        "filing_number": None, "registration_number": "overseas-opt-in",
        "prompt_policy_version": "v1", "approved_use_cases": ["executor", "verifier"],
    },
    # 扫描/审查配合：默认保守，未显式授权前只承载公开
    "configurable": {
        "deployment_region": "variable", "data_residency": "variable",
        "max_data_class": "public", "compliance_status": "blocked",
        "filing_number": None, "registration_number": None,
        "prompt_policy_version": "v1", "approved_use_cases": [],
    },
}

DATA_SENSITIVITY = {"public": 0, "pi": 1, "secret": 2}


class GateVerdict:
    """过热闸判定结果：allowed/blocked + 原因 + 拦截参考。"""

    __slots__ = ("allowed", "reason", "provider")

    def __init__(self, allowed: bool, reason: str, provider: Optional[str] = None):
        self.allowed = allowed
        self.reason = reason
        self.provider = provider

    def to_dict(self) -> dict:
        return {"allowed": self.allowed, "reason": self.reason, "provider": self.provider}

    def __repr__(self) -> str:  # 便于测试断言
        return f"GateVerdict(allowed={self.allowed}, reason={self.reason!r})"


class ComplianceGate:
    """Compliance/Policy Gate：provider 查表 + 数据敏感度 fail-closed 判定 + 审计落盘。

    用法（网关在选中 model 后、放行前调用）：
        gate = ComplianceGate()          # 可选 audit_path 指定审计文件
        v = gate.evaluate(model_key, data_class="pi")
        if not v.allowed:
            gate.audit(model_key, data_class, v)   # 拦截留审计
            raise HTTPException(...)
    """

    def __init__(self, audit_path: Optional[str] = None, registry=None):
        self._registry = registry  # 注入 registry，便于测试；None 时按需 build
        self._audit_path = audit_path or os.environ.get(
            "COMPLIANCE_AUDIT_PATH",
            str(Path(__file__).resolve().parent.parent.parent / "output" / "compliance_audit.jsonl"),
        )
        self.recent: List[dict] = []  # 内存审计（测试断言用），持久化同入 JSONL

    def _load_registry(self):
        if self._registry is not None:
            return self._registry
        from farquest.models.registry import build_registry
        return build_registry()

    def evaluate(self, model_key_or_provider: str, data_class: str = "public") -> GateVerdict:
        """判定一个模型（registry key，或裸 provider 名）能否在给定数据类别下出网。

        fail-closed 顺序：
          1) 模型/提供方类别不在注册表 → block（未登记 100% 拒接）
          2) provider 合规状态非 registered → block
          3) 数据类别敏感度超过 provider 可承载上限 → block（出域拦截）
          4) 其余 → allowed
        """
        # 先尝试按 registry model key 解析出 provider 卡
        provider, card = self._resolve(model_key_or_provider)
        if card is None:  # 非 registry key，视为裸 provider 名
            provider, card = model_key_or_provider, PROVIDER_COMPLIANCE.get(model_key_or_provider)

        if card is None:
            evidence = self._find_provider(model_key_or_provider)
            if evidence is None:
                # 既不是 registry 模型，也不是登记的 provider → 一律拒
                return GateVerdict(False, "unregistered_provider", provider)

        meta = PROVIDER_COMPLIANCE.get(provider)
        if meta is None:
            return GateVerdict(False, f"provider_not_in_compliance_registry:{provider}", provider)
        if meta.get("compliance_status") != "registered":
            return GateVerdict(False, f"provider_compliance_status:{meta.get('compliance_status')}", provider)

        want = DATA_SENSITIVITY.get(data_class)
        if want is None:
            return GateVerdict(False, f"unknown_data_class:{data_class}", provider)
        cap = DATA_SENSITIVITY.get(meta.get("max_data_class"), 0)
        if want > cap:
            return GateVerdict(
                False, f"data_residency_egress_blocked:data={data_class}>cap={meta.get('max_data_class')}",
                provider,
            )
        return GateVerdict(True, "ok", provider)

    def _resolve(self, key: str):
        """返回 (provider, registry卡 or None)。local 私有模型也走这里。"""
        card = None
        reg = self._load_registry()
        if reg is not None:
            card = reg.get(key) if hasattr(reg, "get") else (reg.get(key) if isinstance(reg, dict) else None)
        if card is not None:
            return card.get("provider"), card
        return key, None

    @staticmethod
    def _find_provider(key: str) -> Optional[str]:
        if key in PROVIDER_COMPLIANCE:
            return key
        return None

    def audit(self, model_key: str, data_class: str, verdict: GateVerdict,
              extra: Optional[dict] = None) -> dict:
        """写一条审计记录（拦截/放行均留痕），返回该记录。"""
        rec = {
            "ts": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "audit_id": uuid.uuid4().hex[:12],
            "model_key": model_key,
            "data_class": data_class,
            "allowed": verdict.allowed,
            "reason": verdict.reason,
            "provider": verdict.provider,
            "trace": extra or {},
        }
        self.recent.append(rec)
        try:
            Path(self._audit_path).parent.mkdir(parents=True, exist_ok=True)
            with open(self._audit_path, "a", encoding="utf-8") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        except OSError:
            pass  # 审计文件不可写不阻断主流程，内存审计已保留
        return rec


def build_gate(**kw) -> ComplianceGate:
    return ComplianceGate(**kw)