"""修复 / 验证指标的纯函数口径（可单测，不依赖实验脚本）。

为什么单独抽出来：
  hard 档的「首过率」曾在实验汇总里按 `1 − trigger_rate` 计算，把
  "ANSWER_MISMATCH 不可修复 → 直接放弃"也算进"首过"，与同一块里的 fail 计数
  自相矛盾；`extra_api_calls` 又按 `Σmax(0, n_api_calls−1)` 计算，而修复回路
  从不再生成，导致该值恒为 0 —— 成了"修复不花钱"的伪证据。
  指标口径一旦埋在汇总代码里就很难被测试盯住，故抽成纯函数并配单测
  （tests/test_verify_metrics.py）。

输入契约（hard 档逐任务记录）：
  repair_attempts       int | None   实际修复轮数（None = 该档没跑修复）
  repair_repaired       bool | None  修复回路最终是否通过
  repair_action_verbs   list[str]    每轮动作类型：deterministic_patch / regenerate
  n_api_calls           int          该任务总调用数（仅交叉核对，不参与额外调用计数）

口径定义（三率必须闭合）：
  first_pass_rate      = 未进回路 且 最终通过  / n
  trigger_rate         = 进入回路（attempts>0）/ n
  non_repairable_rate  = 未进回路 且 最终未通过（不可修复/无生成器）/ n
  extra_api_calls      = regenerate 动作数（真实再生成次数）
"""
from __future__ import annotations

from typing import Iterable, Optional

PATCH = "deterministic_patch"
REGEN = "regenerate"


def _rate(num: int, den: int) -> Optional[float]:
    return round(num / den, 4) if den else None


def repair_summary(records: Iterable[dict]) -> dict:
    """按硬口径汇总 hard 档修复回路表现。空输入返回 n=0 与全 None。"""
    rp = [r for r in records if r.get("repair_attempts") is not None]
    n = len(rp)
    if not n:
        return {
            "n": 0, "first_pass_count": 0, "first_pass_rate": None,
            "triggered_count": 0, "trigger_rate": None,
            "non_repairable_count": 0, "non_repairable_rate": None,
            "repaired_count": 0, "success_after_repair": None,
            "fail_after_repair_count": 0, "fail_visible_count": 0,
            "patch_actions": 0, "regen_calls": 0, "extra_api_calls": 0,
        }

    first_pass = [r for r in rp
                  if (r.get("repair_attempts") or 0) == 0
                  and r.get("repair_repaired") is True]
    non_repairable = [r for r in rp
                      if (r.get("repair_attempts") or 0) == 0
                      and r.get("repair_repaired") is False]
    triggered = [r for r in rp if (r.get("repair_attempts") or 0) > 0]
    repaired = [r for r in triggered if r.get("repair_repaired") is True]
    failed_after = [r for r in triggered if r.get("repair_repaired") is False]
    fail_visible = [r for r in rp if r.get("repair_repaired") is False]

    verbs = [v for r in rp for v in (r.get("repair_action_verbs") or [])]
    patch_actions = sum(1 for v in verbs if v == PATCH)
    regen_calls = sum(1 for v in verbs if v == REGEN)

    return {
        "n": n,
        "first_pass_count": len(first_pass),
        "first_pass_rate": _rate(len(first_pass), n),
        "triggered_count": len(triggered),
        "trigger_rate": _rate(len(triggered), n),
        "non_repairable_count": len(non_repairable),
        "non_repairable_rate": _rate(len(non_repairable), n),
        "repaired_count": len(repaired),
        "success_after_repair": _rate(len(repaired), len(triggered)),
        "fail_after_repair_count": len(failed_after),
        "fail_visible_count": len(fail_visible),
        "patch_actions": patch_actions,
        "regen_calls": regen_calls,
        # 只有真实再生成才产生额外模型调用；确定性补丁零调用
        "extra_api_calls": regen_calls,
    }
