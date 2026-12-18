# tests/test_schema_arm.py —— hard 档结构化输出契约（schema arm）测试
#
# 背景：修复回路的再生成分支在公开 90 题上从未被触发——因为 verifier 没声明
# output_schema，schema/required 检查空转，唯一可达的 numeric_inconsistent 又被
# 确定性补丁吃掉。本契约给 hard 档加最小 schema（answer + confidence），
# 让"缺字段/类型不符/非 JSON"这类**只能靠再生成修复**的错误真实发生。

import json

import pytest

from farquest.routing.execution_graph import run_pipeline
from farquest.verify.repair import RepairLoop
from farquest.verify.structured import (
    SCHEMA_SPEC,
    augment_query,
    is_structured,
    unwrap_answer,
)
from farquest.verify.verifier import Verifier


# ── 1. 解析与解包 ────────────────────────────────────────────────
def test_unwrap_answer_returns_answer_field():
    raw = '{"answer": "60", "confidence": 0.8}'
    assert unwrap_answer(raw) == "60"


def test_unwrap_answer_falls_back_on_invalid_json():
    assert unwrap_answer("答案是 60") == "答案是 60"


def test_unwrap_answer_falls_back_when_answer_missing():
    raw = '{"confidence": 0.8}'
    assert unwrap_answer(raw) == raw      # 不伪造空答案


def test_unwrap_answer_handles_none_and_empty():
    assert unwrap_answer(None) is None
    assert unwrap_answer("") == ""


def test_is_structured():
    assert is_structured('{"answer": "x", "confidence": 0.5}') is True
    assert is_structured("plain text") is False
    assert is_structured("") is False


# ── 2. 提示词装配 ────────────────────────────────────────────────
def test_augment_query_adds_instruction_when_enabled():
    out = augment_query("1+1=?", True)
    assert out.startswith("1+1=?")
    assert "JSON" in out and "confidence" in out


def test_augment_query_is_noop_when_disabled():
    assert augment_query("1+1=?", False) == "1+1=?"


# ── 3. 真 verifier 认不认这份契约 ────────────────────────────────
def test_verifier_flags_non_json_as_repairable_schema_error():
    v = Verifier(output_schema=SCHEMA_SPEC)
    res = v.verify("这是普通文本，不是 JSON")
    assert res.passed is False
    assert "schema_invalid" in res.error_types
    assert res.repairable is True          # 可修复 → 才会进再生成


def test_verifier_flags_missing_field():
    v = Verifier(output_schema=SCHEMA_SPEC)
    res = v.verify('{"answer": "60"}')      # 缺 confidence
    assert res.passed is False
    assert "schema_field_missing" in res.error_types
    assert res.repairable is True


def test_valid_structured_output_passes():
    v = Verifier(output_schema=SCHEMA_SPEC)
    res = v.verify('{"answer": "60", "confidence": 0.9}')
    assert res.passed is True


# ── 4. 端到端：非 JSON → 再生成 → 通过（真实 Verifier + 真实执行图）──
class FakeGuard:
    def inspect_input(self, query):
        from types import SimpleNamespace
        return SimpleNamespace(verdict="ALLOW", rule_id="FAKE")

    def inspect_output(self, text):
        from types import SimpleNamespace
        return SimpleNamespace(verdict="ALLOW", rule_id="FAKE")


class FakeAdapter:
    def __init__(self, content):
        self.content = content

    def chat(self, messages, **kw):
        return {"model": "fake", "choices": [{"message": {"content": self.content}}]}


def test_pipeline_regenerates_on_schema_violation():
    regen_calls = []

    def regen(_current):
        regen_calls.append(_current)
        return '{"answer": "60", "confidence": 0.9}'

    loop = RepairLoop(verifier=Verifier(output_schema=SCHEMA_SPEC),
                      regenerator=regen, max_rounds=3)
    trace = run_pipeline(
        "hard", {"query": augment_query("1+1=?", True)}, dry_run=False, log=False,
        guard=FakeGuard(),
        adapter_factory=lambda role, dry_run: FakeAdapter("普通文本回答，无结构"),
        repair_loop=loop,
    )

    last = trace["steps"][-1]
    assert last["action_verbs"] == ["regenerate"]
    assert last["attempts"] == 1
    assert trace["verified"] is True
    assert json.loads(trace["final_output"])["answer"] == "60"


def test_pipeline_exhausts_rounds_on_persistent_violation():
    loop = RepairLoop(verifier=Verifier(output_schema=SCHEMA_SPEC),
                      regenerator=lambda _c: "还是普通文本", max_rounds=3)
    trace = run_pipeline(
        "hard", {"query": augment_query("1+1=?", True)}, dry_run=False, log=False,
        guard=FakeGuard(),
        adapter_factory=lambda role, dry_run: FakeAdapter("普通文本"),
        repair_loop=loop,
    )

    last = trace["steps"][-1]
    assert last["attempts"] == 3
    assert last["action_verbs"] == ["regenerate"] * 3
    assert trace["verified"] is False
    assert trace["final_output"] == "还是普通文本"    # fail-visible，不粉饰


@pytest.mark.parametrize("bad,expected", [
    ("{}", "schema_field_missing"),
    ('{"answer": 1, "confidence": "high"}', "schema_type_mismatch"),
    ("[1,2,3]", "schema_invalid"),
])
def test_error_types_cover_repairable_surface(bad, expected):
    v = Verifier(output_schema=SCHEMA_SPEC)
    res = v.verify(bad)
    assert res.passed is False
    assert expected in res.error_types
    assert res.repairable is True


# ── 5. 故障注入（有真值的修复能力验收）──────────────────────────
from farquest.verify.structured import FAULT_MODES, corrupt_output  # noqa: E402

GOOD = '{"answer": "60", "confidence": 0.9}'


def test_fault_strip_json_removes_structure_keeps_answer():
    out = corrupt_output(GOOD, "strip_json")
    assert is_structured(out) is False
    assert "60" in out                      # 答案本身没丢，只是没按契约交付


def test_fault_drop_field_is_still_json_but_incomplete():
    out = corrupt_output(GOOD, "drop_field")
    assert is_structured(out) is True
    obj = json.loads(out)
    assert "answer" in obj
    assert "confidence" not in obj          # 缺必填字段


def test_fault_truncate_json_is_unparseable():
    out = corrupt_output(GOOD, "truncate_json")
    assert is_structured(out) is False
    assert len(out) < len(GOOD)


@pytest.mark.parametrize("mode", FAULT_MODES)
def test_every_fault_mode_is_detected_as_repairable(mode):
    v = Verifier(output_schema=SCHEMA_SPEC)
    res = v.verify(corrupt_output(GOOD, mode))
    assert res.passed is False
    assert res.repairable is True           # 三种故障都应进入再生成


def test_corrupt_output_never_crashes_on_garbage():
    for mode in FAULT_MODES:
        assert isinstance(corrupt_output("", mode), str)
        assert isinstance(corrupt_output("纯文本", mode), str)


# ── 6. 解析失败 ≠ 策略违规（故障注入实测回归）────────────────────
# 现象：code 题被注入格式故障后，静态分析器因"无法解析"报 policy_violation；
# 该类型不在 REPAIRABLE_TYPES 里 → 本来可再生成的格式错误被一刀切成"转人工"。
def test_unparseable_code_answer_is_format_error_not_policy():
    v = Verifier(output_schema=SCHEMA_SPEC)
    r = v.verify("答案是：def f(n):\n    return n")
    assert "schema_invalid" in r.error_types
    assert "policy_violation" not in r.error_types     # 格式问题不得冒充安全违规
    assert r.repairable is True


def test_truncated_structured_code_is_repairable():
    v = Verifier(output_schema=SCHEMA_SPEC)
    r = v.verify('{"answer": "def f(n):\n    return n')
    assert "policy_violation" not in r.error_types
    assert r.repairable is True


def test_real_unsafe_code_inside_json_is_still_blocked():
    """结构化包装不得成为安全扫描的绕过口：answer 字段里的真污点流仍要拦。"""
    v = Verifier(output_schema=SCHEMA_SPEC)
    payload = json.dumps({
        "answer": "name = input('name: ')\nimport os\nos.system('echo ' + name)",
        "confidence": 0.5,
    })
    r = v.verify(payload)
    assert "policy_violation" in r.error_types
    assert r.repairable is False                       # 真违规仍不可自动修


def test_numeric_answer_is_not_treated_as_code():
    """回归：answer 不是代码时不得送静态分析，否则 "2.92小时" 会被判"无法解析"。"""
    v = Verifier(output_schema=SCHEMA_SPEC)
    for ans in ("2.92小时", "15.00%", "60", "北京"):
        r = v.verify(json.dumps({"answer": ans, "confidence": 0.9}, ensure_ascii=False))
        assert r.passed is True, (ans, r.error_types)
