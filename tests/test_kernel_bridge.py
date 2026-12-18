"""Tests for the Python-Rust bridge and idle unload timer."""

import yuanheng.kernel_bridge as bridge


def test_available_false_without_cli(monkeypatch):
    monkeypatch.setattr(bridge, "CLI", "")
    assert bridge.available() is False


def test_allocate_returns_none_without_cli(monkeypatch):
    monkeypatch.setattr(bridge, "CLI", "")
    assert bridge.allocate_advisory("a.json", "b.json") is None


def test_allocate_returns_none_on_bad_cli(monkeypatch):
    monkeypatch.setattr(bridge, "CLI", __file__)
    assert bridge.allocate_advisory("a.json", "b.json") is None


def test_task_kind_mapping():
    assert bridge.task_kind("把 a 1 / b 22 排成表格并对齐") == "typeset"
    assert bridge.task_kind("写一个 python 函数算积分") == "code"
    assert bridge.task_kind("给出四步计划，说明先后顺序") == "plan"
    assert bridge.task_kind("你好") == "generic"


def test_timer_unload_rule():
    assert bridge.should_unload(100.0, now_ts=400.0, idle_s=300.0) is True
    assert bridge.should_unload(200.0, now_ts=400.0, idle_s=300.0) is False


def test_unload_plan_picks_only_idle_models():
    plan = bridge.unload_plan({"a": 0.0, "b": 390.0}, now_ts=400.0, idle_s=300.0)
    assert plan == ["a"]


def test_budget_ok_rejects_quality_drop():
    ok, reason = bridge.budget_ok(0.010, 0.010, 0.7, 0.8)
    assert ok is False and reason == "quality not improved"


def test_budget_ok_rejects_cost_over_ceiling():
    ok, reason = bridge.budget_ok(0.013, 0.010, 0.9, 0.8)
    assert ok is False and reason == "cost over ceiling"


def test_budget_ok_accepts_small_cost_rise_with_better_quality():
    ok, reason = bridge.budget_ok(0.011, 0.010, 0.9, 0.8)
    assert ok is True and reason == "ok"


def test_thinking_budget_limits_note_length():
    assert bridge.thinking_ok("pick 3b for typeset") is True
    assert bridge.thinking_ok("word " * 200) is False
