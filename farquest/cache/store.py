#!/usr/bin/env python3
"""store.py —— Task 7：三级缓存存储（L1 精确 / L2 语义 / L3 执行）

用户裁决（2026-10-14）：相似度用 difflib + 0.95；内存 dict + JSONL 落盘。

三层语义（对照 SPRC "L1 精确→L2 语义→L3 执行"）：
  L1 精确：键完全相等才命中——构造上零假阳
  L2 语义：同 task_type + 同版本前提下，输入相似度 ≥ 0.95 才回放
  L3 执行：只收 verifier 通过的执行结果入库——垃圾进不来缓存

假阳为什么比 miss 更糟：miss 只多花一次生成成本；假阳把旧答案
当新答案交付，错误直接到达用户。所以 L2 用 0.95 的保守阈值，
宁可漏配，不可错配。
"""

import json
import os
import time
from difflib import SequenceMatcher
from pathlib import Path
from typing import Optional

from farquest.cache.key import build_cache_key, current_versions, normalize_input

# L2 保守阈值：≥ 此值才允许语义回放（可构造时传入覆盖，测试用）
DEFAULT_SEMANTIC_THRESHOLD = 0.95


class CacheEntry:
    """一条缓存记录：键成分 + 结果 + 入库门槛标记。"""

    def __init__(self, normalized: str, task_type: str, result: dict, verified: bool):
        self.normalized = normalized
        self.task_type = task_type
        self.result = result
        self.verified = verified
        self.key = build_cache_key(normalized, task_type)
        self.versions = current_versions()   # 入库时版本快照：L2 的版本闸
        self.ts = time.time()

    def to_record(self) -> dict:
        """落盘/回放用的扁平记录。"""
        return {
            "ts": self.ts,
            "key": self.key,
            "normalized_input": self.normalized,
            "task_type": self.task_type,
            "result": self.result,
            "verified": self.verified,
        }


class CacheStore:
    """三级缓存：查询顺序 L1 → L2；写入统一走 L3 门槛。

    内存 dict 负责 O(1) 查询；JSONL 只做持久化日志，
    重启时 load() 回放重建内存索引（学 tier_router 的 JSONL 追加模式）。
    """

    def __init__(self, threshold: float = DEFAULT_SEMANTIC_THRESHOLD,
                 path: Optional[Path] = None):
        self.threshold = threshold
        self.path = path or _default_path()
        self._entries: dict[str, CacheEntry] = {}   # key → entry（L1 查表）

    # ---- 查询 ----

    def lookup(self, text: str, task_type: str) -> Optional[dict]:
        """先 L1 精确，未命中再 L2 语义。命中返回 result，未命中 None。"""
        return self.lookup_hit(text, task_type)[0]

    def lookup_hit(self, text: str, task_type: str) -> tuple:
        """带命中级别的查询：(result, "exact" | "semantic" | "none")。

        trace 层要区分 exact/semantic 统计命中率，故与 lookup 分层：
        lookup 保持旧签名（测试与调用方零改动），级别查询走这里。
        """
        normalized = normalize_input(text)
        key = build_cache_key(normalized, task_type)

        # L1：精确键查表，O(1)
        entry = self._entries.get(key)
        if entry is not None:
            return entry.result, "exact"

        # L2：同 task_type 的条目里找相似输入（V1 规模 O(n) 扫描够用）
        best = self._best_semantic_match(normalized, task_type)
        if best is not None:
            return best.result, "semantic"
        return None, "none"

    def _best_semantic_match(self, normalized: str, task_type: str) -> Optional[CacheEntry]:
        """假阳防线核心：版本 + task_type + 相似度三闸，任一不过就不回放。"""
        now_versions = current_versions()
        best_entry: Optional[CacheEntry] = None
        best_score = 0.0
        for entry in self._entries.values():
            if entry.versions != now_versions:      # 版本闸：旧版本条目永不回放
                continue
            if entry.task_type != task_type:
                continue
            score = SequenceMatcher(None, normalized, entry.normalized).ratio()
            if score > best_score:
                best_entry = entry
                best_score = score
        if best_score >= self.threshold:
            return best_entry
        return None

    # ---- 写入（L3 执行缓存门槛）----

    def store(self, text: str, task_type: str, result: dict, verified: bool) -> str:
        """verifier 通过（verified=True）才允许入库——L3 的执行层门槛。

        未通过验证的结果入库 = 缓存假阳的另一个来源，直接拒绝。
        返回该条目的键，便于测试与审计。
        """
        if not verified:
            return ""
        entry = CacheEntry(normalize_input(text), task_type, result, verified)
        self._entries[entry.key] = entry
        self._append(entry)
        return entry.key

    # ---- 持久化 ----

    def _append(self, entry: CacheEntry) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.path, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry.to_record(), ensure_ascii=False) + "\n")

    def load(self) -> int:
        """重启回放：JSONL → 内存 dict。返回恢复条数。"""
        if not self.path.exists():
            return 0
        restored = 0
        with open(self.path, "r", encoding="utf-8") as f:
            for line in f:
                record = json.loads(line)
                entry = CacheEntry(
                    record["normalized_input"], record["task_type"],
                    record["result"], record["verified"],
                )
                entry.ts = record["ts"]
                self._entries[entry.key] = entry
                restored += 1
        return restored

    def __len__(self) -> int:
        return len(self._entries)


def _default_path() -> Path:
    """环境变量 CACHE_LOG_PATH 可覆盖，默认 output/cache_log.jsonl。"""
    env = os.environ.get("CACHE_LOG_PATH")
    if env:
        return Path(env)
    return Path(__file__).resolve().parents[2] / "output" / "cache_log.jsonl"
