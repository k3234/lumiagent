"""farquest.verify —— SPRC Task 4 验证器 + Task 5 修复回路包。

机器契约（errors[] / repairable）与人类可读摘要（human_readable markdown）同源。
Task5 修复回路按 errors[].type 定点修补（确定性补丁 + 生成器兜底），动作带时间戳审计。
"""
from farquest.verify.contract import (
    ErrorType, VerifyError, VerificationResult, render_markdown,
    REPAIRABLE_TYPES,
)
from farquest.verify.verifier import (
    DEFAULT_CHECKS, Verifier, verify_output, POLICY_KEYWORDS,
)
from farquest.verify.repair import (
    RepairLoop, RepairResult, RepairAction, RepairAborted, describe_repair,
)
from farquest.verify.metrics import repair_summary

__all__ = [
    "ErrorType", "VerifyError", "VerificationResult", "render_markdown",
    "REPAIRABLE_TYPES", "DEFAULT_CHECKS", "Verifier", "verify_output",
    "POLICY_KEYWORDS", "RepairLoop", "RepairResult", "RepairAction",
    "RepairAborted", "describe_repair", "repair_summary",
]