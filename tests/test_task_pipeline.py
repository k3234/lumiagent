# tests/test_task_pipeline.py — 编排闭环：计划 / 授权 / 分派 / 合并

from yuanheng.task_pipeline import (
    build_plan,
    execute_plan,
    needs_confirmation,
    render_plan,
)

# 小本地模型（可用 512 tokens ≈ 768 字）+ 大云端模型
MODELS = [
    {"name": "small-local", "type": "local", "context_tokens": 2048,
     "safe_input_ratio": 0.5, "reserve_tokens": 512},
    {"name": "big-cloud", "type": "cloud", "context_tokens": 8192,
     "safe_input_ratio": 0.5, "reserve_tokens": 512},
]


def test_build_plan_splits_and_stays_local():
    task = "把这段材料逐段处理并保留关键数字。" * 300
    plan = build_plan(task, MODELS)

    assert plan["chunk_count"] > 1
    assert plan["unassigned"] == []
    assert plan["cloud_steps"] == 0            # 按最小预算拆，云端不参与执行
    assert plan["local_steps"] == plan["chunk_count"]
    assert all(s["model"] == "small-local" for s in plan["plan"])


def test_route_fn_supplies_intent():
    plan = build_plan("短任务", MODELS, route_fn=lambda _t: {"intent": "代码生成"})
    assert plan["intent"] == {"intent": "代码生成"}


def test_no_models_returns_error():
    plan = build_plan("任务", [])
    assert plan["error"]
    assert plan["plan"] == []


def test_confirmation_gate():
    big_plan = {"chunk_count": 5, "unassigned": []}
    small_plan = {"chunk_count": 2, "unassigned": []}
    assert needs_confirmation(big_plan) is True          # 块数超阈值
    assert needs_confirmation(big_plan, preauthorized=True) is False
    assert needs_confirmation(small_plan) is False
    assert needs_confirmation({"chunk_count": 1, "unassigned": [{"index": 0}]}) is True


def test_execute_merges_in_order_and_counts_local():
    task = "第一句处理内容。第二句处理内容。" * 200
    plan = build_plan(task, MODELS)

    def fake_executor(model, chunk):
        return {"text": f"{model}::{len(chunk)}"}

    out = execute_plan(plan, fake_executor)
    assert out["metrics"]["empty_runs"] == 0
    assert out["metrics"]["cloud_steps"] == 0
    lines = out["merged"].splitlines()
    assert len(lines) == plan["chunk_count"]
    assert all(line.startswith("small-local::") for line in lines)


def test_unassigned_chunks_never_executed():
    # 手动构造：第 0 块装不下，只有第 1 块能跑
    plan = {
        "chunks": ["超长块", "可跑块"],
        "plan": [{"index": 1, "model": "small-local", "tokens": 10, "type": "local"}],
        "unassigned": [{"index": 0, "tokens": 9999, "reason": "装不下"}],
        "chunk_count": 2,
        "local_steps": 1,
        "cloud_steps": 0,
    }
    calls = []

    def fake_executor(model, chunk):
        calls.append(chunk)
        return {"text": "ok"}

    out = execute_plan(plan, fake_executor)
    assert calls == ["可跑块"]                 # 装不下的块不执行，绝不空跑
    assert out["metrics"]["unassigned"] == 1


def test_render_plan_mentions_models_and_counts():
    plan = build_plan("短任务", MODELS)
    text = render_plan(plan)
    assert "块数" in text and "small-local" in text
