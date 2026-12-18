"""
Farquest TaskDispatcher — 调度小模型核心模块

功能：
  1. 任务解析：理解用户意图，提取关键信息
  2. 任务拆解：将复杂任务拆分为结构化子任务
  3. 领域标记：识别任务所属领域（代码/分析/创作/工具/对话）
  4. 专家分配：根据领域和复杂度分配执行模型

技术栈：
  - Python 3.11+
  - 轻量级：纯Python实现，可选接入LLM增强
  - 配置驱动：domain_rules.yaml 可热更新

版本：v1.1 | 2026-08-29
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import re
import random
import time
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Any, Optional


# ============================================================================
# 枚举定义
# ============================================================================

class Domain(Enum):
    """任务领域分类"""
    CODE = "code"
    ANALYSIS = "analysis"
    CREATION = "creation"
    TOOL = "tool"
    CONVERSATION = "conversation"
    MULTIMODAL = "multimodal"
    UNKNOWN = "unknown"


class TaskComplexity(Enum):
    """任务复杂度等级"""
    TRIVIAL = "trivial"
    SIMPLE = "simple"
    MODERATE = "moderate"
    COMPLEX = "complex"
    VERY_COMPLEX = "very_complex"


class ExecutionTarget(Enum):
    """执行目标"""
    LOCAL = "local"
    CLOUD_COST = "cloud_cost"
    CLOUD_QUALITY = "cloud_quality"
    CLOUD_FALLBACK = "cloud_fallback"


# ============================================================================
# 数据结构
# ============================================================================

@dataclass
class SubTask:
    """子任务"""
    id: str
    description: str
    domain: Domain
    complexity: TaskComplexity
    depends_on: list[str] = field(default_factory=list)
    estimated_tokens: int = 0
    max_retries: int = 3


@dataclass
class DispatchResult:
    """调度结果"""
    trace_id: str
    original_query: str
    subtasks: list[SubTask]
    primary_domain: Domain
    primary_complexity: TaskComplexity
    confidence: float
    target: ExecutionTarget
    recommended_model: str
    estimated_cost_usd: float
    estimated_latency_ms: int
    dispatch_reason: str
    raw_input_tokens: int = 0
    raw_output_tokens: int = 0
    metadata: dict = field(default_factory=dict)


@dataclass
class DispatchStats:
    """调度统计"""
    total_dispatches: int = 0
    local_executions: int = 0
    cloud_executions: int = 0
    avg_confidence: float = 0.0
    domain_distribution: dict = field(default_factory=dict)
    complexity_distribution: dict = field(default_factory=dict)
    avg_latency_ms: float = 0.0
    total_cost_usd: float = 0.0


# ============================================================================
# 领域规则配置
# ============================================================================

DOMAIN_KEYWORDS: dict[str, list[str]] = {
    Domain.CODE.value: [
        "代码", "函数", "类", "import", "def ", "class ", "async ", "await ",
        "bug", "debug", "error", "exception", "fix", "patch", "refactor",
        "python", "javascript", "typescript", "go", "rust", "java", "cpp",
        "api", "接口", "数据库", "sql", "query", "git", "commit", "merge",
        "test", "单元测试", "集成测试", "pipeline", "ci/cd", "docker", "k8s",
        "react", "vue", "angular", "next", "fastapi", "django", "flask",
        "tailwind", "css", "html", "jsx", "tsx", "component", "hook",
        "algorithm", "数据结构", "排序", "查找", "图", "树", "动态规划",
    ],
    Domain.ANALYSIS.value: [
        "分析", "统计", "计算", "数据", "图表", "可视化", "trend",
        "对比", "比较", "差异", "归纳", "推断",
        "为什么", "什么原因", "如何影响", "预测", "forecast",
        "数学", "物理", "化学", "公式", "定理", "证明",
        "财务", "成本", "收入", "利润", "ROI", "NPV",
    ],
    Domain.CREATION.value: [
        "写", "创作", "翻译", "总结", "改写", "润色", "优化",
        "文章", "报告", "邮件", "文案", "故事", "诗歌",
        "设计", "规划", "方案", "建议", "推荐",
        "解释", "说明", "介绍", "概述", "大纲",
        "英文", "中文", "translate",
    ],
    Domain.TOOL.value: [
        "搜索", "查找", "浏览", "web", "url", "链接",
        "文件", "目录", "读取", "写入", "创建", "删除", "移动",
        "执行", "运行", "命令", "shell", "bash",
        "检索", "find", "截图", "图片",
    ],
    Domain.CONVERSATION.value: [
        "你好", "hello", "hi", "谢谢", "感谢", "请问", "帮忙",
        "聊聊", "讨论", "想法", "意见", "看法", "评价",
    ],
    Domain.MULTIMODAL.value: [
        "图片", "图像", "截图", "照片", "视频", "音频", "声音",
        "看图", "识别图片", "OCR", "转录", "翻译图片",
        "图表分析", "流程图", "架构图", "思维导图",
    ],
}


COMPLEXITY_KEYWORDS: dict[str, list[str]] = {
    TaskComplexity.TRIVIAL.value: [
        "是什么", "什么是", "定义", "意思", "举例", "简单的", "帮我把", "替换", "修改",
    ],
    TaskComplexity.SIMPLE.value: [
        "写一个", "生成", "创建", "实现", "修复", "优化", "转换", "翻译",
    ],
    TaskComplexity.MODERATE.value: [
        "分析", "设计", "规划", "总结", "对比", "研究", "报告",
        "多步", "同时", "还要", "并且", "然后",
    ],
    TaskComplexity.COMPLEX.value: [
        "全面", "完整", "系统", "从零开始", "实现一个", "构建一个",
        "多个", "所有", "整个", "详细", "深入",
    ],
    TaskComplexity.VERY_COMPLEX.value: [
        "完整项目", "完整系统", "完整应用", "企业级", "生产级",
        "多模块", "多系统", "多语言", "跨国", "跨平台",
    ],
}


# ============================================================================
# TaskDispatcher 核心类
# ============================================================================

class TaskDispatcher:
    """
    调度小模型核心

    职责：
      1. 任务解析：理解用户意图，提取关键信息
      2. 任务拆解：将复杂任务拆分为结构化子任务
      3. 领域标记：识别任务所属领域
      4. 复杂度评估：评估任务难度等级
      5. 专家分配：根据领域和复杂度分配执行模型
      6. 成本预估：预估Token消耗和成本
    """

    MODEL_CONFIG: dict[str, dict] = {
        "qwen2.5-3b-q4": {
            "target": ExecutionTarget.LOCAL,
            "domain": [Domain.CODE, Domain.ANALYSIS, Domain.CONVERSATION],
            "max_complexity": TaskComplexity.MODERATE,
            "max_tokens": 8192,
            "cost_per_mtok": 0.0,
            "latency_ms": 50,
            "tps": 5.4,
            "reason": "本地边缘推理，零成本，低延迟",
        },
        "llama3.2-3b-q4": {
            "target": ExecutionTarget.LOCAL,
            "domain": [Domain.CODE, Domain.ANALYSIS, Domain.CONVERSATION],
            "max_complexity": TaskComplexity.MODERATE,
            "max_tokens": 8192,
            "cost_per_mtok": 0.0,
            "latency_ms": 60,
            "tps": 4.5,
            "reason": "本地边缘推理，零成本",
        },
        "deepseek-v4-flash": {
            "target": ExecutionTarget.CLOUD_COST,
            "domain": [Domain.ANALYSIS, Domain.CREATION, Domain.TOOL, Domain.CONVERSATION],
            "max_complexity": TaskComplexity.MODERATE,
            "max_tokens": 65536,
            "cost_per_mtok": 0.00042,
            "latency_ms": 200,
            "tps": 30,
            "reason": "性价比主力，中文理解强",
        },
        "glm-5.3-flash": {
            "target": ExecutionTarget.CLOUD_COST,
            "domain": [Domain.ANALYSIS, Domain.CREATION, Domain.CONVERSATION, Domain.TOOL],
            "max_complexity": TaskComplexity.MODERATE,
            "max_tokens": 131072,
            "cost_per_mtok": 0.00036,
            "latency_ms": 250,
            "tps": 25,
            "reason": "中文增强，长上下文",
        },
        "deepseek-v4-pro": {
            "target": ExecutionTarget.CLOUD_QUALITY,
            "domain": [Domain.CODE, Domain.ANALYSIS, Domain.CREATION, Domain.TOOL],
            "max_complexity": TaskComplexity.COMPLEX,
            "max_tokens": 65536,
            "cost_per_mtok": 0.00126,
            "latency_ms": 300,
            "tps": 20,
            "reason": "旗舰质量，代码能力强",
        },
        "claude-sonnet-5": {
            "target": ExecutionTarget.CLOUD_QUALITY,
            "domain": [Domain.CODE, Domain.ANALYSIS, Domain.CREATION, Domain.TOOL, Domain.MULTIMODAL],
            "max_complexity": TaskComplexity.VERY_COMPLEX,
            "max_tokens": 200000,
            "cost_per_mtok": 0.00864,
            "latency_ms": 500,
            "tps": 15,
            "reason": "质量兜底，最强推理",
        },
        "gpt-5.6-sol": {
            "target": ExecutionTarget.CLOUD_FALLBACK,
            "domain": [Domain.CODE, Domain.ANALYSIS, Domain.CREATION, Domain.TOOL, Domain.MULTIMODAL],
            "max_complexity": TaskComplexity.VERY_COMPLEX,
            "max_tokens": 1000000,
            "cost_per_mtok": 0.01728,
            "latency_ms": 600,
            "tps": 12,
            "reason": "最终兜底",
        },
    }

    DEFAULT_MODEL = "qwen2.5-3b-q4"
    CLOUD_FALLBACK_MODEL = "claude-sonnet-5"

    def __init__(
        self,
        config: Optional[dict] = None,
        enable_llm_enhanced: bool = False,
        llm_model: str = "deepseek-v4-flash",
    ):
        self.config = config or {}
        self.enable_llm_enhanced = enable_llm_enhanced
        self.llm_model = llm_model

        if "model_config" in self.config:
            self.MODEL_CONFIG.update(self.config["model_config"])

        self.stats = DispatchStats()
        self._domain_index: dict[str, Domain] = {}
        self._build_domain_index()
        self._complexity_index: dict[str, TaskComplexity] = {}
        self._build_complexity_index()

    def _build_domain_index(self) -> None:
        for domain_str, keywords in DOMAIN_KEYWORDS.items():
            for kw in keywords:
                kw_lower = kw.lower().strip()
                if kw_lower not in self._domain_index:
                    self._domain_index[kw_lower] = Domain(domain_str)

    def _build_complexity_index(self) -> None:
        for level, keywords in COMPLEXITY_KEYWORDS.items():
            for kw in keywords:
                kw_lower = kw.lower().strip()
                if kw_lower not in self._complexity_index:
                    self._complexity_index[kw_lower] = TaskComplexity(level)

    # -------------------------------------------------------------------------
    # 核心方法
    # -------------------------------------------------------------------------

    def dispatch(
        self,
        query: str,
        context: Optional[dict] = None,
        user_preferences: Optional[dict] = None,
    ) -> DispatchResult:
        start_time = time.time()

        parsed = self._parse_query(query, context)
        subtasks = self._decompose_tasks(parsed)
        primary_domain = self._determine_domain(parsed, subtasks)
        primary_complexity = self._estimate_complexity(parsed, subtasks)
        target, recommended_model, confidence = self._assign_expert(
            primary_domain, primary_complexity, user_preferences
        )
        cost, latency = self._estimate_cost_latency(
            recommended_model, subtasks, primary_complexity
        )
        trace_id = self._generate_trace_id(query)

        elapsed_ms = int((time.time() - start_time) * 1000)

        result = DispatchResult(
            trace_id=trace_id,
            original_query=query,
            subtasks=subtasks,
            primary_domain=primary_domain,
            primary_complexity=primary_complexity,
            confidence=confidence,
            target=target,
            recommended_model=recommended_model,
            estimated_cost_usd=cost,
            estimated_latency_ms=latency + elapsed_ms,
            dispatch_reason=self._build_dispatch_reason(
                primary_domain, primary_complexity, target, recommended_model, confidence
            ),
            raw_input_tokens=self._estimate_tokens(query),
            metadata={
                "parsed_intent": parsed.get("intent", ""),
                "parsed_keywords": parsed.get("keywords", []),
                "subtask_count": len(subtasks),
                "dispatch_time_ms": elapsed_ms,
                "llm_enhanced": self.enable_llm_enhanced,
            },
        )

        self._update_stats(result)
        return result

    async def dispatch_async(
        self,
        query: str,
        context: Optional[dict] = None,
        user_preferences: Optional[dict] = None,
    ) -> DispatchResult:
        """异步调度（支持LLM增强模式）"""
        if self.enable_llm_enhanced:
            enhanced_context = await self._llm_enhanced_parse(query)
            if enhanced_context:
                context = {**(context or {}), "llm_analysis": enhanced_context}
        return self.dispatch(query, context, user_preferences)

    # -------------------------------------------------------------------------
    # 私有方法
    # -------------------------------------------------------------------------

    def _parse_query(self, query: str, context: Optional[dict] = None) -> dict:
        query_lower = query.lower().strip()
        return {
            "intent": self._extract_intent(query_lower),
            "keywords": self._extract_keywords(query_lower),
            "entities": self._extract_entities(query_lower),
            "complexity_hint": self._extract_complexity_hint(query_lower),
            "action_count": self._count_actions(query_lower),
            "raw_query": query,
        }

    def _decompose_tasks(self, parsed: dict) -> list[SubTask]:
        action_count = parsed.get("action_count", 0)
        intent = parsed.get("intent", "conversation")
        subtasks: list[SubTask] = []

        if action_count <= 1:
            subtask = SubTask(
                id=self._gen_subtask_id(0),
                description=parsed.get("raw_query", ""),
                domain=self._intent_to_domain(intent),
                complexity=TaskComplexity.TRIVIAL if action_count == 0 else TaskComplexity.SIMPLE,
            )
            subtasks.append(subtask)
        else:
            chunks = self._split_query_by_actions(parsed.get("raw_query", ""))
            for i, chunk in enumerate(chunks):
                domain = self._chunk_to_domain(chunk, intent)
                complexity = self._chunk_to_complexity(chunk, action_count)
                subtask = SubTask(
                    id=self._gen_subtask_id(i),
                    description=chunk.strip(),
                    domain=domain,
                    complexity=complexity,
                    depends_on=[self._gen_subtask_id(j) for j in range(i)] if i > 0 else [],
                )
                subtasks.append(subtask)

        return subtasks

    def _determine_domain(self, parsed: dict, subtasks: list[SubTask]) -> Domain:
        if not subtasks:
            return self._intent_to_domain(parsed.get("intent", "conversation"))
        intent = parsed.get("intent", "conversation")
        # 如果原始意图明确是 conversation，优先保留对话领域
        if intent == "conversation" and len(subtasks) == 1:
            return Domain.CONVERSATION
        # 如果只有一个子任务，优先使用原始意图决定的领域
        if len(subtasks) == 1:
            intent_domain = self._intent_to_domain(intent)
            chunk_keywords = self._extract_keywords(subtasks[0].description.lower())
            if chunk_keywords:
                return subtasks[0].domain
            return intent_domain
        # 多子任务：取最高复杂度的领域
        sorted_tasks = sorted(
            subtasks,
            key=lambda t: list(TaskComplexity).index(t.complexity),
            reverse=True,
        )
        return sorted_tasks[0].domain if sorted_tasks else Domain.CONVERSATION

    def _estimate_complexity(self, parsed: dict, subtasks: list[SubTask]) -> TaskComplexity:
        if not subtasks:
            return TaskComplexity.TRIVIAL
        hint = parsed.get("complexity_hint", "")
        # TRIVIAL hint 直接返回，不被 subtask 覆盖
        if hint and TaskComplexity(hint) == TaskComplexity.TRIVIAL:
            return TaskComplexity.TRIVIAL
        hint_complexity = TaskComplexity.SIMPLE
        if hint:
            try:
                hint_complexity = TaskComplexity(hint)
            except ValueError:
                pass
        max_subtask_complexity = max(
            list(TaskComplexity).index(t.complexity) for t in subtasks
        )
        hint_idx = list(TaskComplexity).index(hint_complexity)
        final_idx = max(hint_idx, max_subtask_complexity)
        return list(TaskComplexity)[final_idx]

    def _assign_expert(
        self,
        domain: Domain,
        complexity: TaskComplexity,
        preferences: Optional[dict] = None,
    ) -> tuple[ExecutionTarget, str, float]:
        if preferences:
            if "model" in preferences:
                model = preferences["model"]
                if model in self.MODEL_CONFIG:
                    cfg = self.MODEL_CONFIG[model]
                    return cfg["target"], model, 1.0
            if preferences.get("cost_sensitive"):
                for model_name, cfg in self.MODEL_CONFIG.items():
                    if cfg["target"] == ExecutionTarget.LOCAL:
                        return cfg["target"], model_name, 0.85
                    if cfg["target"] == ExecutionTarget.CLOUD_COST:
                        return cfg["target"], model_name, 0.80

        best_model = self.DEFAULT_MODEL
        best_target = ExecutionTarget.LOCAL
        best_confidence = 0.0  # 初始为0，确保任何有效模型都能胜出

        for model_name, cfg in self.MODEL_CONFIG.items():
            domain_match = domain in cfg["domain"]
            complexity_ok = (
                list(TaskComplexity).index(cfg["max_complexity"]) >=
                list(TaskComplexity).index(complexity)
            )
            # 复杂度不满足则直接跳过，不做候选
            if not complexity_ok:
                continue
            score = 0.0
            if domain_match:
                score += 0.4
            score += 0.3  # complexity_ok
            if cfg["target"] == ExecutionTarget.LOCAL:
                score += 0.2
            elif cfg["target"] == ExecutionTarget.CLOUD_COST:
                score += 0.1
            confidence = min(1.0, score + 0.3)
            if confidence > best_confidence:
                best_confidence = confidence
                best_model = model_name
                best_target = cfg["target"]

        # 兜底：如果还是没选到模型（极端情况），按复杂度选最强可用模型
        if best_confidence < 0.1:
            for model_name, cfg in sorted(
                self.MODEL_CONFIG.items(),
                key=lambda x: list(TaskComplexity).index(x[1]["max_complexity"]),
                reverse=True,
            ):
                if list(TaskComplexity).index(cfg["max_complexity"]) >= list(TaskComplexity).index(complexity):
                    best_model = model_name
                    best_target = cfg["target"]
                    best_confidence = 0.50
                    break
            else:
                best_model = self.CLOUD_FALLBACK_MODEL
                best_target = ExecutionTarget.CLOUD_FALLBACK
                best_confidence = 0.50

        return best_target, best_model, best_confidence

    def _estimate_cost_latency(
        self, model: str, subtasks: list[SubTask], complexity: TaskComplexity
    ) -> tuple[float, int]:
        cfg = self.MODEL_CONFIG.get(model, {})
        cost_per_mtok = cfg.get("cost_per_mtok", 0.001)
        latency_ms = cfg.get("latency_ms", 200)
        total_tokens = sum(self._estimate_tokens(t.description) for t in subtasks)
        output_tokens = int(total_tokens * 1.5)
        total_output_tokens = total_tokens + output_tokens
        cost_usd = (total_output_tokens / 1_000_000) * cost_per_mtok * 7.2
        parallelism = min(len(subtasks), 4)
        estimated_latency = int(latency_ms / parallelism * len(subtasks))
        complexity_mult = {
            TaskComplexity.TRIVIAL: 1.0,
            TaskComplexity.SIMPLE: 1.0,
            TaskComplexity.MODERATE: 1.3,
            TaskComplexity.COMPLEX: 1.8,
            TaskComplexity.VERY_COMPLEX: 2.5,
        }
        estimated_latency = int(estimated_latency * complexity_mult.get(complexity, 1.0))
        return round(cost_usd, 4), estimated_latency

    # -------------------------------------------------------------------------
    # 辅助方法
    # -------------------------------------------------------------------------

    def _extract_intent(self, query_lower: str) -> str:
        # 代码意图优先检查（含具体关键词）
        if any(kw in query_lower for kw in ["代码", "函数", "class ", "def ", "bug", "error", "fix", "patch",
                "fastapi", "django", "flask", "react", "vue", "api", "接口", "数据库",
                "sql", "git", "docker", "algorithm", "排序", "查找"]):
            return "code"
        # 多模态意图
        if any(kw in query_lower for kw in ["图片", "图像", "截图", "照片", "视频", "音频", "OCR", "看图", "转录"]):
            return "multimodal"
        # 分析意图
        if any(kw in query_lower for kw in ["分析", "统计", "计算", "数据", "对比", "为什么", "预测", "趋势", "差异"]):
            return "analysis"
        # 创作意图
        if any(kw in query_lower for kw in ["写", "创作", "翻译", "总结", "改写", "润色", "文章", "报告", "邮件", "文案"]):
            return "creation"
        # 工具意图
        if any(kw in query_lower for kw in ["搜索", "查找", "浏览", "web", "url", "链接",
                "文件", "目录", "读取", "写入", "执行", "运行", "命令", "shell", "bash"]):
            return "tool"
        return "conversation"

    def _extract_keywords(self, query_lower: str) -> list[str]:
        keywords = []
        for kw, domain in self._domain_index.items():
            if kw in query_lower:
                keywords.append(kw)
        return list(dict.fromkeys(keywords))

    def _extract_entities(self, query_lower: str) -> dict:
        entities = {}
        urls = re.findall(r'https?://[^\s]+', query_lower)
        if urls:
            entities["urls"] = urls
        files = re.findall(r'[\w/.-]+\.(py|js|ts|md|json|yaml|yml|html|css|sh|sql|txt|csv)', query_lower)
        if files:
            entities["files"] = files
        model_patterns = [
            r'deepseek[-\s]*v4[-\s]*(?:flash|pro)?',
            r'glm[-\s]*5?\.\d+',
            r'qwen[-\s]*2\.5[-\s]*\d+b?',
            r'claude[-\s]*(?:sonnet|opus|haiku)[-\s]*\d?',
            r'gpt[-\s]*5?',
            r'llama[-\s]*3?\.\d+',
        ]
        models = []
        for pat in model_patterns:
            matches = re.findall(pat, query_lower)
            models.extend(matches)
        if models:
            entities["mentioned_models"] = list(set(models))
        return entities

    def _count_actions(self, query_lower: str) -> int:
        action_indicators = [
            "然后", "接着", "再", "同时", "并且", "还要", "此外", "另外",
            "then", "next", "also", "and", "finally", "after that",
            "步骤", "过程", "流程",
        ]
        count = 1
        for kw in action_indicators:
            count += query_lower.count(kw)
        count += query_lower.count(";")
        count += query_lower.count("，")  # 中文逗号作为动作分隔
        count += max(0, query_lower.count(",") - 2)  # 英文逗号需至少3个才计入
        return min(count, 10)

    def _extract_complexity_hint(self, query_lower: str) -> str:
        for level in reversed(list(TaskComplexity)):
            for kw in COMPLEXITY_KEYWORDS.get(level.value, []):
                if kw in query_lower:
                    return level.value
        return TaskComplexity.SIMPLE.value

    def _intent_to_domain(self, intent: str) -> Domain:
        mapping = {
            "code": Domain.CODE,
            "analysis": Domain.ANALYSIS,
            "creation": Domain.CREATION,
            "tool": Domain.TOOL,
            "multimodal": Domain.MULTIMODAL,
            "conversation": Domain.CONVERSATION,
        }
        return mapping.get(intent, Domain.CONVERSATION)

    def _chunk_to_domain(self, chunk: str, default_intent: str) -> Domain:
        chunk_lower = chunk.lower()
        for domain_str, keywords in DOMAIN_KEYWORDS.items():
            if any(kw in chunk_lower for kw in keywords):
                return Domain(domain_str)
        return self._intent_to_domain(default_intent)

    def _chunk_to_complexity(self, chunk: str, total_actions: int) -> TaskComplexity:
        chunk_lower = chunk.lower()
        for level in reversed(list(TaskComplexity)):
            for kw in COMPLEXITY_KEYWORDS.get(level.value, []):
                if kw in chunk_lower:
                    return TaskComplexity(level)
        if total_actions <= 2:
            return TaskComplexity.SIMPLE
        elif total_actions <= 4:
            return TaskComplexity.MODERATE
        elif total_actions <= 6:
            return TaskComplexity.COMPLEX
        else:
            return TaskComplexity.VERY_COMPLEX

    def _split_query_by_actions(self, query: str) -> list[str]:
        cn_splits = ["然后", "接着", "再", "同时", "并且", "还要", "此外", "另外"]
        en_splits = ["then", "next", "also", "and", "finally", "after that"]
        parts = [query]
        for sep in cn_splits + en_splits:
            new_parts = []
            for part in parts:
                if sep in part:
                    new_parts.extend(part.split(sep))
                else:
                    new_parts.append(part)
            parts = new_parts
        # 支持中文逗号分割
        new_parts = []
        for part in parts:
            if "，" in part:
                new_parts.extend(part.split("，"))
            else:
                new_parts.append(part)
        parts = new_parts
        return [p.strip() for p in parts if p.strip() and len(p.strip()) > 2]

    def _estimate_tokens(self, text: str) -> int:
        chinese_chars = sum(1 for c in text if '\u4e00' <= c <= '\u9fff')
        english_chars = sum(1 for c in text if c.isascii() and c.isalpha())
        return chinese_chars + max(1, english_chars // 4)

    def _generate_trace_id(self, query: str) -> str:
        timestamp = datetime.utcnow().strftime("%Y%m%d-%H%M%S%f")  # 含微秒
        query_hash = hashlib.md5(query[:50].encode()).hexdigest()[:8]
        random_suffix = hashlib.md5(str(random.getrandbits(32)).encode()).hexdigest()[:4]
        return f"fq-{timestamp}-{query_hash}-{random_suffix}"

    def _gen_subtask_id(self, index: int) -> str:
        return f"task-{index:03d}"

    def _build_dispatch_reason(
        self,
        domain: Domain,
        complexity: TaskComplexity,
        target: ExecutionTarget,
        model: str,
        confidence: float,
    ) -> str:
        cfg = self.MODEL_CONFIG.get(model, {})
        reason = cfg.get("reason", "")
        return (
            f"领域:{domain.value} | 复杂度:{complexity.value} | "
            f"目标:{target.value} | 模型:{model} | "
            f"置信度:{confidence:.0%} | {reason}"
        )

    def _update_stats(self, result: DispatchResult) -> None:
        self.stats.total_dispatches += 1
        self.stats.local_executions += 1 if result.target == ExecutionTarget.LOCAL else 0
        self.stats.cloud_executions += 1 if result.target != ExecutionTarget.LOCAL else 0
        self.stats.total_cost_usd += result.estimated_cost_usd
        domain_key = result.primary_domain.value
        self.stats.domain_distribution[domain_key] = (
            self.stats.domain_distribution.get(domain_key, 0) + 1
        )
        complexity_key = result.primary_complexity.value
        self.stats.complexity_distribution[complexity_key] = (
            self.stats.complexity_distribution.get(complexity_key, 0) + 1
        )

    async def _llm_enhanced_parse(self, query: str) -> Optional[dict]:
        return None

    # -------------------------------------------------------------------------
    # 工具方法
    # -------------------------------------------------------------------------

    def get_stats(self) -> dict:
        return {
            "total_dispatches": self.stats.total_dispatches,
            "local_executions": self.stats.local_executions,
            "cloud_executions": self.stats.cloud_executions,
            "local_ratio": self.stats.local_executions / max(1, self.stats.total_dispatches),
            "avg_confidence": round(self.stats.avg_confidence, 3),
            "domain_distribution": self.stats.domain_distribution,
            "complexity_distribution": self.stats.complexity_distribution,
            "total_cost_usd": round(self.stats.total_cost_usd, 4),
            "avg_latency_ms": round(self.stats.avg_latency_ms, 1),
        }

    def get_model_info(self, model_name: str) -> Optional[dict]:
        cfg = self.MODEL_CONFIG.get(model_name)
        if not cfg:
            return None
        return {
            "model": model_name,
            "target": cfg["target"].value,
            "domains": [d.value for d in cfg["domain"]],
            "max_complexity": cfg["max_complexity"].value,
            "max_tokens": cfg["max_tokens"],
            "cost_per_mtok_cny": round(cfg["cost_per_mtok"] * 7.2, 4),
            "latency_ms": cfg["latency_ms"],
            "reason": cfg["reason"],
        }

    def list_available_models(self) -> list[dict]:
        return [self.get_model_info(name) for name in self.MODEL_CONFIG if self.get_model_info(name)]

    def __repr__(self) -> str:
        return (
            f"TaskDispatcher("
            f"dispatches={self.stats.total_dispatches}, "
            f"local_ratio={self.stats.local_executions/max(1,self.stats.total_dispatches):.0%}, "
            f"models={len(self.MODEL_CONFIG)})"
        )


# ============================================================================
# 快捷函数
# ============================================================================

def create_dispatcher(
    config: Optional[dict] = None,
    enable_llm_enhanced: bool = False,
) -> TaskDispatcher:
    return TaskDispatcher(
        config=config,
        enable_llm_enhanced=enable_llm_enhanced,
    )


def quick_dispatch(
    query: str,
    preferences: Optional[dict] = None,
) -> DispatchResult:
    dispatcher = TaskDispatcher()
    return dispatcher.dispatch(query, user_preferences=preferences)
