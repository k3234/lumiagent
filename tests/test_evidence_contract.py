"""Evidence contract: every completed response must say what ran and how it was judged."""

from yuanheng.evidence import REQUIRED, chat_evidence, plan_evidence


def test_chat_evidence_has_required_fields():
    evidence = chat_evidence("qwen2.5:7b", 1234.56, contract={"non_empty": True}, passed=True)
    assert set(REQUIRED) <= set(evidence)
    assert evidence["calls"] == 1 and evidence["cache_hit"] is False
    assert evidence["elapsed_ms"] == 1234.6
    assert evidence["judged"] == {"contract": {"non_empty": True}, "passed": True}


def test_cache_hit_costs_zero_calls():
    evidence = chat_evidence("qwen2.5:7b", 3, cache_hit=True)
    assert evidence["calls"] == 0 and evidence["cache_hit"] is True


def test_plan_evidence_records_steps_and_source():
    evidence = plan_evidence("qwen2.5:7b", 10, [{"id": 1}, {"id": 2}], "model")
    assert evidence["plan"] == {"steps": 2, "source": "model"}
    assert evidence["judged"]["passed"] is True


def test_empty_plan_is_not_passed():
    evidence = plan_evidence("qwen2.5:7b", 10, [], "fallback_error")
    assert evidence["judged"]["passed"] is False


def test_evidence_rate_is_full_on_both_surfaces():
    rows = [
        chat_evidence("qwen2.5:7b", 1),
        plan_evidence("qwen2.5:7b", 2, [{"id": 1}], "model"),
    ]
    rate = sum(1 for row in rows if set(REQUIRED) <= set(row)) / len(rows)
    assert rate == 1.0
