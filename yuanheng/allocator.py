#!/usr/bin/env python3
"""allocator.py —— 条件激活决策点（确定性规则，零模型调用）

定位与边界（docs/POSITIONING_MIDDLE_PATH_v1.md）：
- §3 三形态：A 条件检索 / B 条件工具 / C 条件深度；本模块只判「该不该激活」，不执行
- §7 第 5 条：激活规则先确定性、后学习
- 不新增 FFN 专家、不做 token 级门控（§7 第 1 条）

接入方式（core.py）：
- YUANHENG_ALLOC=off（默认）：不判定，事件流行为不变
- YUANHENG_ALLOC=shadow：只把 activated_by / activation_mode 写进事件流，不改路由
  → 用来在真实流量上测激活率 a，成本与今天完全一样
- live 模式留给 P1：P1 未开，本模块不提供执行入口

0.2.0（2026-12-13）：补英文词表。0.1.0 只有中文关键词，语料补测里
中文 10.50% vs 英文 0.38%（27 倍）——英文 query 系统性漏判，属尺子坏了。
中文词表保持原样，英文用词边界匹配（避免 script 命中 JavaScript 之外的误伤）。

规则只读请求文本，不看模型输出；每条规则一个固定 id，便于回放与审计。
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Dict

__version__ = "0.2.0"

# 产物词表：出现多个产物说明单次回答通常不够装
_ARTIFACT_ZH = ("函数", "接口", "模块", "脚本")
_ARTIFACT_EN = re.compile(
    r"\b(functions?|interfaces?|modules?|scripts?)\b", re.IGNORECASE)
_MULTI_QUANT_ZH = re.compile(r"(两个|三个|四个|五个|多个|\d+\s*个)")
_MULTI_QUANT_EN = re.compile(
    r"\b(two|three|four|five|multiple|\d+)\s+(?:\w+\s+){0,2}"
    r"(functions?|interfaces?|modules?|scripts?)\b", re.IGNORECASE)
# 多步标记：≥2 个说明需要计划，而不是一句回答
_STEP_MARKERS_ZH = ("首先", "其次", "然后", "最后", "接着", "第一步", "第二步", "第三步")
_STEP_MARKERS_EN = re.compile(
    r"\b(first|then|next|finally|afterwards|step\s*[123])\b", re.IGNORECASE)
_ENUM = re.compile(r"(?:^|\n)\s*(?:\d{1,2}[\.、)]|[一二三四五六][、.)])")
# 形态 A：需要外部信息（检索/查表）
_INFO_ZH = ("查一下", "搜索", "检索", "最新", "官网", "引用", "资料来源", "文档链接")
_INFO_EN = re.compile(
    r"\b(search|look\s+up|latest|official\s+site|docs?|documentation|"
    r"citation|sources?)\b", re.IGNORECASE)
# 形态 B：写 + 验证，天然有验证器
_VERIFY_ZH = ("测试", "验证", "跑通", "断言", "单元测试")
_VERIFY_EN = re.compile(
    r"\b(tests?|testing|verify|assert|assertion|unit\s+tests?)\b", re.IGNORECASE)
_BUILD_ZH = ("写", "实现", "编写", "重构", "修复", "修改")
_BUILD_EN = re.compile(
    r"\b(write|implement|code|refactor|fix|modify|build)\b", re.IGNORECASE)


@dataclass(frozen=True)
class Allocation:
    """一次判定结果：activated=False 时 rule_id 为空串。"""

    activated: bool
    rule_id: str = ""
    features: Dict[str, int] = field(default_factory=dict)


def _count_zh(terms, text):
    return sum(text.count(t) for t in terms)


def decide(text: str, *, task_type: str = "chat") -> Allocation:
    """判定一次请求是否需要激活外部资源；纯函数，同输入必同输出。

    只对单入口 chat 请求判定：plan / orchestrate 是用户显式命令，
    本身已经是「激活」，再判一次会把两个口径混在一起（P0 踩过的坑）。

    优先级从「产物多」到「需查证」，命中即返回第一条（规则不叠加），
    保证回放时口径唯一；features 一并返回，便于核对是哪条特征触发。
    中英词表分别计数后相加，features 的键保持不变，老账可直接对比。
    """
    if task_type != "chat" or not text or not text.strip():
        return Allocation(False, "", {})
    t = text.strip()
    feats = {
        "artifacts": _count_zh(_ARTIFACT_ZH, t) + len(_ARTIFACT_EN.findall(t)),
        "multi_quant": len(_MULTI_QUANT_ZH.findall(t)) + len(_MULTI_QUANT_EN.findall(t)),
        "step_markers": (_count_zh(_STEP_MARKERS_ZH, t)
                         + len(_STEP_MARKERS_EN.findall(t))),
        "enumerations": len(_ENUM.findall(t)),
        "semicolons": t.count("；") + t.count(";"),
        "info": _count_zh(_INFO_ZH, t) + len(_INFO_EN.findall(t)),
        "verify": _count_zh(_VERIFY_ZH, t) + len(_VERIFY_EN.findall(t)),
        "build": _count_zh(_BUILD_ZH, t) + len(_BUILD_EN.findall(t)),
    }

    # R1 形态 B：一次要多个产物（「三个函数」「three functions」或产物词 ≥2）
    if (feats["multi_quant"] and feats["artifacts"] >= 1) or feats["artifacts"] >= 2:
        return Allocation(True, "R1_MULTI_ARTIFACT", feats)

    # R2 形态 B：多步任务（≥2 个步骤标记 / ≥2 条编号 / ≥2 个分号）
    if (feats["step_markers"] >= 2 or feats["enumerations"] >= 2
            or feats["semicolons"] >= 2):
        return Allocation(True, "R2_MULTI_STEP", feats)

    # R3 形态 A：需要外部信息（检索/查表）
    if feats["info"] >= 1:
        return Allocation(True, "R3_EXTERNAL_INFO", feats)

    # R4 形态 B：写 + 验证，交给工具/测试
    if feats["verify"] >= 1 and feats["build"] >= 1:
        return Allocation(True, "R4_VERIFY_BUILD", feats)

    return Allocation(False, "", feats)
