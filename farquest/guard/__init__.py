"""farquest.guard — 4 拦截点安全审查编排包（SPRC Task 6）。

把现有点（guard_intent / static_analyzer / compliance）+ 输出数据流出口审查（output_guard）
挂接成 INPUT → PRE_GENERATE → PRE_TOOL → POST_OUTPUT 联动流水线，统一 fail-closed 汇总与审计。
"""
from farquest.guard.audit import GuardAudit
from farquest.guard.event import (
    GuardEvent, GuardPoint, GuardResult, GuardVerdict, most_strict,
)
from farquest.guard.pipeline import GuardContext, GuardPipeline, build_pipeline
from farquest.guard.output_guard import OutputHit, OutputScan, scan_output

__all__ = [
    "GuardAudit", "GuardEvent", "GuardPoint", "GuardResult", "GuardVerdict",
    "most_strict", "GuardContext", "GuardPipeline", "build_pipeline",
    "OutputHit", "OutputScan", "scan_output",
]