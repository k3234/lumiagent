# tests/test_verify_metrics.py —— 修复回路指标口径测试
#
# 回归背景（2026-10-17）：
#   1) hard 档 first_pass_rate 曾按「1 − trigger_rate」计算，把
#      "ANSWER_MISMATCH 不可修复 → 直接放弃"也算进"首过"，与同块 fail 计数自相矛盾。
#   2) extra_api_calls 曾按 Σmax(0, n_api_calls−1) 计算；因为修复从不再生成，
#      该值恒为 0，成了"修复不花钱"的伪证据。
# 本测试把两条口径钉死：首过只数"未进回路且通过"，额外调用只数"真实再生成"。

import pytest

from farquest.verify.metrics import repair_summary


def rec(attempts=None, repaired=None, verbs=None, n_calls=1):
    """构造一条 hard 档任务记录（只保留指标相关字段）。"""
    return {
        "repair_attempts": attempts,
        "repair_repaired": repaired,
        "repair_action_verbs": list(verbs or []),
        "n_api_calls": n_calls,
    }


def test_first_pass_excludes_non_repairable_failures():
    recs = [
        rec(0, True),                                        # 首过
        rec(0, True),                                        # 首过
        rec(0, False),                                       # 不可修复 → 直接放弃
        rec(2, True, ["deterministic_patch", "regenerate"]),  # 修好了
        rec(3, False, ["regenerate"] * 3),                    # 修到上限仍失败
    ]
    m = repair_summary(recs)

    assert m["n"] == 5
    assert m["first_pass_rate"] == 0.4          # 旧口径会算成 0.6 —— 正是要堵的洞
    assert m["non_repairable_count"] == 1
    assert m["non_repairable_rate"] == 0.2
    assert m["trigger_rate"] == 0.4
    assert m["success_after_repair"] == 0.5
    assert m["fail_after_repair_count"] == 1
    assert m["fail_visible_count"] == 2
    # 三率必须闭合：首过 + 进回路 + 不可修复 = 100%
    assert round(m["first_pass_rate"] + m["trigger_rate"] + m["non_repairable_rate"], 6) == 1.0


def test_extra_api_calls_counts_regeneration_only():
    recs = [
        rec(1, True, ["regenerate"], n_calls=2),                        # 真再生成 1 次
        rec(0, True, [], n_calls=1),
        rec(2, False, ["deterministic_patch", "deterministic_patch"]),  # 补丁不调模型
    ]
    m = repair_summary(recs)

    assert m["regen_calls"] == 1
    assert m["patch_actions"] == 2
    assert m["extra_api_calls"] == 1     # 只数真实再生成，不数 n_calls 差值


def test_n_calls_delta_is_not_used_as_evidence():
    """反例：n_api_calls=3 但动作里没有 regenerate → 额外调用仍为 0。

    旧实现会因 n_calls−1=2 报"2 次额外调用"，把非修复产生的调用误记为修复成本。
    """
    m = repair_summary([rec(1, True, ["deterministic_patch"], n_calls=3)])
    assert m["regen_calls"] == 0
    assert m["extra_api_calls"] == 0


def test_records_without_repair_fields_are_ignored():
    m = repair_summary([{"repair_attempts": None, "repair_repaired": None}, {}])
    assert m["n"] == 0
    assert m["first_pass_rate"] is None
    assert m["success_after_repair"] is None


def test_partial_action_verbs_are_tolerated():
    """旧产物可能没有 repair_action_verbs 字段：按"无动作"处理，不抛错。"""
    m = repair_summary([{"repair_attempts": 1, "repair_repaired": True}])
    assert m["n"] == 1
    assert m["regen_calls"] == 0
    assert m["patch_actions"] == 0
