# tests/test_observe.py —— Task 8 测试：分段计时 / JSONL 字段 / 指标汇总 / 目标对照

import pytest

from farquest.observe.trace import RequestTrace
from farquest.observe.metrics import load_traces, summarize, compare_with_targets


def test_stage_pair_timing():
    """begin/end 成对 → stages 记下名字与耗时。"""
    trace = RequestTrace("req-001")
    trace.begin_stage("router", {"tier": "fast"})
    trace.end_stage()
    trace.begin_stage("calls")
    trace.end_stage({"cost_usd": 0.01})
    assert [s["name"] for s in trace.stages] == ["router", "calls"]
    assert trace.stages[0]["tier"] == "fast"          # begin 侧 detail 并入
    assert trace.stages[1]["cost_usd"] == 0.01        # end 侧 detail 并入
    assert all(s["elapsed_ms"] >= 0 for s in trace.stages)


def test_stage_mismatch_fails_fast():
    """未 end 就 begin / 无 begin 就 end / 未收段就 finish → 全部抛错。"""
    trace = RequestTrace()
    trace.begin_stage("router")
    with pytest.raises(RuntimeError):
        trace.begin_stage("calls")
    trace.end_stage()
    with pytest.raises(RuntimeError):
        trace.end_stage()
    trace.begin_stage("calls")
    with pytest.raises(RuntimeError):
        trace.finish()
    trace.end_stage()


def test_finish_writes_jsonl(tmp_path, monkeypatch):
    """finish 落一行 JSONL，字段齐全（Task 8 trace 链路口径）。"""
    log = tmp_path / "trace_log.jsonl"
    monkeypatch.setenv("TRACE_LOG_PATH", str(log))
    trace = RequestTrace("req-002")
    trace.begin_stage("router")
    trace.end_stage()
    trace.cache_hit = "exact"
    trace.cost_usd = 0.003
    trace.verify_first_pass = True
    record = trace.finish()
    loaded = load_traces(log)
    assert len(loaded) == 1
    assert loaded[0] == record
    expected = {"request_id", "ts", "status", "total_ms", "cost_usd",
                "cache_hit", "verify_first_pass", "repair_rounds", "stages"}
    assert set(record) == expected


def make_records() -> list[dict]:
    """合成 10 条 trace：延迟 100..1000，2 条缓存命中，1 条失败，
    8 条进 verifier 且 6 条首过，2 条有 repair——比例心算可验。"""
    records = []
    for i in range(10):
        records.append({
            "request_id": f"req-{i:03d}",
            "ts": 0.0,
            "status": "error" if i == 9 else "ok",
            "total_ms": 100.0 * (i + 1),
            "cost_usd": 0.001,
            "cache_hit": "exact" if i < 2 else "none",
            "verify_first_pass": (i < 6) if i < 8 else None,
            "repair_rounds": 1 if i in (6, 7) else 0,
            "stages": [],
        })
    return records


def test_summarize_math():
    """指标心算对照：p50=500 p95=1000 命中率0.2 首过0.75 repair0.2 成功0.9。"""
    s = summarize(make_records())
    assert s["total"] == 10
    assert s["p50_ms"] == 500.0          # 排序第 ceil(0.5*10)=5 位（下标4）→ 500
    assert s["p95_ms"] == 1000.0         # 第 ceil(0.95*10)=10 位
    assert s["avg_cost_usd"] == 0.001
    assert s["cache_hit_rate"] == 0.2
    assert s["first_pass_rate"] == 0.75  # 6/8
    assert s["repair_rate"] == 0.2
    assert s["success_rate"] == 0.9


def test_compare_with_targets():
    """对照函数：合成数据成本达标、repair 超线 → 各自给出 True/False。"""
    checks = compare_with_targets(summarize(make_records()))
    assert checks["avg_cost_usd"] is True      # 0.001 < 0.05
    assert checks["repair_rate"] is False      # 0.2 > 0.15 超线
    assert checks["p95_ms"] is True            # 1000ms < 30s


def test_empty_is_honest():
    """空日志不算达标也不报错：empty 标记 + 对照返回 no_data。"""
    assert summarize([]) == {"total": 0, "empty": True}
    assert compare_with_targets(summarize([])) == {"no_data": True}
