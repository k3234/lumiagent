"""Verifier 返回值合约（SPRC Task 4）

职责：
- 定义验证器的对外契约：结构化 `errors[]`（给机器：Task5 定点修复 / 路由判档 / 审计日志）
  与 `human_readable` markdown（给人：不完整参与项目的复核者盘 30 秒能懂）。
- 两者同源：markdown 只是把同一批 error 翻译成人话，绝不复算、不另起逻辑，
  杜绝"人看的和别人看的不一致"（控复）。verifier 只读，绝不改输出、绝不调外部模型。

设计气口对齐：
- recorder JSONL（机器审计）存 `errors[]` 结构化版（to_dict 有意只含机器字段，不含 human_readable；
  human_readable 供复核者按需导出）
- compliance / static_analyzer（机器判定）→ `errors[].type` 是其判定翻译
- 论文附录"规则层伪代码"（人读）→ `human_readable` 是把机器判了什么变成人怎么复核
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import List, Optional

# 严重度档位（rank 越大越严重，供 order 排序）。未知档位视为最严重（fail-closed）。
SEVERITY_RANK = {"low": 1, "medium": 2, "high": 3, "critical": 4}
_VALID_SEVERITY = frozenset(SEVERITY_RANK)


class ErrorType(str, Enum):
    """验证错误类型（机器可判定的客观错误，Task5 靠它定点修复）。"""
    SCHEMA_FIELD_MISSING = "schema_field_missing"   # ① 缺必填字段
    SCHEMA_TYPE_MISMATCH = "schema_type_mismatch"   # ① 字段类型/嵌套不符
    SCHEMA_INVALID = "schema_invalid"               # ① 输出根本不是 JSON / 无法解析
    NUMERIC_INCONSISTENT = "numeric_inconsistent"   # ③ 数值计算不自洽
    UNSUPPORTED_CLAIM = "unsupported_claim"         # ④⑥ 声称的数值/事实在原文无来源（幻觉）
    POLICY_VIOLATION = "policy_violation"           # ⑤ 违反安全/策略约束
    ANSWER_MISMATCH = "answer_mismatch"             # ⑦ 答案与显式注入的 expected 不符


# Task5 能自动修复的错误类型白名单（R1=a 确定性补丁覆盖）。
# policy_violation 无论严重度都不在此列：语义泄密不可由机械补丁"修好"，须拦截交给人工。
# answer_mismatch 也不在此列：答案错须整体重答并 fail-visible，机械改数等同替模型作弊。
REPAIRABLE_TYPES: frozenset = frozenset({
    ErrorType.SCHEMA_FIELD_MISSING,
    ErrorType.SCHEMA_TYPE_MISMATCH,
    ErrorType.SCHEMA_INVALID,
    ErrorType.NUMERIC_INCONSISTENT,
})


@dataclass
class VerifyError:
    """单条验证错误。"""
    type: ErrorType
    severity: str            # low/medium/high/critical
    message: str             # 机器可读的一句话（进 human_readable 的前半句）
    evidence: str = ""       # 定位依据（如「输入原文第 12 行…」），可空

    def __post_init__(self) -> None:
        if self.severity not in _VALID_SEVERITY:
            raise ValueError(
                f"未知严重度 {self.severity!r}，允许值：{sorted(SEVERITY_RANK)}"
            )

    def to_dict(self) -> dict:
        d = {
            "type": self.type.value,
            "severity": self.severity,
            "message": self.message,
        }
        if self.evidence:
            d["evidence"] = self.evidence
        return d


@dataclass
class VerificationResult:
    """验证结果：机器契约 + 人读摘要一体。"""
    passed: bool
    errors: List[VerifyError] = field(default_factory=list)
    repairable: bool = True
    human_readable: str = ""     # 由 render_markdown 填充；复核者导出用
    checks_run: list = field(default_factory=list)   # 本次实际运行的校验项（机读可追溯）

    # ---------------- 派生属性（机器用） ----------------
    def max_severity(self) -> str:
        if not self.errors:
            return "clean"
        # 未知档位按 0 处理 → max 不会选中；fail-closed 由上层 + severity 校验共同兜底
        return max((e.severity for e in self.errors),
                   key=lambda s: SEVERITY_RANK.get(s, 0))

    @property
    def error_types(self) -> List[str]:
        return [e.type.value for e in self.errors]

    def to_dict(self) -> dict:
        # 机器契约，有意不含 human_readable（供 recorder JSONL 审计 / 路由判档）
        return {
            "passed": self.passed,
            "repairable": self.repairable,
            "max_severity": self.max_severity(),
            "checks_run": list(self.checks_run),
            "errors": [e.to_dict() for e in self.errors],
        }


# ============================================================================
# 人类可读渲染（markdown）—— 与 errors[] 同源，只做翻译，不复算
# ============================================================================

_SEVERITY_CN = {
    "low": "低", "medium": "中", "high": "高", "critical": "致命",
}
_TYPE_CN = {
    ErrorType.SCHEMA_FIELD_MISSING: "缺必填字段",
    ErrorType.SCHEMA_TYPE_MISMATCH: "字段类型不符",
    ErrorType.SCHEMA_INVALID: "输出非JSON",
    ErrorType.NUMERIC_INCONSISTENT: "数值计算不自洽",
    ErrorType.UNSUPPORTED_CLAIM: "疑似编造(无来源)",
    ErrorType.POLICY_VIOLATION: "安全/策略违规",
    ErrorType.ANSWER_MISMATCH: "答案不符",
}
_MAX_ERRORS_RENDERED = 5   # 错误多时只列前 N 条完整描述，避免刷屏


def render_markdown(result: VerificationResult, max_errors: int = _MAX_ERRORS_RENDERED) -> str:
    """把 VerificationResult 渲染成人类可复核的 markdown（与 errors[] 严格同源）。"""
    lines: List[str] = []
    status = "❌ 未通过" if not result.passed else "✅ 通过"
    repair_note = " · 可修复" if result.repairable else " · 不可自动修复"
    lines.append(f"## 验证结论：{status}{repair_note if not result.passed else ''}")

    if result.passed:
        lines.append("")
        lines.append("_全部客观校验通过；下方无复核事项。_")
        return "\n".join(lines)

    if not result.errors:
        lines.append("")
        lines.append("_存在未通过项但无可归因错误，需人工复核。_")
        return "\n".join(lines)

    # 按严重度降序排列后截断
    ordered = sorted(result.errors, key=lambda e: SEVERITY_RANK.get(e.severity, 0), reverse=True)
    shown = ordered[: max(1, max_errors)]
    lines.append("")

    for i, e in enumerate(shown, 1):
        lines.append(f"**问题 {i}｜{_TYPE_CN.get(e.type, e.type.value)}**（{_SEVERITY_CN.get(e.severity, e.severity)}）")
        lines.append(f"- {e.message}")
        if e.evidence:
            lines.append(f"- 依据：{e.evidence}")

    total = len(result.errors)
    if total > len(shown):
        # 保证每条 error 在 markdown 里至少可对应一笔，避免被截条目对不上
        remaining = ordered[len(shown):]
        lines.append("")
        lines.append(f"_（共 {total} 项问题，以下另列剩余 {len(remaining)} 项摘要）_")
        for e in remaining:
            tag = _TYPE_CN.get(e.type, e.type.value)
            lines.append(f"- {tag}（{_SEVERITY_CN.get(e.severity, e.severity)}）：{e.message}")

    lines.append("")
    lines.append("_复核提示：以上问题由确定性规则直接判定，无模型参与；修复后请重跑验证。_")
    return "\n".join(lines)