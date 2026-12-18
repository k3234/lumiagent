"""yuanheng/prompts.py — 内核系统提示词与输出清理（仅英文）

为什么只留英文：模型侧一旦出现中文提示，某些外部平台的风控会把“中文请求”
当成异常特征。提示词统一英文，用户侧仍可正常用中文提问，模型按提示用英文答。

两件事：
1. system_prompt()：一条短英文提示，约束直接、简短、准确、不展示思考、全英文
2. clean_output()：只删确定性的机器标记（think 块、特殊 token）与行尾空格
"""

from __future__ import annotations

import os
import re

__version__ = "0.3.0"  # 2026-12-06：删除中文提示，仅保留英文

DEFAULT_SYSTEM_PROMPT = (
    "You are an agent kernel running on an old device. "
    "Answer directly and lead with the conclusion. Do not repeat the question. "
    "Do not show your reasoning. State uncertainty when you are unsure. "
    "Provide complete, runnable code. Reply in English only; never output Chinese "
    "characters; use correct grammar and spelling."
)

# 只清理确定的机器标记：模型自带的思考块与对话特殊 token
_THINK_BLOCK = re.compile(r"<think(?:ing)?>.*?</think(?:ing)?>", re.IGNORECASE | re.DOTALL)
_SPECIAL_TOKEN = re.compile(r"<\|[^|>]{1,40}\|>")


def system_prompt():
    """默认英文提示；YUANHENG_SYSTEM_PROMPT 可整体替换（空值视为关闭）"""
    override = os.environ.get("YUANHENG_SYSTEM_PROMPT")
    if override is not None:
        return override.strip()
    return DEFAULT_SYSTEM_PROMPT


def clean_output(text):
    """删掉 think 块与特殊 token，去行尾空格与首尾空行，保留行首缩进"""
    if not text:
        return text
    cleaned = _THINK_BLOCK.sub("", text)
    cleaned = _SPECIAL_TOKEN.sub("", cleaned)
    lines = [line.rstrip() for line in cleaned.splitlines()]
    while lines and not lines[0].strip():
        lines.pop(0)
    while lines and not lines[-1].strip():
        lines.pop()
    return "\n".join(lines)
