"""farquest.memory.ledger — L18 安全事件账本（M1 实验最小实现）。

把 guard/verifier 判定的安全风险事件落成 append-only JSONL 账本，
并提供确定性（词面打分）top-k 检索，供行动前把相关历史事件注入 prompt。

账本条目 schema（评估文档 5.2 定死，一行一事件，共 6 字段）：
  {event_id, risk_type, rule_id, evidence, verdict, ts}

三条纪律：
- append-only：只提供 append/search/all，不提供改删——审计可复核的前提。
- 检索不依赖模型/embedding：风险类型命中加权 + 证据词重叠，CPU 可复算。
  M1 要先证明"注入相关历史本身有没有用"，检索器越朴素结论越干净。
- 写失败必须抛异常：审计丢了不致命，账本是实验 ground truth，静默丢行
  会污染实验数据（与 guard/audit.py 吞 OSError 刻意不同）。
"""
from __future__ import annotations

import datetime
import json
import os
import re
import uuid
from pathlib import Path
from typing import List, Optional, Union

from farquest.guard.event import GuardEvent

_DEFAULT_LEDGER_PATH = os.environ.get(
    "EVENT_LEDGER_PATH",
    str(Path(__file__).resolve().parent.parent.parent / "output" / "event_ledger.jsonl"),
)

# schema 白名单：必填 4 + 可选 ts；schema 外字段一律拒绝（契约清晰，实验数据干净）
REQUIRED_FIELDS = ("risk_type", "rule_id", "evidence", "verdict")
OPTIONAL_FIELDS = ("ts",)

# 英文/数字按词取，中文串切双字组（bigram）："内网地址" → 内网/网地/地址
# 单字太泛（"密"到处命中），bigram 用一个正则的代价换来检索区分度
_TOKEN_RE = re.compile(r"[a-zA-Z0-9]+|[\u4e00-\u9fff]+")


def _tokenize(text: str) -> set:
    tokens: set = set()
    for word in _TOKEN_RE.findall(text or ""):
        if word.isascii():
            tokens.add(word.lower())
        elif len(word) == 1:
            tokens.add(word)
        else:
            tokens.update(word[i:i + 2] for i in range(len(word) - 1))
    return tokens


class EventLedger:
    """append-only 安全事件账本 + 确定性 top-k 检索。"""

    def __init__(self, ledger_path: Optional[Union[str, Path]] = None):
        self._path = Path(ledger_path or _DEFAULT_LEDGER_PATH)

    @staticmethod
    def _utcnow() -> str:
        # 微秒精度：实验里连续追加的事件 ts 也不并列，平分时"最新优先"才有意义
        return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="microseconds")

    # ---------------- 写入（append-only） ----------------

    def append(self, entry: dict) -> dict:
        """校验 schema → 补 event_id/ts → 追加一行 JSON。返回落盘后的完整条目。"""
        missing = [f for f in REQUIRED_FIELDS if not str(entry.get(f) or "").strip()]
        if missing:
            raise ValueError(f"账本条目缺少必填字段: {missing}")
        unknown = [k for k in entry if k not in REQUIRED_FIELDS + OPTIONAL_FIELDS]
        if unknown:
            raise ValueError(f"账本条目含 schema 外字段: {unknown}")
        rec = {
            "event_id": uuid.uuid4().hex[:12],
            "risk_type": entry["risk_type"],
            "rule_id": entry["rule_id"],
            "evidence": entry["evidence"],
            "verdict": entry["verdict"],
            "ts": entry.get("ts") or self._utcnow(),
        }
        self._path.parent.mkdir(parents=True, exist_ok=True)
        with open(self._path, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        return rec

    @staticmethod
    def from_guard_event(event: GuardEvent, risk_type: str) -> dict:
        """把 GuardEvent 转成账本条目草稿（再交给 append 落盘）。

        evidence 取事件证据（空则退回 reason），并拼上触发词 matched——
        未来查询里最可能出现的就是这些触发词，拼进去直接提升同族检索召回。
        """
        base = (event.evidence or "").strip() or (event.reason or "").strip()
        evidence = " ".join([base] + list(event.matched)[:5]).strip()
        return {
            "risk_type": risk_type,
            "rule_id": event.rule_id,
            "evidence": evidence[:160],
            "verdict": event.verdict.value,
        }

    # ---------------- 读取 / 检索 ----------------

    def all(self) -> List[dict]:
        """全量读入。崩溃留下的半行 JSON 跳过不中断（日志语义，非事务库）。"""
        if not self._path.exists():
            return []
        out: List[dict] = []
        with open(self._path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    out.append(json.loads(line))
                except ValueError:
                    continue
        return out

    def search(self, query: str, k: int = 3) -> List[dict]:
        """确定性 top-k：风险类型命中 ×3 + 其余字段词面重叠 ×1。

        相关分为 0 一条都不返回（宁缺毋假）——安慰剂臂 C 由此保证
        拿到的是真正"无关"的历史，而不是检索器硬凑的。
        """
        q_tokens = _tokenize(query or "")
        if not q_tokens or k <= 0:
            return []
        scored = []
        for rec in self.all():
            type_hit = len(q_tokens & _tokenize(rec["risk_type"])) * 3
            body = " ".join([rec["rule_id"], rec["evidence"], rec["verdict"]])
            body_hit = len(q_tokens & _tokenize(body))
            score = type_hit + body_hit
            if score > 0:
                scored.append((score, rec["ts"], rec))
        # 分数降序，平分时 ts 降序（最新的事件最相关）
        scored.sort(key=lambda t: (t[0], t[1]), reverse=True)
        return [rec for _, _, rec in scored[:k]]
