#!/usr/bin/env python3
"""trace.py —— Task 8：每请求一条追踪（request_id → router → calls → … → result）

SPRC Task 8 规定 trace 覆盖链路：
    request_id → router → calls(config/token/latency/cost)
    → verifier → repair → cache → result

设计：RequestTrace 是一个"分段秒表"——
  begin_stage/end_stage 成对使用，每段记 {name, elapsed_ms, detail}；
  finish() 收口打一行 JSONL（学 routing_log / cache_log 的追加模式）。

为什么每请求一条而非每段一条：指标层（metrics.py）要算
p50/p95/成本/命中率，一条记录 = 一个完整样本，聚合才有意义。
"""

import json
import os
import time
import uuid
from pathlib import Path
from typing import Optional


class RequestTrace:
    """单请求追踪：分段计时 + 指标字段 + JSONL 收口。"""

    def __init__(self, request_id: Optional[str] = None):
        self.request_id = request_id or uuid.uuid4().hex[:12]
        self.ts = time.time()
        self.stages: list[dict] = []
        # 指标字段：与 Task 8 目标一一对应，留空 = 未发生/未统计
        self.status = "running"          # ok / error
        self.cost_usd = 0.0
        self.cache_hit = "none"          # none / exact / semantic
        self.verify_first_pass: Optional[bool] = None
        self.repair_rounds = 0
        self._t0 = time.perf_counter()
        self._stage_start: Optional[tuple] = None   # (name, perf_counter, detail)

    # ---- 分段计时 ----

    def begin_stage(self, name: str, detail: Optional[dict] = None) -> None:
        """开启一段计时；未 end 就 begin 视为编程错误，直接抛出（fail fast）。"""
        if self._stage_start is not None:
            raise RuntimeError(f"stage '{self._stage_start[0]}' 未 end_stage 就 begin '{name}'")
        self._stage_start = (name, time.perf_counter(), detail)

    def end_stage(self, detail: Optional[dict] = None) -> None:
        """收口当前段，追加进 stages。"""
        if self._stage_start is None:
            raise RuntimeError("end_stage 没有对应的 begin_stage")
        name, start, begin_detail = self._stage_start
        elapsed_ms = (time.perf_counter() - start) * 1000
        merged = {**(begin_detail or {}), **(detail or {})}
        self.stages.append({"name": name, "elapsed_ms": round(elapsed_ms, 3), **merged})
        self._stage_start = None

    # ---- 收口 ----

    def finish(self, status: str = "ok") -> dict:
        """结束追踪：算总耗时，落一行 JSONL，返回该记录。"""
        if self._stage_start is not None:
            raise RuntimeError(f"stage '{self._stage_start[0]}' 未 end_stage 不许 finish")
        self.status = status
        total_ms = (time.perf_counter() - self._t0) * 1000
        record = {
            "request_id": self.request_id,
            "ts": self.ts,
            "status": self.status,
            "total_ms": round(total_ms, 3),
            "cost_usd": self.cost_usd,
            "cache_hit": self.cache_hit,
            "verify_first_pass": self.verify_first_pass,
            "repair_rounds": self.repair_rounds,
            "stages": self.stages,
        }
        with open(_trace_path(), "a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
        return record


def _trace_path() -> Path:
    """环境变量 TRACE_LOG_PATH 可覆盖，默认 output/trace_log.jsonl。"""
    env = os.environ.get("TRACE_LOG_PATH")
    if env:
        return Path(env)
    return Path(__file__).resolve().parents[2] / "output" / "trace_log.jsonl"
