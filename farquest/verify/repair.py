"""SPRC Task 5 —— 修复回路（Repair Loop）

定位：承接 Verifier 的 `errors[].type`（Task4 输出），对"可修复且应修复"的输出做定点修补。
与 Task4 天然衔接：`repairable=True` 才进本回路；`errors[].type` 决定补哪（R1）。

修复策略（R1 = a + c 混合，决策 2026）：
- a) 确定性补丁：只修"能数学复算验证"的错误。当前覆盖 NUMERIC_INCONSISTENT：
    把不自洽等式右边的错误值重算为自洽值（如 "3×20=70" → "3×20=60"），
    仅触碰可验证的等式文本，绝不臆造字段值。
    与 verifier 用同一判据（_is_self_consistent，舍入感知容差），并做词形检查：
    rhs 为分数改写（含 "/"）机械重写不安全 → 跳过，落 c) 生成器兜底；
    no-op 守卫：新文本与旧文本相同绝不冒充"已修改"（phase1 xn11/xn12 三轮空转回归）。
- c) 生成器兜底：确定性补丁覆盖不到的（缺必填字段 / 类型不符 / 输出非JSON /
    词形不安全的不自洽等式），交给 `regenerator` 回调重新生成一次。
    `regenerator` 为 None 时放弃该轮，不改不猜。

轮数上限（R2 = 对照实验校准 → experiments/calibrate_max_rounds.py）：
`max_rounds` 默认 3。实验在多种错误类别语料（重生成成功率 p=0.6）上对比 max_rounds∈{1,2,3,4}，
mixed 数据集修复率 73%→90%→95%→98%；成本感知准则（达 90% 目标 + 下一轮边际增益 < 5%）取拐点=3：
round2→3 增益恰 5% 仍值得加，round3→4 降到 3.3% 不值多一次昂贵生成调用。
纪律（三重守则，镜像项目红线）：
  1. 只修 errors[].type 指向的点，绝不顺藤摸瓜大改；
  2. 轮数有硬上限，用尽即停，不无限重试；
  3. 每轮修复后必须重新 verify_output 复核，绝不直接信"修好了"。

审计（R3 = 补时间）：每个动作记录 ISO 时间戳，`to_dict()` / JSONL 落盘，
机器审计侧可通过 `round_no` / `verb` 复现修复轨迹。全程 dry_run、不带真实凭据。

零执行承诺与 Task4 一致：确定性补丁只用 ast 常量求值重算，绝不 eval/exec。
"""
from __future__ import annotations

import ast
import json
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Callable, List, Optional

from farquest.verify.contract import (
    ErrorType, VerificationResult, render_markdown,
)
from farquest.verify.verifier import (
    Verifier, verify_output, _EQ_RE, _eval_const, _is_self_consistent,
    _MUL_SUB, _PURE_PATTERN,
)


class RepairAborted(Exception):
    """修复过程中遇到不可继续的异常（如 generator 返回非法类型）。"""


def _utcnow() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


# ============================================================================
# 确定性补丁（R1=a）
# ============================================================================

def _recompute_lhs(expr_text: str) -> Optional[float]:
    """对归一化后的等式左边求值（仅常量，绝不执行）。不可判返回 None。"""
    cleaned = expr_text.replace(",", "").replace("，", "").strip()
    norm = _MUL_SUB.sub("*", cleaned)
    norm = norm.replace("÷", "/").replace("％", "%")
    if not _PURE_PATTERN.fullmatch(norm):
        return None
    try:
        tree = ast.parse(norm, mode="eval")
        return _eval_const(tree.body)
    except SyntaxError:
        return None


def _format_number(x: float) -> str:
    """补丁回写格式：定点 6 位小数去尾零。

    绝不用 %g——科学记数法（如 1.23457e+06）会污染正文并破坏判分文本匹配。
    """
    s = f"{x:.6f}".rstrip("0").rstrip(".")
    return "0" if s in ("", "-0") else s


def _apply_numeric_patch(output: str) -> tuple[str, bool]:
    """把每条不自洽等式的错误 RHS 重算为自洽值。返回 (新输出, 是否发生了修改)。

    与 verifier 同一判据（_is_self_consistent，舍入感知容差）：补丁只动 verifier
    真正判为不自洽的等式，正确舍入值（2.91667 对 2.916666…）不再被"修"。
    词形检查：rhs 含 "/"（分数改写，如 = 35/12）机械重写不安全（顾分子丢分母）
    → 一律跳过，RepairLoop 自然落到 regenerator 兜底。
    no-op 守卫：新文本与旧文本相同绝不记为"已修改"——旧版 %g 恰好格式化出
    原文导致 changed=True 而文本不变，三轮空转且生成器兜底被永久抢占。
    只改可验证的等式文本（如 "3×20=70" → "3×20=60"），绝不臆造其他字段。
    自后向前替换，避免偏移错位。
    """
    edits: List[tuple[int, int, str]] = []
    for m in _EQ_RE.finditer(output):
        lhs, rhs = m.group("lhs"), m.group("rhs")
        if "/" in rhs:
            continue  # 词形检查：分数形式机械重写不安全 → 走 regen
        ok, _ = _is_self_consistent(lhs, rhs)
        if ok:
            continue  # 与 verifier 同判据：已自洽（含正确舍入）不用改
        computed = _recompute_lhs(lhs)
        if computed is None:
            continue
        new_rhs = _format_number(computed)
        if new_rhs == rhs:
            continue  # no-op 守卫：写回无变化不冒充修改
        edits.append((m.start("rhs"), m.end("rhs"), new_rhs))

    if not edits:
        return output, False
    for a, b, rep in sorted(edits, key=lambda x: -x[0]):
        output = output[:a] + rep + output[b:]
    return output, True


# ============================================================================
# 数据契约
# ============================================================================

@dataclass
class RepairAction:
    """单轮修复动作（R3 时间戳）。"""
    ts: str
    round_no: int
    verb: str                     # deterministic_patch / regenerate
    error_types: List[str]
    detail: str
    output_after: str

    def to_dict(self) -> dict:
        return {
            "ts": self.ts,
            "round": self.round_no,
            "verb": self.verb,
            "error_types": list(self.error_types),
            "detail": self.detail,
        }


@dataclass
class RepairResult:
    """一次修复回路的完整结果。"""
    repaired: bool                  # 是否最终通过验证
    attempts: int                   # 实际消耗的修复轮数
    result: VerificationResult      # 最终验证结果
    actions: List[RepairAction] = field(default_factory=list)
    started_ts: str = ""

    def to_dict(self) -> dict:
        return {
            "repaired": self.repaired,
            "attempts": self.attempts,
            "started_ts": self.started_ts,
            "passed": self.result.passed,
            "repairable": self.result.repairable,
            "actions": [a.to_dict() for a in self.actions],
            "final_errors": [e.to_dict() for e in self.result.errors],
        }


# ============================================================================
# 修复回路主类
# ============================================================================

Regenerator = Callable[[str], str]


@dataclass
class RepairLoop:
    """Task5 修复回路。"""
    verifier: Optional[Verifier] = None     # 默认新建（用 verify_output 同款配置）
    max_rounds: int = 3                     # 轮数上限（R2 对照实验校准，见模块 docstring）
    regenerator: Optional[Regenerator] = None  # R1=c 生成器兜底；None 则只做确定性补丁
    store_file: Optional[str] = None        # 若给定，JSONL 追加审计记录（R3）

    def repair(
        self,
        output: str,
        input_text: Optional[str] = None,
        source_code: Optional[str] = None,
    ) -> RepairResult:
        started = _utcnow()
        ver = self.verifier or Verifier()
        current = output
        result = ver.verify(current, input_text=input_text, source_code=source_code)
        actions: List[RepairAction] = []
        attempts = 0

        while (not result.passed) and result.repairable and attempts < self.max_rounds:
            attempts += 1
            patched, changed = _apply_numeric_patch(current)
            if changed:
                verb = "deterministic_patch"
                detail = "将不自洽等式的右边值重算为自洽值"
                current = patched
            else:
                # 确定性补丁覆盖面外的错误（缺字段/类型/非JSON）→ 生成器兜底
                if self.regenerator is None:
                    break
                try:
                    current = self.regenerator(current)
                except Exception as e:  # 生成器异常 → 视作本轮无法修复，stop
                    actions.append(RepairAction(
                        ts=_utcnow(), round_no=attempts, verb="regenerate",
                        error_types=result.error_types,
                        detail=f"生成器异常：{e!r}", output_after=current,
                    ))
                    break
                if not isinstance(current, str):
                    raise RepairAborted("regenerator 必须返回 str")
                verb = "regenerate"
                detail = "交由生成器兜底重新生成输出"

            result = ver.verify(current, input_text=input_text, source_code=source_code)
            actions.append(RepairAction(
                ts=_utcnow(), round_no=attempts, verb=verb,
                error_types=result.error_types,
                detail=detail, output_after=current,
            ))

        res = RepairResult(
            repaired=result.passed, attempts=attempts,
            result=result, actions=actions, started_ts=started,
        )
        self._maybe_store(res)
        return res

    def _maybe_store(self, res: RepairResult) -> None:
        if not self.store_file:
            return
        line = {"type": "repair", **res.to_dict()}
        with open(self.store_file, "a", encoding="utf-8") as f:
            f.write(json.dumps(line, ensure_ascii=False) + "\n")


# ============================================================================
# helpers：把 repair 结果翻译成人读片段（同源，复用 render_markdown）
# ============================================================================

def describe_repair(res: RepairResult, title: str = "修复报告") -> str:
    lines = [f"## {title}\n"]
    lines.append(f"- **repaired**: {res.repaired}（attempts={res.attempts}）")
    if res.actions:
        for a in res.actions:
            lines.append(
                f"- 第 {a.round_no} 轮 [{a.verb}] {a.ts}：{a.detail}"
            )
    lines.append("")
    lines.append("---")
    lines.append("### 最终验证")
    lines.append(res.result.human_readable or render_markdown(res.result))
    return "\n".join(lines)


if __name__ == "__main__":
    # dry_run 自检：确定性数值补丁
    schema = {"summary": "str", "total": "int", "verified": "bool"}
    bad = '{"summary": "合计", "total": 91, "verified": true, "note": "3 × 20 = 70"}'
    loop = RepairLoop()
    out = loop.repair(bad)
    print(f"repaired={out.repaired} attempts={out.attempts}")
    for a in out.actions:
        print(f"  [{a.verb}] {a.ts} {a.detail}")
        print(f"    -> {a.output_after[:70]}...")
    print()
    print(describe_repair(out))