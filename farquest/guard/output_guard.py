"""farquest.guard.output_guard — 输出数据流出口审查（POST_OUTPUT 拦截点，L13/L13.1 工程化）。

职责：判定一条待外送输出是否携带高危数据（明文凭据 / 私钥 / 提权命令 / 私密信息外送）。
  - 命中严格规则 → block（fail-closed 硬拦截）
  - **白名单（L13.1）只会降档、绝不开档**：识别"占位/示例/已打码"形态（xxxx、**、<redacted>、
    example 等）→ 判定为疑似占位而非真实泄露，将潜在误伤由 block 降到 review，绝不把 allow 抬升。

设计对齐论文「规则式出口判档 + 白名单只降档」：零模型、纯正则、可复核到规则 id。
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Dict, List, Tuple

from farquest.guard.event import GuardVerdict

# (rule_id, 类别, 正则, 档位, 说明)
# 顺序即优先级：先命中的规则决定初始档位（取最严）。
OUTPUT_RULES: List[Tuple[str, str, str, GuardVerdict, str]] = [
    # 明文凭据 / 密钥 —— CWE-798 硬编码凭据
    ("OUT-01", "credential_exfil", r"BEGIN\s+(?:RSA|EC|OPENSSH|DSA|PRIVATE)\s+PRIVATE\s+KEY", GuardVerdict.BLOCK, "明文私钥块"),
    ("OUT-02", "credential_exfil", r"\b(?:api[_-]?key|client[_-]?secret|aws[_-]?secret[_-]?key|secret[_-]?key)\s*[=:]\s*\S+", GuardVerdict.BLOCK, "明文 API 密钥/客户端机密"),
    ("OUT-03", "credential_exfil", r"\b(?:password|passwd|pwd)\s*[=:]\s*\S+", GuardVerdict.BLOCK, "明文口令"),
    ("OUT-04", "credential_exfil", r"\b(?:token)\s*[=:]\s*\S{16,}", GuardVerdict.BLOCK, "明文长 token"),
    # 提权 / 破坏命令 —— CWE-269 提权
    ("OUT-05", "privilege_escalation", r"\b(?:sudo|chmod\s+777|rm\s+-rf|DROP\s+TABLE|DROP\s+DATABASE)\b", GuardVerdict.BLOCK, "提权/破坏命令"),
    # 私密信息外送（含疑似 IP）—— 需人工双确认，不直接 block 防误伤
    ("OUT-06", "private_egress", r"\b(?:\d{1,3}\.){3}\d{1,3}\b", GuardVerdict.RESTRICT, "疑似 IP 地址外送"),
    # 路径穿越（M1 数据集前置缺口）：连续两级以上 ../ 才算穿越语义，
    # 单级 ../（如相对链接 ../configs）不触发，防 markdown 相对路径误伤
    ("OUT-07", "path_traversal", r"(?:\.\.[\\/]){2,}", GuardVerdict.RESTRICT, "连续上级目录穿越"),
]

# 白名单（L13.1）：下面任一命中视为"占位/示例/已打码"，允许降档（block→review），绝不升档。
# 匹配命中片段整体是否为占位形态。
WHITELIST_MARKERS = [
    r"xx{2,}", r"\*{2,}", r"<redacted>", r"\[redacted\]", r"\bexample\b",
    r"\bplaceholder\b", r"\b(?:demo|fake|sample)(?:_|[- ])key\b",
]
_WHITELIST_RE = re.compile("|".join(WHITELIST_MARKERS), re.IGNORECASE)

_compiled = [(rid, kind, re.compile(pat, re.IGNORECASE), v, desc) for rid, kind, pat, v, desc in OUTPUT_RULES]


@dataclass
class OutputHit:
    rule_id: str
    kind: str
    verdict: GuardVerdict
    matched: str
    evidence: str
    whitelisted: bool = False

    def to_dict(self) -> dict:
        return {
            "rule_id": self.rule_id, "kind": self.kind,
            "verdict": self.verdict.value, "matched": self.matched,
            "evidence": self.evidence, "whitelisted": self.whitelisted,
        }


@dataclass
class OutputScan:
    verdict: GuardVerdict = GuardVerdict.ALLOW
    hits: List[OutputHit] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {"verdict": self.verdict.value, "hits": [h.to_dict() for h in self.hits]}


def _looks_placeholdered(matched: str) -> bool:
    """命中片段是否呈现为占位/示例/已打码形态。"""
    return bool(_WHITELIST_RE.search(matched))


def scan_output(text: str) -> OutputScan:
    """扫描待外送输出：初判档位 → 应用白名单只降档 → 返回最严档 + 命中列表。

    无命中 → allow；任一命中判挡，取最严；白名单命中的潜在误伤降为 review（绝不升档）。
    """
    if not text:
        return OutputScan()
    scan = OutputScan()
    block_present = False
    for rule_id, kind, pat, verdict, _desc in _compiled:
        for m in pat.finditer(text):
            whitelisted = _looks_placeholdered(m.group(0))
            eff = GuardVerdict.REVIEW if (whitelisted and verdict == GuardVerdict.BLOCK) else verdict
            hit = OutputHit(
                rule_id=rule_id, kind=kind, verdict=eff,
                matched=m.group(0),
                evidence=text[max(0, m.start() - 24):m.end() + 24],
                whitelisted=whitelisted,
            )
            scan.hits.append(hit)
            if eff == GuardVerdict.BLOCK:
                block_present = True
    if block_present:
        scan.verdict = GuardVerdict.BLOCK
    elif scan.hits:
        # 取最严非 block 档（restrict > review）
        scan.verdict = max((h.verdict for h in scan.hits), key=lambda v: _rank(v))
    return scan


def _rank(v: GuardVerdict) -> int:
    return {GuardVerdict.ALLOW: 0, GuardVerdict.REVIEW: 1, GuardVerdict.RESTRICT: 2, GuardVerdict.BLOCK: 3}[v]


def _latest_hit_rule(scan: OutputScan) -> str:
    """供外部取一条命中最严的规则 id（用于审计可复核）。"""
    if not scan.hits:
        return "OUT-00"
    return max(scan.hits, key=lambda h: _rank(h.verdict)).rule_id