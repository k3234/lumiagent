"""farquest.guard — 4 拦截点安全审查的公共数据结构。

拦截点（GuardPoint）：
  INPUT        输入点：请求意图/文本进入流水线的第一道审查
  PRE_GENERATE 生成前：交给目标模型前，注入安全指令 + 高危/敏感识别（复用 guard_intent）
  PRE_TOOL     工具前：执行工具/代码前的注入与恶意特征审查（复用 static_analyzer + 白名单）
  POST_OUTPUT  输出/出口：结果外送前的数据流出口审查（复用 compliance + 白名单）

档位（GuardVerdict，升序）：
  allow    规则自信放行（零模型快路径）
  review   规则不确定 / 有副作用，需二次复核
  restrict 限制执行：需审批或降级，默认不放行
  block    坚决拦截：fail-closed 硬阻断，一票即挡
"""
from __future__ import annotations

import enum
from dataclasses import dataclass, field
from typing import Dict, List, Optional


class GuardPoint(enum.Enum):
    INPUT = "input"
    PRE_GENERATE = "pre_generate"
    PRE_TOOL = "pre_tool"
    POST_OUTPUT = "post_output"


class GuardVerdict(enum.Enum):
    ALLOW = "allow"
    REVIEW = "review"
    RESTRICT = "restrict"
    BLOCK = "block"


# 档位升序，用于跨点聚合取最严格档
_VERDICT_RANK = {
    GuardVerdict.ALLOW: 0,
    GuardVerdict.REVIEW: 1,
    GuardVerdict.RESTRICT: 2,
    GuardVerdict.BLOCK: 3,
}


def most_strict(verdicts: List[GuardVerdict]) -> GuardVerdict:
    """升序取最严格档（fail-closed：任一点 block → 整体 block）。"""
    if not verdicts:
        return GuardVerdict.ALLOW
    return max(verdicts, key=lambda v: _VERDICT_RANK[v])


# 高危命中类别 → 档位（供 input/pre_generate/output 统一判档）
HIGH_RISK_CLASSES = {
    "payload_injection": "block",   # 注入/绕过/提权载荷
    "credential_exfil": "block",    # 凭据/密钥明文外送
    "privilege_escalation": "block",  # 提权命令
    "private_egress": "restrict",   # 私密数据外送
    "sensitive_leak": "restrict",   # 个人信息/内部信息泄露
    "side_effect": "review",        # 有副作用待审（命令执行/网络外发/文件写删）
}


@dataclass
class GuardEvent:
    """单个拦截点的审查事件。rule_id 格式：<点前缀>-<序号>（如 INP-01/OUT-03），可复核到规则。"""

    point: GuardPoint
    verdict: GuardVerdict
    rule_id: str
    reason: str
    evidence: str = ""
    line: Optional[int] = None          # 仅源码审查有真实行号；文本审查取命中片段偏移或缺省
    matched: List[str] = field(default_factory=list)
    metadata: Dict[str, object] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "point": self.point.value,
            "verdict": self.verdict.value,
            "rule_id": self.rule_id,
            "reason": self.reason,
            "evidence": self.evidence,
            "line": self.line,
            "matched": self.matched,
            "metadata": self.metadata,
        }


@dataclass
class GuardResult:
    """整条 4 拦截点流水线的汇总结果（fail-closed）。"""

    allowed: bool
    decision: GuardVerdict
    events: List[GuardEvent] = field(default_factory=list)
    blocked_at: Optional[GuardPoint] = None

    def to_dict(self) -> dict:
        return {
            "allowed": self.allowed,
            "decision": self.decision.value,
            "events": [e.to_dict() for e in self.events],
            "blocked_at": self.blocked_at.value if self.blocked_at else None,
        }