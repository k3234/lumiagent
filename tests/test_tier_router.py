# tests/test_tier_router.py —— Task 3 验收：三条验收 → 三个测试函数

import json
import time

from farquest.routing.tier_router import route

def test_deterministic():
    """验收1：同输入 → 同路径。"""
    r1 = route("code", "simple")
    r2 = route("code", "simple")
    # TODO-1：断言两次的 tier 相等 且 source 相等（elapsed_ms 允许不同，别比它）
    assert r1["tier"] == r2["tier"]
    assert r1["source"] == r2["source"]

def test_overhead_under_50ms():
    """验收2：规则新增开销 <50ms（外钟测整层）。"""
    t0 = time.perf_counter()
    route("code", "simple")
    elapsed_ms = (time.perf_counter() - t0) * 1000
    print(f"实际耗时：{elapsed_ms:.3f} ms")
    # TODO-2：断言 elapsed_ms 小于 50
    assert elapsed_ms < 50

def test_log_six_fields():
    """验收3：routing_log 记录六字段齐全。"""
    route("analysis", "simple")   # 先写一条日志
    with open("output/routing_log.jsonl", "r", encoding="utf-8") as f:
        lines = f.readlines()
    record = json.loads(lines[-1])   # JSONL：最后一行 = 刚写的最新记录
    expected = {"ts", "domain", "complexity", "tier", "source", "elapsed_ms"}
    # TODO-3：断言 record 的全部键 == expected（提示：set(record) 可取出键的集合）
    assert set(record) == expected