# tests/test_task_memory.py — 追加写账本、完成压缩、未完成检测、交接摘要

from yuanheng.task_memory import TaskMemory, handoff_block, task_id


def _mem(tmp_path):
    return TaskMemory(path=str(tmp_path / "mem.jsonl"), max_snippet=40)


def test_record_and_load_steps(tmp_path):
    mem = _mem(tmp_path)
    tid = task_id("写一个排序函数")
    mem.record(tid, 1, "code", "worker", "local", tokens_in=10, tokens_out=20, seconds=1.5)

    rows = mem.load(tid)

    assert len(rows) == 1
    assert rows[0]["kind"] == "step"
    assert rows[0]["tokens_out"] == 20


def test_handoff_block_skips_self_and_empty(tmp_path):
    """规划注入：只带别的任务的非空摘要；同一任务不自我循环。"""
    mem = _mem(tmp_path)
    mem.record(task_id("旧任务"), 1, "answer", "worker", "local", seconds=1)
    mem.finish(task_id("旧任务"), "旧任务完成：写了排序函数")

    block = handoff_block(mem, "新任务")

    assert "写了排序函数" in block
    assert block.count("- ") == 1
    assert handoff_block(mem, "旧任务") == ""
    assert handoff_block(None, "新任务") == ""


def test_finish_compresses_and_reports(tmp_path):
    mem = _mem(tmp_path)
    tid = task_id("t1")
    mem.record(tid, 1, "answer", "worker", "local", seconds=1)
    mem.record(tid, 2, "code", "worker", "local", status="error",
               error="语法错误", branch="branch-a")

    summary = mem.finish(tid)

    assert summary["kind"] == "summary"
    assert summary["steps"] == 2
    assert summary["errors"] == 1
    assert summary["branches"] == ["branch-a"]
    assert "1/2" in summary["summary"]


def test_pending_lists_only_unfinished(tmp_path):
    mem = _mem(tmp_path)
    done, open_task = task_id("done"), task_id("open")
    mem.record(done, 1, "answer", "worker", "local")
    mem.finish(done)
    mem.record(open_task, 1, "answer", "worker", "local")

    assert mem.pending() == [open_task]


def test_handoff_returns_recent_summaries(tmp_path):
    mem = _mem(tmp_path)
    for index in range(3):
        tid = task_id(f"task-{index}")
        mem.record(tid, 1, "answer", "worker", "local")
        mem.finish(tid, summary=f"第{index}个任务完成")

    out = mem.handoff(limit=2)

    assert [row["summary"] for row in out] == ["第1个任务完成", "第2个任务完成"]


def test_long_text_is_truncated(tmp_path):
    mem = _mem(tmp_path)
    tid = task_id("t")
    mem.record(tid, 1, "answer", "worker", "local", output_digest="x" * 200)

    assert len(mem.load(tid)[0]["output_digest"]) == 40


def test_task_id_is_stable_and_distinct():
    assert task_id("same") == task_id("same")
    assert task_id("a") != task_id("b")
