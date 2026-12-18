"""yuanheng/task_memory.py — 任务记忆账本（共同记忆 + 拆分 + 压缩 + 交接）

三条硬约束：
1. 追加写：只 append，不改旧行，崩溃后可按 task_id 重放
2. 只存摘要：输入/输出只留短摘要或哈希，secret 原文不入账
3. 完成即压缩：任务结束时写一条 summary，保留主线与分支标记
"""

from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path

__version__ = "0.1.2"  # 2026-12-06：新增 handoff_block，两条规划路径共用同一注入口径


def task_id(text):
    """任务文本 → 稳定短 id；同一任务跨会话可召回"""
    return hashlib.sha1((text or "").encode("utf-8")).hexdigest()[:12]


def handoff_block(memory, task, limit=3, max_chars=200):
    """最近完成任务摘要 → 规划上下文；跳过空摘要与当前任务自己的摘要"""
    if memory is None:
        return ""
    try:
        rows = memory.handoff(limit=limit)
    except Exception:
        return ""
    current = task_id(task)
    lines = []
    for row in rows:
        summary = (row.get("summary") or "").strip()
        if not summary or row.get("task_id") == current:
            continue
        lines.append(f"- {summary[:max_chars]}")
    return "\n".join(lines)


def _now():
    return time.strftime("%Y-%m-%dT%H:%M:%S")


class TaskMemory:
    """按任务拆分的追加写账本；一个文件存全部任务，用 task_id 区分"""

    def __init__(self, path="data/task_memory.jsonl", max_snippet=160):
        self.path = Path(path)
        self.max_snippet = max(20, int(max_snippet))

    def _append(self, record):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")

    def record(self, task_id, step_id, action, role, model_type, status="ok",
               error=None, tokens_in=0, tokens_out=0, seconds=0.0,
               input_digest="", output_digest="", branch=None):
        """记一步；调用前不写，调用完成后写，避免把未发生的执行记成事实"""
        item = {
            "kind": "step",
            "task_id": task_id,
            "step_id": int(step_id),
            "action": str(action),
            "role": str(role),
            "model_type": str(model_type),
            "branch": (str(branch)[:40] if branch else ""),
            "status": str(status),
            "error": str(error or "")[:self.max_snippet],
            "tokens_in": int(tokens_in),
            "tokens_out": int(tokens_out),
            "seconds": round(float(seconds), 3),
            "input_digest": str(input_digest)[:self.max_snippet],
            "output_digest": str(output_digest)[:self.max_snippet],
            "ts": _now(),
        }
        self._append(item)
        return item

    def finish(self, task_id, summary=""):
        """任务完成：写一条 summary 做压缩；summary 为空时按步骤自动生成"""
        steps = [r for r in self.load(task_id) if r["kind"] == "step"]
        executed = [r for r in steps if r["action"] != "plan"]  # 规划不算执行步
        failed = [r for r in steps if r["status"] != "ok"]
        item = {
            "kind": "summary",
            "task_id": task_id,
            "steps": len({r["step_id"] for r in executed}),
            "errors": len(failed),
            "branches": sorted({r["branch"] for r in executed if r["branch"]}),
            "tokens_in": sum(r["tokens_in"] for r in steps),
            "tokens_out": sum(r["tokens_out"] for r in steps),
            "seconds": round(sum(r["seconds"] for r in steps), 3),
            "summary": (summary or self._auto_summary(steps))[:400],
            "ts": _now(),
        }
        self._append(item)
        return item

    def _auto_summary(self, steps):
        executed = [r for r in steps if r["action"] != "plan"]
        failed = [r for r in executed if r["status"] != "ok"]
        text = f"完成 {len(executed) - len(failed)}/{len(executed)} 步"
        if failed:
            text += "；" + "；".join(
                f"第{r['step_id']}步{r['action']}失败：{r['error'][:60]}" for r in failed)
        return text

    def load(self, task_id):
        """读一个任务的全部记录（含 summary），按落盘顺序"""
        if not self.path.exists():
            return []
        rows = []
        for line in self.path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue
            if row.get("task_id") == task_id:
                rows.append(row)
        return rows

    def pending(self):
        """没有 summary 的任务 id：未完成，可恢复"""
        if not self.path.exists():
            return []
        done, order = set(), []
        for line in self.path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue
            tid = row.get("task_id")
            if not tid:
                continue
            if tid not in order:
                order.append(tid)
            if row.get("kind") == "summary":
                done.add(tid)
        return [tid for tid in order if tid not in done]

    def handoff(self, limit=3):
        """最近完成任务摘要，供下一任务上下文注入（只给摘要，不给原文）"""
        if not self.path.exists():
            return []
        summaries = []
        for line in self.path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue
            if row.get("kind") == "summary":
                summaries.append({
                    "task_id": row["task_id"],
                    "summary": row["summary"],
                    "errors": row["errors"],
                    "seconds": row["seconds"],
                })
        return summaries[-max(1, int(limit)):]
