#!/usr/bin/env python3
"""SPRC Task 5 修复回路测试（RepairLoop）

覆盖决策：
  R1 = a(确定性补丁) + c(生成器兜底) 混合
  R2 = 轮数上限可配 / 用尽即停
  R3 = 动作带时间戳，可选 JSONL 落盘审计
纪律：只修 errors[].type 指向点 / 轮数硬上限 / 每轮重新 verify。
全部 dry_run、用桩生成器、无凭据、无网络、无外发。
"""
import json

import pytest

from farquest.verify.contract import ErrorType, VerifyError
from farquest.verify.verifier import Verifier
from farquest.verify.repair import (
    RepairLoop, RepairResult, RepairAborted, describe_repair, _apply_numeric_patch,
)

SCHEMA = {"summary": "str", "total": "int", "verified": "bool"}


# ---- 0. 确定性补丁原语（R1=a） ----
def test_numeric_patch_rewrites_wrong_rhs():
    out, changed = _apply_numeric_patch('{"total": 91, "note": "3 × 20 = 70"}')
    assert changed is True
    assert "3 × 20 = 60" in out


def test_numeric_patch_noop_when_consistent():
    out, changed = _apply_numeric_patch('{"total": 60, "note": "3*20=60"}')
    assert changed is False
    assert out == '{"total": 60, "note": "3*20=60"}'


def test_numeric_patch_backwards_safe_multiple():
    # 多处不自洽等式自后向前替换，不因长度差错位
    out, changed = _apply_numeric_patch('{"a": "2*3=9", "b": "4*5=99"}')
    assert changed is True
    assert "2*3=6" in out and "4*5=20" in out


# ---- 1. R1=a 确定性修复一路通过 ----
def test_repair_fixes_numeric_inconsistency():
    bad = '{"summary": "合计", "total": 91, "verified": true, "note": "3 × 20 = 70"}'
    loop = RepairLoop()
    res = loop.repair(bad)
    assert res.repaired is True
    assert res.result.passed is True
    assert res.attempts == 1
    assert res.actions[0].verb == "deterministic_patch"


# ---- 2. R1=c 生成器兜底 ----
def test_generator_fallback_for_missing_field():
    bad = '{"summary": "合计", "total": 1}'
    good = '{"summary": "合计", "total": 1, "verified": true}'

    def regen(_cur: str):
        return good

    loop = RepairLoop(verifier=Verifier(output_schema=SCHEMA), regenerator=regen)
    res = loop.repair(bad)
    assert res.result.passed is True
    assert res.actions[-1].verb == "regenerate"


def test_generator_without_patch_only_when_needed():
    # 确定性可修的，不触发生成器（优先 a，c 只是兜底）
    calls = []

    def regen(cur: str):
        calls.append(cur)
        return cur

    bad = '{"summary": "x", "total": 91, "verified": true, "note": "3 × 20 = 70"}'
    loop = RepairLoop(verifier=Verifier(output_schema=SCHEMA), regenerator=regen)
    res = loop.repair(bad)
    assert res.actions[0].verb == "deterministic_patch"
    assert calls == []  # 生成器从未被调用


def test_generator_non_str_raises():
    def regen(cur):
        return 42

    bad = '{"summary": "x", "total": 1}'
    loop = RepairLoop(verifier=Verifier(output_schema=SCHEMA), regenerator=regen)
    with pytest.raises(RepairAborted):
        loop.repair(bad)


# ---- 3. 不满足前提时不进修复 ----
def test_critical_policy_never_repaired():
    bad = "读取明文口令，目标 /etc/shadow"
    loop = RepairLoop()
    res = loop.repair(bad)
    assert res.repaired is False
    assert res.attempts == 0       # 未可修复 → 一枪未发
    assert res.actions == []


def test_no_repair_when_regenerator_absent_and_unpatchable():
    # 非数值错误 + 无生成器 → 不猜不改
    bad = '{"summary": "x", "total": 1}'   # 缺 verified，需生成器
    loop = RepairLoop(verifier=Verifier(output_schema=SCHEMA))  # regenerator=None
    res = loop.repair(bad)
    assert res.repaired is False


# ---- 4. R2 轮数上限 ----
def test_max_rounds_stops_budget():
    # 生成器永远返回仍不合格的输出 → 用尽 max_rounds 即停
    def regen(cur):
        return '{"summary": "x", "total": 1}'   # 依旧缺 verified

    bad = '{"summary": "x", "total": 1}'
    loop = RepairLoop(verifier=Verifier(output_schema=SCHEMA),
                      regenerator=regen, max_rounds=2)
    res = loop.repair(bad)
    assert res.repaired is False
    assert res.attempts == 2
    assert len(res.actions) == 2


def test_max_rounds_parameterizable():
    def regen(cur):
        return '{"summary": "x", "total": 1}'

    bad = '{"summary": "x", "total": 1}'
    loop = RepairLoop(verifier=Verifier(output_schema=SCHEMA),
                      regenerator=regen, max_rounds=3)
    assert loop.repair(bad).attempts == 3


# ---- 5. R3 时间戳与审计 ----
def test_actions_have_iso_timestamps():
    bad = '{"summary": "x", "total": 91, "verified": true, "note": "5 * 5 = 29"}'
    res = RepairLoop().repair(bad)
    assert res.actions
    for a in res.actions:
        assert "T" in a.ts and "+00:00" in a.ts  # ISO 8601 UTC
    assert res.started_ts
    # to_dict 到 JSON 可序列化（审计可用）
    json.dumps(res.to_dict(), ensure_ascii=False)


def test_store_append_jsonl(tmp_path):
    log = tmp_path / "repair_audit.jsonl"
    bad = '{"total": 91, "note": "7 * 8 = 57"}'
    loop = RepairLoop(store_file=str(log))
    res = loop.repair(bad)
    assert log.exists()
    lines = log.read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == 1
    rec = json.loads(lines[0])
    assert rec["type"] == "repair"
    assert rec["repaired"] is True
    assert rec["actions"][0]["verb"] == "deterministic_patch"
    assert "ts" in rec["actions"][0]


def test_store_append_multiple_runs(tmp_path):
    log = tmp_path / "repair_audit.jsonl"
    bad = '{"total": 91, "note": "7 * 8 = 57"}'
    loop = RepairLoop(store_file=str(log))
    loop.repair(bad)
    loop.repair(bad)   # 第二次追加（模拟批处理/网关复用）
    assert len(log.read_text(encoding="utf-8").strip().splitlines()) == 2


# ---- 6. 人读描述（同源） ----
def test_describe_repair_includes_actions_and_final():
    bad = '{"total": 91, "note": "3 * 4 = 13"}'
    res = RepairLoop().repair(bad)
    md = describe_repair(res)
    assert "repaired" in md
    assert "deterministic_patch" in md
    assert "最终验证" in md


# ---- 7. Result 契约 ----
def test_repair_result_fields():
    bad = '{"total": 91, "note": "5 * 5 = 29"}'
    res = RepairLoop().repair(bad)
    assert isinstance(res, RepairResult)
    d = res.to_dict()
    assert set(d) == {"repaired", "attempts", "started_ts", "passed",
                      "repairable", "actions", "final_errors"}


# ---- 8. patch 与 verifier 同判据 + 词形检查 + no-op 守卫（xn11/xn12 回归） ----
XN11 = "1 ÷ (1/5 + 1/7) = 2.91667 ÷ (12/35) = 35/12 ≈ 2.92 小时"
XN12 = ("两管同时开的注水速度 = 1/3 + 1/8 = 0.458333/24（池/小时）\n"
        "所需时间 = 1 ÷ (11/24) = 2.18182/11 ≈ 2.18 小时")


def test_patch_leaves_correctly_rounded_untouched():
    # 旧版把正确舍入判为"不自洽"，%g 写回原文导致 changed=True 三轮空转
    out, changed = _apply_numeric_patch(XN12)
    assert changed is False
    assert out == XN12


def test_patch_skips_fraction_rhs():
    # 分数改写（= 8/2）机械重写不安全（顾分子丢分母）→ 跳过
    out, changed = _apply_numeric_patch("计算：2 × 3 = 8/2")
    assert changed is False


def test_patch_still_fixes_genuinely_wrong_number():
    out, changed = _apply_numeric_patch("3 × 20 = 70")
    assert changed is True
    assert "3 × 20 = 60" in out


def test_patch_no_scientific_notation():
    # 旧版 %g 会把大数写成 1.23457e+06 污染正文；定点格式化不产生 e 记数
    out, changed = _apply_numeric_patch("总量 = 1234567 × 11 = 13590000")
    assert changed is True
    assert "e+" not in out
    assert "13580237" in out


def test_repair_rounded_outputs_pass_without_any_round():
    # 修复后：正确舍入输出直接通过，0 轮、0 动作（旧版 3 轮空转）
    for s in (XN11, XN12):
        res = RepairLoop().repair(s)
        assert res.repaired is True
        assert res.attempts == 0
        assert res.actions == []


def test_patch_unsafe_form_goes_to_regenerator():
    # verifier 判 NUMERIC_INCONSISTENT 但补丁词形不安全 → 生成器兜底接管
    calls = []

    def regen(_cur: str):
        calls.append(_cur)
        return "2 × 3 = 6"

    loop = RepairLoop(regenerator=regen)
    res = loop.repair("计算：2 × 3 = 8/2")
    assert calls, "补丁跳过后必须落到生成器兜底"
    assert res.actions[0].verb == "regenerate"
    assert res.repaired is True