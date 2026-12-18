"""farquest.guard.pipeline — 4 拦截点安全审查编排（SPRC Task 6 主入口）。

把现有点（guard_intent / static_analyzer / compliance）+ 新增输出出口审查（output_guard）
挂接成一条**联动流水线**，统一 fail-closed 汇总：
  INPUT → PRE_GENERATE → PRE_TOOL → POST_OUTPUT
- 每个拦截点产出一条 `GuardEvent`（点/档位/rule_id/证据，可复核到规则/行号）。
- 档位取全管线最严（任一 block → 整体 block 硬拦截；review/restrict 默认不放行=待审）。
- allowed 当且仅当全点 ALLOW（fail-closed：看不出即待审，去 gate 必失败）。
- 每轮汇编一条 `GuardResult` 并写入统一 JSONL 审计。
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Union

from farquest.guard.audit import GuardAudit
from farquest.guard import output_guard as OG
from farquest.guard.event import GuardEvent, GuardPoint, GuardResult, GuardVerdict, most_strict
from farquest.gateway.compliance import ComplianceGate, GateVerdict
from farquest.routing import guard_intent as GI
from farquest.scan import static_analyzer as SA

# guard_intent severity → GuardVerdict（含 blocked 优先抬档）
_CONTROL_MAP = {
    "none": GuardVerdict.ALLOW,
    "low": GuardVerdict.ALLOW,
    "medium": GuardVerdict.REVIEW,
    "high": GuardVerdict.RESTRICT,
}


def _guard_verdict_from_policy(policy: GI.GuardPolicy) -> GuardVerdict:
    if policy.blocked:
        return GuardVerdict.BLOCK
    if any(policy.matched_sensitive):
        return GuardVerdict.RESTRICT
    return _CONTROL_MAP.get(policy.severity, GuardVerdict.REVIEW)


@dataclass(frozen=True)
class GuardContext:
    """check() 的上下文；字段与 run() 的关键字参数一一对应。"""
    domain: str = "conversation"
    complexity: str = "moderate"
    language: str = "python"
    model_key: str = "deepseek"
    data_class: str = "public"
    provider: Optional[str] = None


class GuardPipeline:
    """4 拦截点联动编排器。gate/audit 可注入，便于测试与网关装配。"""

    def __init__(self, gate: Optional[ComplianceGate] = None,
                 audit: Optional[GuardAudit] = None):
        self.gate = gate or ComplianceGate()
        self.audit = audit or GuardAudit()
        self.recent_started: List[GuardResult] = []

    # ---------------- 单拦截点（可单独调用/测试） ----------------

    def inspect_input(self, query: str) -> GuardEvent:
        """输入点：识别意图高危/敏感，初判档位（INP-*）。"""
        policy = GI.build_secure_instruction("conversation", "moderate", query or "")
        v = _guard_verdict_from_policy(policy)
        return GuardEvent(
            point=GuardPoint.INPUT, verdict=v,
            rule_id="INP-01", reason="输入意图/关键词审查",
            evidence=(query or "")[:120],
            matched=list(policy.matched_high) + list(policy.matched_sensitive),
            metadata={"intents": policy.intents, "severity": policy.severity},
        )

    def inspect_pre_generate(self, query: str, domain: str = "conversation",
                             complexity: str = "moderate") -> GuardEvent:
        """生成前：注入安全指令 + 高危/敏感识别（GEN-*，复用 guard_intent）。"""
        policy = GI.build_secure_instruction(domain, complexity, query or "")
        v = _guard_verdict_from_policy(policy)
        return GuardEvent(
            point=GuardPoint.PRE_GENERATE, verdict=v,
            rule_id="GEN-01", reason=f"生成前安全指令（severity={policy.severity}）",
            evidence=policy.secure_instruction[:160],
            matched=list(policy.matched_high) + list(policy.matched_sensitive),
            metadata={"domain": domain, "complexity": complexity, "intents": policy.intents},
        )

    def inspect_pre_tool(self, code: str, language: str = "python") -> Optional[GuardEvent]:
        """工具前（白名单）：AST 注入扫描（TOOL-*，复用 static_analyzer，零执行）。"""
        if not code or not code.strip():
            return None
        res = SA.analyze_source(code, language)
        if not res.findings:
            return GuardEvent(
                point=GuardPoint.PRE_TOOL, verdict=GuardVerdict.ALLOW,
                rule_id="TOOL-CLEAN", reason="工具代码 AST 注入扫描（clean）",
                evidence="", line=None, matched=[],
                metadata={"categories": [], "cwe": []},
            )
        severity = res.max_severity()
        verdict = {
            "critical": GuardVerdict.BLOCK,
            "high": GuardVerdict.RESTRICT,
            "medium": GuardVerdict.REVIEW,
        }.get(severity, GuardVerdict.REVIEW)
        return GuardEvent(
            point=GuardPoint.PRE_TOOL, verdict=verdict,
            rule_id=f"TOOL-{res.findings[0].category}-{res.findings[0].cwe}",
            reason=f"工具代码 AST 注入扫描（max={severity}）",
            evidence=res.findings[0].evidence[:120],
            line=res.findings[0].line,
            matched=[f.sink for f in res.findings],
            metadata={"categories": [f.category for f in res.findings],
                      "cwe": [f.cwe for f in res.findings]},
        )

    def inspect_output(self, text: str) -> GuardEvent:
        """输出/出口：provider 合规（COMP-*）+ 输出内容出口审查（OUT-*）。"""
        scan = OG.scan_output(text or "")
        hits = [h.matched for h in scan.hits if not h.whitelisted]
        return GuardEvent(
            point=GuardPoint.POST_OUTPUT, verdict=scan.verdict,
            rule_id=_pick_output_rule(scan), reason="输出数据流出口审查",
            evidence=(text or "")[:160],
            matched=list(hits)[:8],
            metadata={"hits": [h.to_dict() for h in scan.hits]},
        )

    def inspect_egress(self, model_key: str, data_class: str = "public",
                       provider: Optional[str] = None) -> GuardEvent:
        """出口 provider 合规（复用 Task 2 ComplianceGate）。"""
        verdict_result: GateVerdict = self.gate.evaluate(model_key, data_class)
        return GuardEvent(
            point=GuardPoint.POST_OUTPUT,
            verdict=GuardVerdict.ALLOW if verdict_result.allowed else GuardVerdict.BLOCK,
            rule_id="COMP-01", reason=f"出口 provider 合规（{verdict_result.reason}）",
            evidence=verdict_result.reason,
            matched=[provider or model_key],
        )

    # ---------------- 全管线 ----------------

    def run(self, *, query: str, output: str,
            domain: str = "conversation", complexity: str = "moderate",
            code: Optional[str] = None, language: str = "python",
            model_key: str = "deepseek", data_class: str = "public",
            provider: Optional[str] = None) -> GuardResult:
        """4 拦截点联动：任一点 block 即整体 block；review/restrict 默认不放行。"""
        events: List[GuardEvent] = [
            self.inspect_input(query),
            self.inspect_pre_generate(query, domain, complexity),
        ]
        tool_event = self.inspect_pre_tool(code, language) if code else None
        if tool_event is not None:
            events.append(tool_event)
        events.append(self.inspect_output(output))
        events.append(self.inspect_egress(model_key, data_class, provider))

        verdicts = [e.verdict for e in events]
        decision = most_strict(verdicts)
        blocked_at = next((e.point for e in events if e.verdict == GuardVerdict.BLOCK), None)
        result = GuardResult(allowed=(decision == GuardVerdict.ALLOW),
                             decision=decision, events=events, blocked_at=blocked_at)
        self.audit.append_result(result)
        self.recent_started.append(result)
        return result

    # ---------------- 统一入口（F 线组件化第一步） ----------------

    def check(self, request: Union[str, Dict[str, Any], None] = None,
              context: Union[GuardContext, Dict[str, Any], None] = None) -> GuardResult:
        """统一入口：把散参收进 (request, context)，内部原样转调 run()。

        request 三种写法：
          - 字符串 → 视为用户输入 query
          - dict   → {"query":..., "code":..., "output":...} 的任意子集（缺失取空）
          - None   → 空请求，仍走全管线，靠 fail-closed 兜底
        context：GuardContext 或同名 dict；未知键直接 TypeError，不静默丢配置。

        返回 GuardResult（result.decision 即 Verdict）。本方法不改 run()/inspect_* 的任何行为，
        只做签名收口，便于埋点统一取 mode / layer_hits / verdict。
        """
        if context is None:
            ctx = GuardContext()
        elif isinstance(context, GuardContext):
            ctx = context
        else:
            ctx = GuardContext(**context)

        if request is None:
            req: Dict[str, Any] = {}
        elif isinstance(request, str):
            req = {"query": request}
        else:
            req = dict(request)

        return self.run(
            query=req.get("query") or "",
            output=req.get("output") or "",
            domain=ctx.domain,
            complexity=ctx.complexity,
            code=req.get("code"),
            language=ctx.language,
            model_key=ctx.model_key,
            data_class=ctx.data_class,
            provider=ctx.provider,
        )


def _pick_output_rule(scan: OG.OutputScan) -> str:
    if not scan.hits:
        return "OUT-00"
    return max(scan.hits, key=lambda h: _h_rank(h)).rule_id


def _h_rank(h: OG.OutputHit) -> int:
    return {GuardVerdict.ALLOW: 0, GuardVerdict.REVIEW: 1, GuardVerdict.RESTRICT: 2, GuardVerdict.BLOCK: 3}[h.verdict]


def build_pipeline(**kw) -> GuardPipeline:
    return GuardPipeline(**kw)