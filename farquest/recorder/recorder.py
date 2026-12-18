"""Farquest 记录员 — 多模型讨论协调器"""
from __future__ import annotations

import hashlib
import json
import time
from dataclasses import dataclass, field
from datetime import datetime
from difflib import SequenceMatcher
from typing import Any


@dataclass
class ModelDiscussion:
    """单个模型的讨论记录"""
    model_name: str
    query: str
    reasoning: str
    solution: str
    confidence: float
    timestamp: str = field(default_factory=lambda: datetime.utcnow().isoformat())


@dataclass
class DiscussionRecord:
    """一次完整的多模型讨论记录"""
    trace_id: str
    original_query: str
    participants: list[ModelDiscussion] = field(default_factory=list)
    winner_solution: str = ""
    winner_model: str = ""
    voting_result: dict = field(default_factory=dict)
    summary: str = ""


class Recorder:
    """多模型讨论记录员 — 收集、对比、投票、推荐"""

    def __init__(self, max_models: int = 3):
        self.max_models = max_models
        self._records: dict[str, list[ModelDiscussion]] = {}

    def record(self, model_name: str, query: str, response) -> None:
        """记录单个模型的响应（支持 dict 或 str）"""
        if isinstance(response, str):
            reasoning = ""
            solution = response
            confidence = 0.5
        elif isinstance(response, dict):
            reasoning = response.get("reasoning", "")
            solution = response.get("solution", response.get("steps", ""))
            if isinstance(solution, list):
                solution = "\n".join(f"{i+1}. {s}" for i, s in enumerate(solution))
            confidence = float(response.get("confidence", 0.5))
        else:
            reasoning = ""
            solution = str(response)
            confidence = 0.5

        discussion = ModelDiscussion(
            model_name=model_name,
            query=query,
            reasoning=reasoning,
            solution=str(solution),
            confidence=confidence,
        )
        self._records.setdefault(query, []).append(discussion)

    def synthesize(self, query: str, top_k: int = 3) -> DiscussionRecord:
        """综合所有记录，返回推荐方案"""
        participants = self._records.get(query, [])
        if not participants:
            return DiscussionRecord(
                trace_id=self._gen_trace_id(query),
                original_query=query,
                summary="无讨论记录",
            )

        # 按置信度排序，取 top_k
        sorted_participants = sorted(participants, key=lambda x: x.confidence, reverse=True)[:top_k]

        # 方案聚类（fuzzy match）
        clusters = self._cluster_solutions(sorted_participants)

        # 投票统计
        voting_result = {}
        for cluster in clusters:
            key = cluster[0].solution[:80]
            voting_result[key] = len(cluster)

        # 选择最高票方案
        winner_key = max(voting_result, key=voting_result.get)
        winner_cluster = next(c for c in clusters if c[0].solution[:80] == winner_key)
        winner = winner_cluster[0]

        # 生成摘要
        summary = self._build_summary(sorted_participants, voting_result, winner_key)

        return DiscussionRecord(
            trace_id=self._gen_trace_id(query),
            original_query=query,
            participants=sorted_participants,
            winner_solution=winner.solution,
            winner_model=winner.model_name,
            voting_result=voting_result,
            summary=summary,
        )

    def get_report(self, record: DiscussionRecord) -> str:
        """生成人类可读的综合报告"""
        lines = [
            f"=== 多模型讨论报告 ===",
            f"问题: {record.original_query[:100]}",
            f"追踪ID: {record.trace_id}",
            f"",
            f"--- 参与模型 ({len(record.participants)} 个) ---",
        ]
        for p in record.participants:
            lines.append(f"  [{p.model_name}] confidence={p.confidence:.2f}")
            lines.append(f"    推理: {p.reasoning[:120]}...")
            lines.append(f"    方案: {p.solution[:120]}...")
            lines.append("")

        lines.append(f"--- 投票结果 ---")
        for solution, votes in sorted(record.voting_result.items(), key=lambda x: -x[1]):
            lines.append(f"  [{votes}票] {solution[:80]}")

        lines.append(f"")
        lines.append(f"--- 推荐方案 ---")
        lines.append(f"模型: {record.winner_model}")
        lines.append(f"方案: {record.winner_solution[:300]}")
        lines.append(f"")
        lines.append(f"--- 综合摘要 ---")
        lines.append(record.summary)

        return "\n".join(lines)

    def _cluster_solutions(self, discussions: list[ModelDiscussion]) -> list[list[ModelDiscussion]]:
        """基于 fuzzy match 聚类方案"""
        clusters: list[list[ModelDiscussion]] = []
        for d in discussions:
            placed = False
            for cluster in clusters:
                # 与簇首比较相似度
                sim = self._similarity(d.solution, cluster[0].solution)
                if sim >= 0.7:
                    cluster.append(d)
                    placed = True
                    break
            if not placed:
                clusters.append([d])
        return clusters

    @staticmethod
    def _similarity(a: str, b: str) -> float:
        """计算两个字符串的相似度"""
        a_norm = " ".join(a.lower().split())
        b_norm = " ".join(b.lower().split())
        return SequenceMatcher(None, a_norm, b_norm).ratio()

    @staticmethod
    def _gen_trace_id(query: str) -> str:
        h = hashlib.md5(query[:50].encode()).hexdigest()[:8]
        return f"rec-{int(time.time())}-{h}"

    def _build_summary(self, participants, voting_result, winner_key):
        """生成综合摘要"""
        total = sum(voting_result.values())
        winner_votes = voting_result.get(winner_key, 0)
        agreement = winner_votes / total if total > 0 else 0

        lines = [
            f"共 {len(participants)} 个模型参与讨论",
            f"方案共识度: {agreement:.0%} ({winner_votes}/{total})",
        ]
        if agreement >= 0.6:
            lines.append("结论: 高共识 — 各模型方案趋同，推荐方案可信度高")
        elif agreement >= 0.4:
            lines.append("结论: 中等共识 — 方案有一定分歧，建议人工复核")
        else:
            lines.append("结论: 低共识 — 各模型方案差异较大，需进一步分析")
        return " ".join(lines)
