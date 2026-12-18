# tests/test_task_router.py — 任务路由器：拆解 / 分配 / 合并 / 硬约束

import pytest

from yuanheng.task_router import (
    CHARS_PER_TOKEN,
    ModelCapability,
    allocate,
    estimate_tokens,
    merge_results,
    split_by_budget,
    validate_json_output,
)


def test_estimate_tokens_rounds_up():
    assert estimate_tokens("") == 1
    assert estimate_tokens("a") == 1
    assert estimate_tokens("a" * int(CHARS_PER_TOKEN * 3)) == 3


def test_capability_budget_math():
    cap = ModelCapability("m", context_tokens=2048, safe_input_ratio=0.5, reserve_tokens=512)
    assert cap.usable_input_tokens == 512          # 2048×0.5−512
    assert cap.max_input_chars == int(512 * CHARS_PER_TOKEN)
    assert cap.fits("短") is True
    assert cap.fits("字" * 10000) is False


def test_from_model_defaults_conservative():
    cap = ModelCapability.from_model({"name": "x"})
    assert cap.context_tokens == 8192
    assert cap.safe_input_ratio == 0.5
    assert cap.reserve_tokens == 512


def test_split_respects_budget_and_keeps_content():
    text = "第一句话。第二句话！第三句话？还有第四句。" * 20
    chunks = split_by_budget(text, 40)

    assert len(chunks) > 1
    assert all(0 < len(c) <= 40 for c in chunks)
    # 只管内容不丢：去掉拼接换行后应与原文一致
    assert "".join(chunks).replace("\n", "") == text.replace("\n", "")


def test_split_hard_splits_oversized_sentence():
    chunks = split_by_budget("没有任何句号的超长句" * 50, 30)
    assert all(len(c) <= 30 for c in chunks)
    assert "".join(chunks) == "没有任何句号的超长句" * 50


def test_allocate_prefers_smallest_fitting_model():
    small = ModelCapability("small", context_tokens=1024, reserve_tokens=0, safe_input_ratio=1.0)
    big = ModelCapability("big", context_tokens=8192, reserve_tokens=0, safe_input_ratio=1.0)
    plan, unassigned = allocate(["短文本"], [big, small])
    assert unassigned == []
    assert plan[0]["model"] == "small"


def test_allocate_marks_unassigned_when_nothing_fits():
    tiny = ModelCapability("tiny", context_tokens=100, reserve_tokens=0, safe_input_ratio=1.0)
    plan, unassigned = allocate(["字" * 1000], [tiny])
    assert plan == []
    assert unassigned[0]["reason"]


def test_merge_results_orders_and_skips_empty():
    merged = merge_results([
        {"index": 2, "text": "C"},
        {"index": 0, "text": "A"},
        {"index": 1, "text": ""},
    ])
    assert merged == "A\nC"


def test_validate_json_output_ok_and_fail():
    assert validate_json_output('{"a": 1, "b": 2}', ["a"]) == {"a": 1, "b": 2}
    with pytest.raises(ValueError):
        validate_json_output('{"a": 1}', ["b"])
    with pytest.raises(ValueError):
        validate_json_output("不是JSON", [])


def test_simulation_baseline_empty_vs_router_complete():
    """模拟口径：整段直塞超预算→空跑；路由拆解后每块都装得下→全部完成"""
    task = "长材料逐段处理并保留关键数字。" * 200
    small = ModelCapability("small", context_tokens=1024, reserve_tokens=0,
                            safe_input_ratio=1.0)

    baseline_empty = not small.fits(task)
    chunks = split_by_budget(task, small.max_input_chars)
    plan, unassigned = allocate(chunks, [small])
    outputs = ["" if not small.fits(chunks[p["index"]]) else "ok" for p in plan]
    empty_chunks = sum(1 for o in outputs if not o)

    assert baseline_empty is True          # 基线空跑
    assert unassigned == []                # 拆解后没有装不下的
    assert empty_chunks == 0               # 分块全部完成
    assert len(outputs) == len(chunks)
