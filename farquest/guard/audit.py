"""farquest.guard — 统一安全审查审计（JSONL 追加，可复核到规则/行号）。

每条 GuardEvent 落一行 JSON，含点/档位/rule_id/证据/行号，满足「审计可复核到规则/行号」。
默认落盘 output/guard_audit.jsonl，可用环境变量 GUARD_AUDIT_PATH 覆盖。
"""
from __future__ import annotations

import json
import os
import time
import uuid
from pathlib import Path
from typing import Optional, Union

from farquest.guard.event import GuardEvent, GuardResult

_DEFAULT_AUDIT_PATH = os.environ.get(
    "GUARD_AUDIT_PATH",
    str(Path(__file__).resolve().parent.parent.parent / "output" / "guard_audit.jsonl"),
)


class GuardAudit:
    """逐事件/逐结果追加审计。audit_path 显式传入时优先，其次环境变量。"""

    def __init__(self, audit_path: Optional[Union[str, Path]] = None):
        self._path = Path(audit_path or _DEFAULT_AUDIT_PATH)
        self.recent: list = []  # 内存审计（测试断言用），持久化同入 JSONL

    @staticmethod
    def _utcnow() -> str:
        import datetime
        return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="milliseconds")

    def append_event(self, event: GuardEvent) -> dict:
        rec = {
            "ts": self._utcnow(),
            "audit_id": uuid.uuid4().hex[:12],
            **event.to_dict(),
        }
        self.recent.append(rec)
        self._write(rec)
        return rec

    def append_result(self, result: GuardResult) -> None:
        rec = {
            "ts": self._utcnow(),
            "audit_id": uuid.uuid4().hex[:12],
            "allowed": result.allowed,
            "decision": result.decision.value,
            "events": [e.to_dict() for e in result.events],
        }
        self.recent.append(rec)
        self._write(rec)

    def _write(self, rec: dict) -> None:
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            with open(self._path, "a", encoding="utf-8") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        except OSError:
            pass  # 审计文件不可写不阻断主流程，内存审计已保留

    def clear_recent(self) -> None:
        self.recent.clear()