#!/usr/bin/env python3
"""notebook.py —— 思考记录本三库（V2 任务11 第一步）

三个 JSON 文件，默认落在仓库根 memory/ 下：
  user_habits.json     用户习惯库（句式偏好、提问方式）
  task_experience.json 任务经验库（最优拆解步骤、断逻辑场景）
  error_lessons.json   错误规避库（表象 + 根源 + 策略）

本模块只负责**存取**：记录、查询、删除。
不做 LLM 自动提炼（那是任务11 第三步），也不解析语义——
第一步只要能稳定写进去、按关键词捞出来即可。

纪律：
- 写入前强制脱敏（复用 fevents.scrub），避免把手机号/密钥记进经验库
- 只追加不改写历史；删除是显式操作（/forget）
- 空 text 直接拒绝，不产生垃圾条目
"""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from farquest.fevents import scrub

__version__ = "0.1.0"

# 库名 → 文件名；顺序即展示顺序
LIBRARIES: Dict[str, str] = {
    "habit": "user_habits.json",
    "experience": "task_experience.json",
    "error": "error_lessons.json",
}

DEFAULT_ROOT = Path(__file__).resolve().parents[1] / "memory"


class Notebook:
    """三库的读写门面。root 可注入，便于测试不碰真实数据。"""

    def __init__(self, root: Optional[Path] = None):
        self.root = Path(root) if root else DEFAULT_ROOT

    # ---- 内部 ----
    def _path(self, kind: str) -> Path:
        if kind not in LIBRARIES:
            raise ValueError(f"未知库 {kind!r}，可选：{list(LIBRARIES)}")
        return self.root / LIBRARIES[kind]

    def _load(self, kind: str) -> List[Dict[str, Any]]:
        path = self._path(kind)
        if not path.exists():
            return []
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            return data if isinstance(data, list) else []
        except (json.JSONDecodeError, OSError):
            return []

    def _save(self, kind: str, rows: List[Dict[str, Any]]) -> None:
        path = self._path(kind)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")

    # ---- 对外 ----
    def add(self, kind: str, text: str, tags: Optional[List[str]] = None) -> Dict[str, Any]:
        """追加一条记录，返回落盘后的条目。text 为空直接拒绝。"""
        cleaned = scrub((text or "").strip())
        if not cleaned:
            raise ValueError("记录内容不能为空")
        rows = self._load(kind)
        entry = {
            "id": (rows[-1]["id"] + 1) if rows else 1,
            "ts": datetime.now().astimezone().isoformat(timespec="seconds"),
            "text": cleaned,
            "tags": [scrub(t) for t in (tags or []) if t],
        }
        rows.append(entry)
        self._save(kind, rows)
        return entry

    def query(self, kind: str, keyword: str = "") -> List[Dict[str, Any]]:
        """按关键词捞记录；空关键词返回全部（新的在后）。"""
        rows = self._load(kind)
        kw = (keyword or "").strip().lower()
        if not kw:
            return rows
        return [r for r in rows
                if kw in r.get("text", "").lower()
                or any(kw in t.lower() for t in r.get("tags", []))]

    def forget(self, kind: str, note_id: int) -> bool:
        """按 id 删除一条；删到了返回 True。"""
        rows = self._load(kind)
        kept = [r for r in rows if r.get("id") != note_id]
        if len(kept) == len(rows):
            return False
        self._save(kind, kept)
        return True

    def stats(self) -> Dict[str, int]:
        """各库条数，供 /insight 顶部展示。"""
        return {kind: len(self._load(kind)) for kind in LIBRARIES}
