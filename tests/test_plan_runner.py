"""Tests for the plan runner."""

import pytest

from yuanheng.plan_runner import order, run

PLAN = [
    {"id": 1, "goal": "定标准", "kind": "plan", "depends_on": []},
    {"id": 2, "goal": "写代码", "kind": "code", "depends_on": [1]},
    {"id": 3, "goal": "排版", "kind": "typeset", "depends_on": [2]},
]


def test_order_respects_dependencies():
    assert order(list(reversed(PLAN))) == [1, 2, 3]


def test_unknown_dependency_raises():
    with pytest.raises(ValueError, match="unknown dependency"):
        order([{"id": 1, "depends_on": [9]}])


def test_cycle_raises():
    cyclic = [{"id": 1, "depends_on": [2]}, {"id": 2, "depends_on": [1]}]
    with pytest.raises(ValueError, match="cycle"):
        order(cyclic)


def test_run_stops_on_first_failure():
    def run_step(kind, goal, context):
        return (kind != "code"), f"{kind} done"

    result = run(PLAN, run_step)
    assert result["ok"] is False
    assert result["stopped_at"] == 2
    assert [row["id"] for row in result["trace"]] == [1, 2]


def test_run_passes_all_steps():
    result = run(PLAN, lambda kind, goal, context: (True, "ok"))
    assert result["ok"] is True and len(result["trace"]) == 3


def test_context_carries_finished_notes():
    seen = []

    def run_step(kind, goal, context):
        seen.append(list(context))
        return True, f"{kind}-note"

    run(PLAN, run_step)
    assert seen[0] == []
    assert seen[2] == [{"id": 1, "note": "plan-note"}, {"id": 2, "note": "code-note"}]


def test_empty_plan_rejected():
    with pytest.raises(ValueError, match="out of range"):
        run([], lambda kind, goal, context: (True, "ok"))
