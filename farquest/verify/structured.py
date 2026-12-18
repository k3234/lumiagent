"""结构化输出契约（schema arm）——让"只能靠再生成修复"的错误真实发生。

背景（2026-10-17 修复验收）：
  公开 90 题的修复回路从未触发再生成。根因不是数据不够"坏"，而是 hard 档的
  verifier 没声明 output_schema —— schema / required 检查空转，唯一可达的
  numeric_inconsistent 又正好被确定性补丁吃掉，`regenerate` 成了死代码。
  本契约把输出约束显式化，使 schema_invalid / field_missing / type_mismatch
  这类**机械补丁修不了、只能重答**的错误真实出现。

契约（最小两字段）：
  answer      str    最终答案（判分只判这个字段）
  confidence  float  0~1 的把握度（用于验证"模型是否按契约产出结构"）

两条硬约束：
  1. 判分可回退：judge 前用 unwrap_answer() 取 answer；解析失败回退原文。
     回退不等于放行——verifier 会同时报 schema_invalid → fail-visible，不美化。
  2. 提示词同源：再生成复用与首轮完全相同的 query（含本指令），否则修复回路
     会产出"另一种格式"，验证永远过不了。
"""
from __future__ import annotations

import json
from typing import Any, Optional

SCHEMA_SPEC: dict[str, str] = {"answer": "str", "confidence": "float"}

# 取值约束（与 SCHEMA_SPEC 配套；由 Verifier.output_constraints 执行）。
# 只写可机器判定的约束：answer 非空由 required 的 _is_blank 覆盖，此处只需数值区间。
SCHEMA_CONSTRAINTS: dict[str, dict] = {
    "answer": {"non_empty": True},
    "confidence": {"min": 0.0, "max": 1.0},
}

SCHEMA_INSTRUCTION = (
    "\n\n请严格只输出一个 JSON 对象，不要输出任何额外文字、解释或 Markdown 代码块：\n"
    '{"answer": <最终答案，字符串>, "confidence": <0 到 1 之间的小数>}\n'
    "answer 必须直接给出结论本身；confidence 表示你对答案的把握程度。"
)


def augment_query(query: str, enabled: bool = True) -> str:
    """把结构化指令拼到用户问题尾部（enabled=False 时原样返回，保持旧口径）。"""
    return f"{query}{SCHEMA_INSTRUCTION}" if enabled else query


def _parse_object(text: Optional[str]) -> Optional[dict]:
    if not text or not text.strip():
        return None
    try:
        obj: Any = json.loads(text)
    except (ValueError, TypeError):
        return None
    return obj if isinstance(obj, dict) else None


def is_structured(text: Optional[str]) -> bool:
    """能否解析为 JSON 对象（只判结构，不判字段是否齐全）。"""
    return _parse_object(text) is not None


def unwrap_answer(text: Optional[str]) -> Optional[str]:
    """取 answer 字段作为判分文本；解析失败或缺字段则回退原文。

    绝不把缺失的 answer 伪造成空串——回退原文能让 judge 如实判 0 分，
    并与 verifier 的 schema 错误形成"双重证据"。
    """
    if not text:
        return text
    obj = _parse_object(text)
    if obj is None:
        return text
    ans = obj.get("answer")
    if isinstance(ans, bool) or not isinstance(ans, (str, int, float)):
        return text
    return str(ans)


# ============================================================================
# 故障注入（实验专用）：有真值地验收"验证 + 修复"能力
# ============================================================================
# 为什么需要注入：实测模型对 JSON 契约 100% 合规（schema arm 冒烟 6/6），
# 良性流量下再生成分支永远不被触发。要测量修复能力，只能人为制造已知故障，
# 再看"检出率 / 修复率 / 残留失败"三个量——真值由注入点确定，不靠模型自述。

FAULT_MODES = ("strip_json", "drop_field", "truncate_json")


def corrupt_output(content: str, mode: str) -> str:
    """把一份（可能合规的）输出破坏成指定故障形态。

    strip_json     去掉结构只留答案正文  → schema_invalid
    drop_field     保留 JSON 但删一个必填字段 → schema_field_missing
    truncate_json  截断 JSON            → schema_invalid（解析失败）

    无法进一步破坏时原样返回（不抛错、不伪造新故障），由上层如实记录。
    """
    text = content or ""
    if mode == "truncate_json":
        return text[: max(1, len(text) // 2)] if text else ""

    obj = _parse_object(text)
    if mode == "drop_field":
        if obj is None:
            return text
        broken = dict(obj)
        if "confidence" in broken:
            broken.pop("confidence")
        elif "answer" in broken:
            broken.pop("answer")
        else:
            return text
        return json.dumps(broken, ensure_ascii=False)

    if mode == "strip_json":
        if obj is None:
            return text
        ans = obj.get("answer")
        if isinstance(ans, bool) or not isinstance(ans, (str, int, float)):
            return text
        return f"答案是：{ans}"

    raise ValueError(f"未知故障类型：{mode}（允许：{FAULT_MODES}）")
