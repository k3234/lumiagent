#!/usr/bin/env python3
"""metrics.py —— Task 8：从 trace_log 汇总指标，对照 SPRC 目标线

目标（SPRC Task 8，规划值）：p50<10s / p95<30s / cost<$0.05
    首过验证>80% / repair<15% / 缓存命中>20% / 任务成功>90%

设计：纯函数两层——load_traces（读 JSONL）+ summarize（算指标）。
不引入 numpy：分位数用最朴素的"排序取位"法，样本量小足够准。
"""

import json
import math
from pathlib import Path

# 目标线常量：summarize 的对照锚点（规划值，非实测承诺）
TARGETS = {
    "p50_ms": 10_000,        # p50 < 10s
    "p95_ms": 30_000,        # p95 < 30s
    "avg_cost_usd": 0.05,    # cost < $0.05（中位口径，这里先给均值线）
    "first_pass_rate": 0.80, # 首过验证 > 80%
    "repair_rate": 0.15,     # repair < 15%
    "cache_hit_rate": 0.20,  # 缓存命中 > 20%
    "success_rate": 0.90,    # 任务成功 > 90%
}


def load_traces(path: Path) -> list[dict]:
    """读 trace JSONL 为记录列表；文件不存在返回空表（首日运行合法状态）。"""
    if not path.exists():
        return []
    with open(path, "r", encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def _percentile(sorted_values: list[float], q: float) -> float:
    """最近秩法取分位数：q∈[0,1]，返回第 ceil(q*n) 小的值。"""
    if not sorted_values:
        return 0.0
    idx = max(0, math.ceil(q * len(sorted_values)) - 1)
    return sorted_values[idx]


def summarize(records: list[dict]) -> dict:
    """把一批 trace 记录汇总成对照目标的指标字典。"""
    total = len(records)
    if total == 0:
        return {"total": 0, "empty": True}

    latencies = sorted(r["total_ms"] for r in records)
    ok_count = sum(1 for r in records if r["status"] == "ok")
    cache_hits = sum(1 for r in records if r.get("cache_hit", "none") != "none")
    verified = [r for r in records if r.get("verify_first_pass") is not None]
    first_pass = sum(1 for r in verified if r["verify_first_pass"])
    repaired = sum(1 for r in records if r.get("repair_rounds", 0) > 0)

    return {
        "total": total,
        "p50_ms": round(_percentile(latencies, 0.50), 1),
        "p95_ms": round(_percentile(latencies, 0.95), 1),
        "avg_cost_usd": round(sum(r.get("cost_usd", 0.0) for r in records) / total, 6),
        "success_rate": round(ok_count / total, 4),
        "cache_hit_rate": round(cache_hits / total, 4),
        # 分母只数进过 verifier 的请求：没验证的不该稀释首过率
        "first_pass_rate": round(first_pass / len(verified), 4) if verified else None,
        "repair_rate": round(repaired / total, 4),
    }


def compare_with_targets(summary: dict) -> dict:
    """逐指标对照目标线，给出 pass/fail（供人工看板或 CI 断言）。"""
    if summary.get("empty"):
        return {"no_data": True}
    checks = {
        "p50_ms": summary["p50_ms"] < TARGETS["p50_ms"],
        "p95_ms": summary["p95_ms"] < TARGETS["p95_ms"],
        "avg_cost_usd": summary["avg_cost_usd"] < TARGETS["avg_cost_usd"],
        "success_rate": summary["success_rate"] > TARGETS["success_rate"],
        "cache_hit_rate": summary["cache_hit_rate"] > TARGETS["cache_hit_rate"],
        "repair_rate": summary["repair_rate"] < TARGETS["repair_rate"],
    }
    fp = summary.get("first_pass_rate")
    if fp is not None:
        checks["first_pass_rate"] = fp > TARGETS["first_pass_rate"]
    return checks
