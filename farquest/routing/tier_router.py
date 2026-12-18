#!/usr/bin/env python3
"""tier_router.py —— Task 3：三路档位收敛层（Fast / Standard / Hard）

定位：gateway_router 判定 domain/complexity 之后、执行之前。
职责：把 30 种 (domain, complexity) 组合收敛到 3 档；每档一条静态执行管线。
验收（SPRC Task 3）：
  1. routing_log 记 级别 / 耗时 / 候选 / 理由
  2. 同输入 → 同路径（纯查表，deterministic）
  3. 规则新增开销 < 50ms（外钟测整层）

设计：三层兜底 = None 卫兵 → 特例短路 → 覆盖层 → 默认层
      （学 rules.py 三段式 + planner.py 三层防御的迁移）
"""

import json
import os
import time
from pathlib import Path
from typing import Optional, Tuple

from farquest.routing.rules import VALID_DOMAINS

# 复杂度词表（与 rules.py 的 _COMPLEXITY_MODEL 键保持同步；rules.py 未导出，此处声明一次）
VALID_COMPLEXITIES = {"trivial", "simple", "moderate", "complex", "very_complex"}

# ── 档位表：先查覆盖层，未命中回落默认层 ──────────────────────────
DEFAULT_TIER = {
    "trivial": "fast",
    "simple": "fast",
    "moderate": "standard",
    "complex": "hard",
    "very_complex": "hard",
}

# 覆盖层：只放有明确业务理由的组合（组合键的表达力用在这里）
TIER_OVERRIDES: dict = {("analysis", "simple"): "standard"}
    # 兜底方法（上1行）：默认层可能将"standard"难度的简短问题误判为"fast"难度，将"analysis", "simple"这个组合设为"standard"难度。

# 特例短路：多模态不看复杂度，一律最重档（学 rules.py 的 multimodal 特例段）
MULTIMODAL_TIER = "hard"


def decide_tier(domain: Optional[str], complexity: Optional[str]) -> Optional[Tuple[str, str]]:
    """纯函数：查表判定档位。

    返回 (tier, source) 二元组，source ∈ {"short-circuit", "override", "default"}；
    非法输入返回 None（卫兵交给上层兜底）。

    三段式骨架（对照 rules.py 的 resolve_target_model）：
      1. 卫兵：domain 或 complexity 不在词表 → None
      2. 短路：domain == "multimodal" → (MULTIMODAL_TIER, "short-circuit")
      3. 查表：先 TIER_OVERRIDES[(domain, complexity)]，未命中回落 DEFAULT_TIER[complexity]
    """
    # 卫兵段（最终形态，就这两行）
    if domain not in VALID_DOMAINS:
        return None
    if complexity not in VALID_COMPLEXITIES:
        return None

    # 短路段
    if domain == "multimodal":
        return (MULTIMODAL_TIER, "short-circuit")

    # 查表段
    hit = TIER_OVERRIDES.get((domain, complexity))
    if hit is not None:
        return (hit, "override")
    return (DEFAULT_TIER[complexity], "default")


def _log_path() -> Path:
    """日志落盘路径：环境变量 ROUTING_LOG_PATH 可覆盖，默认 output/routing_log.jsonl。

    提示：项目根 = Path(__file__).resolve().parents[2]（tier_router 在 farquest/routing/ 下）。
    """

    env = os.environ.get("ROUTING_LOG_PATH")    # 读环境变量，没有就是 None
    if env:
        return Path(env)                             # 有覆盖值 → 包成 Path 直接用
    return Path(__file__).resolve().parents[2] / "output" / "routing_log.jsonl"


def write_routing_log(record: dict) -> None:
    """JSONL 追加写：一行一个 JSON 对象，不覆盖历史（学 compliance.py 的 audit）。"""

    with open(_log_path(), "a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")

def route(domain: Optional[str], complexity: Optional[str]) -> Optional[dict]:
    """档位层入口：判定 + 双钟计时 + 落日志。

    返回 {"tier", "source", "elapsed_ms"}；非法输入返回 None。
    elapsed_ms 用内钟（判定耗时）写入记录，供审计；
    验收的"新增开销 <50ms"由外钟/测试侧测整层，不写进本条记录。
    """

    t0 = time.perf_counter()
    result = decide_tier(domain, complexity)
    if result is None:
        return None
    decision_ms = (time.perf_counter() - t0) * 1000
    tier, source = result
    record = {"ts": time.time(),
        "domain": domain, "complexity": complexity, "tier": tier, "source": source, "elapsed_ms": decision_ms}
    write_routing_log(record)
    return {"tier": tier, "source": source, "elapsed_ms": decision_ms}