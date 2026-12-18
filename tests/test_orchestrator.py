# tests/test_orchestrator.py — 第二功能：角色分工 / 调用预算 / 交叉验证 / 用户闸门

import json

from yuanheng.orchestrator import Orchestrator
from yuanheng.task_memory import TaskMemory, task_id

MODELS = [
    {"name": "qwen2.5:7b", "type": "local", "api_url": "http://127.0.0.1:11434/api/generate"},
    {"name": "deepseek-chat", "type": "cloud",
     "api_url": "https://api.deepseek.com/chat/completions"},
]

ROWS = [
    {"name": "qwen2.5:7b", "type": "local", "reachable": True, "auth_configured": None},
    {"name": "deepseek-chat", "type": "cloud", "reachable": True, "auth_configured": True},
]

PLAN_TWO = {"task": "写计算器", "steps": [
    {"step_id": 1, "action": "code", "model": "auto", "input": "写加法函数"},
    {"step_id": 2, "action": "answer", "model": "auto", "input": "解释用法"},
]}


def _is_planner(messages):
    return "任务规划器" in messages[0]["content"]


def _is_reviewer(messages):
    return "审议员" in messages[0]["content"]


def test_roles_and_call_budget():
    seen = []

    def call(messages, model):
        seen.append(model)
        if _is_planner(messages):
            return json.dumps(PLAN_TWO, ensure_ascii=False), None
        return "ok", None

    out = Orchestrator(MODELS, call, probe=lambda: ROWS, crosscheck_ratio=0).run("写计算器")

    assert out["needs_user"] is False
    assert out["roles"] == {"planner": "deepseek-chat", "worker": "qwen2.5:7b",
                            "reviewer": "deepseek-chat"}
    # 规划走大模型，执行走本地模型；每步恰好一次
    assert seen == ["deepseek-chat", "qwen2.5:7b", "qwen2.5:7b"]
    assert out["calls"] == 3


def test_crosscheck_mismatch_escalates_to_user():
    def call(messages, model):
        if _is_planner(messages):
            plan = {"task": "t", "steps": [
                {"step_id": 1, "action": "code", "model": "auto", "input": "写函数"}]}
            return json.dumps(plan, ensure_ascii=False), None
        if _is_reviewer(messages):
            return '{"confirmed": false, "reason": "两份实现分叉"}', None
        return ("def f(): pass" if model == "qwen2.5:7b" else "def g(): pass"), None

    out = Orchestrator(MODELS, call, probe=lambda: ROWS, crosscheck_ratio=1.0).run("t")

    assert out["crosschecked"] == 1
    assert out["mismatches"] == 1
    assert out["needs_user"] is True
    assert "审议不通过" in out["reason"]
    assert out["calls"] == 4  # 规划 + 执行 + 复算 + 审议


def test_crosscheck_mismatch_reviewer_can_clear():
    def call(messages, model):
        if _is_planner(messages):
            plan = {"task": "t", "steps": [
                {"step_id": 1, "action": "code", "model": "auto", "input": "写函数"}]}
            return json.dumps(plan, ensure_ascii=False), None
        if _is_reviewer(messages):
            return '{"confirmed": true, "reason": "差异可接受"}', None
        return ("A" if model == "qwen2.5:7b" else "B"), None

    out = Orchestrator(MODELS, call, probe=lambda: ROWS, crosscheck_ratio=1.0).run("t")

    assert out["needs_user"] is False
    assert out["mismatches"] == 1
    assert "交叉验证不一致" in out["reason"]


def test_step_failure_goes_to_reviewer_not_directly_to_user():
    def call(messages, model):
        if _is_planner(messages):
            plan = {"task": "t", "steps": [
                {"step_id": 1, "action": "answer", "model": "auto", "input": "答"}]}
            return json.dumps(plan, ensure_ascii=False), None
        if _is_reviewer(messages):
            return '{"confirmed": true, "reason": "失败可解释"}', None
        return None, "429 限流"

    out = Orchestrator(MODELS, call, probe=lambda: ROWS, crosscheck_ratio=0).run("t")

    assert out["needs_user"] is False
    assert out["results"][0]["error"] == "429 限流"
    assert out["calls"] == 3  # 规划 + 失败步 + 审议


def test_no_reachable_model_asks_user_without_calls():
    rows = [
        {"name": "qwen2.5:7b", "type": "local", "reachable": False, "auth_configured": None},
        {"name": "deepseek-chat", "type": "cloud", "reachable": True, "auth_configured": False},
    ]
    out = Orchestrator(MODELS, lambda m, x: ("不该调用", None), probe=lambda: rows).run("t")

    assert out["needs_user"] is True
    assert out["calls"] == 0
    assert out["plan"] is None


def test_call_cap_stops_and_asks_user():
    def call(messages, model):
        if _is_planner(messages):
            plan = {"task": "t", "steps": [
                {"step_id": i, "action": "answer", "model": "auto", "input": f"第{i}步"}
                for i in (1, 2, 3)]}
            return json.dumps(plan, ensure_ascii=False), None
        return "ok", None

    out = Orchestrator(MODELS, call, probe=lambda: ROWS, crosscheck_ratio=0,
                       max_calls=2).run("t")

    assert out["needs_user"] is True
    assert out["calls"] == 2
    assert len(out["results"]) == 1
    assert "调用上限" in out["reason"]


def test_crosscheck_detects_code_in_answer_action():
    """规划器常把写代码标成 answer；产物里有代码块也必须抽查。"""
    def call(messages, model):
        if _is_planner(messages):
            plan = {"task": "t", "steps": [
                {"step_id": 1, "action": "answer", "model": "auto", "input": "写代码"}]}
            return json.dumps(plan, ensure_ascii=False), None
        if _is_reviewer(messages):
            return '{"confirmed": true, "reason": "ok"}', None
        return ("```python\nprint(1)\n```" if model == "qwen2.5:7b"
                else "```python\nprint(2)\n```"), None

    out = Orchestrator(MODELS, call, probe=lambda: ROWS, crosscheck_ratio=1.0).run("t")

    assert out["crosschecked"] == 1
    assert out["mismatches"] == 1


def test_secret_task_excludes_cloud_models():
    """网关判 secret 时，规划/执行/审议都不得用云端模型。"""
    used = []

    def call(messages, model):
        used.append(model)
        if _is_planner(messages):
            plan = {"task": "t", "steps": [
                {"step_id": 1, "action": "answer", "model": "auto", "input": "答"}]}
            return json.dumps(plan, ensure_ascii=False), None
        return "ok", None

    out = Orchestrator(MODELS, call, probe=lambda: ROWS, crosscheck_ratio=0,
                       guard=lambda text, task_type: "secret").run("t")

    assert used and "deepseek-chat" not in used
    assert out["roles"]["planner"] != "deepseek-chat"
    assert out["roles"]["worker"] != "deepseek-chat"


def test_code_task_detected_from_step_input():
    """产物没有代码块，但步骤说明是写代码：仍要抽查。"""
    def call(messages, model):
        if _is_planner(messages):
            plan = {"task": "t", "steps": [
                {"step_id": 1, "action": "answer", "model": "auto", "input": "写代码"}]}
            return json.dumps(plan, ensure_ascii=False), None
        if _is_reviewer(messages):
            return '{"equivalent": true, "confirmed": true, "reason": "等价"}', None
        return ("ok" if model == "qwen2.5:7b" else "fine"), None

    out = Orchestrator(MODELS, call, probe=lambda: ROWS, crosscheck_ratio=0.5).run("t")

    assert out["crosschecked"] == 1


def test_plan_cache_reuses_plan_and_saves_call():
    cache = {}

    def call(messages, model):
        if _is_planner(messages):
            plan = {"task": "t", "steps": [
                {"step_id": 1, "action": "answer", "model": "auto", "input": "答"}]}
            return json.dumps(plan, ensure_ascii=False), None
        return "ok", None

    orch = Orchestrator(MODELS, call, probe=lambda: ROWS, crosscheck_ratio=0,
                        plan_cache=cache)
    first = orch.run("t")
    second = orch.run("t")

    assert first["calls"] == 2          # 规划 + 执行
    assert second["calls"] == 1         # 计划命中缓存，不再规划
    assert second["plan"]["source"] == "cache"


def test_equivalent_mismatch_does_not_escalate():
    """文本不同但功能等价：不升级给用户，记为 equivalent_diffs。"""
    def call(messages, model):
        if _is_planner(messages):
            plan = {"task": "t", "steps": [
                {"step_id": 1, "action": "code", "model": "auto", "input": "写"}]}
            return json.dumps(plan, ensure_ascii=False), None
        if _is_reviewer(messages):
            return '{"equivalent": true, "confirmed": true, "reason": "两种写法等价"}', None
        return ("```python\nprint(1)\n```" if model == "qwen2.5:7b"
                else "```python\nprint(2)\n```"), None

    out = Orchestrator(MODELS, call, probe=lambda: ROWS, crosscheck_ratio=1.0).run("t")

    assert out["mismatches"] == 1
    assert out["equivalent_diffs"] == 1
    assert out["needs_user"] is False


def test_usage_and_seconds_recorded():
    def call(messages, model):
        if _is_planner(messages):
            plan = {"task": "t", "steps": [
                {"step_id": 1, "action": "answer", "model": "auto", "input": "答"}]}
            return json.dumps(plan, ensure_ascii=False), None
        return "ok", None

    usage = {"prompt": 10, "completion": 5}
    out = Orchestrator(MODELS, call, probe=lambda: ROWS, crosscheck_ratio=0,
                       usage_getter=lambda: usage).run("t")

    assert out["tokens_in"] == 20   # 规划 + 执行各一次
    assert out["tokens_out"] == 10
    assert out["model_usage"]["deepseek-chat"]["calls"] == 1
    assert out["model_usage"]["qwen2.5:7b"]["calls"] == 1
    assert out["model_usage"]["qwen2.5:7b"]["tokens_in"] == 10
    assert out["seconds"] >= 0


def test_normalize_ignores_comments_and_formatting():
    from yuanheng.orchestrator import _normalize

    a = "```python\ndef add(a, b):\n    return a + b  # 加法\n```"
    b = "def add(a, b): return a + b"
    c = "def add(a, b): return a - b"

    assert _normalize(a) == _normalize(b)
    assert _normalize(a) != _normalize(c)


def test_local_step_costs_no_model_call():
    def call(messages, model):
        if _is_planner(messages):
            plan = {"task": "t", "steps": [
                {"step_id": 1, "action": "local", "model": "auto",
                 "input": "count_text:hello"},
                {"step_id": 2, "action": "answer", "model": "auto", "input": "解释"},
            ]}
            return json.dumps(plan, ensure_ascii=False), None
        return "ok", None

    out = Orchestrator(MODELS, call, probe=lambda: ROWS, crosscheck_ratio=0,
                       local_runner=lambda _s: "本地结果").run("t")

    assert out["calls"] == 2  # 规划 + answer 步，local 步不花调用
    assert out["results"][0]["model"] == "local"
    assert out["results"][0]["answer"] == "本地结果"
    assert out["local_steps"] == 1
    assert out["needs_user"] is False


def test_degraded_mode_skips_crosscheck():
    """只有一个模型可用时，复算=自问自答，必然误报；必须跳过抽查并省下调用。"""
    rows = [
        {"name": "qwen2.5:7b", "type": "local", "reachable": False, "auth_configured": None},
        {"name": "deepseek-chat", "type": "cloud", "reachable": True, "auth_configured": True},
    ]

    def call(messages, model):
        if _is_planner(messages):
            plan = {"task": "t", "steps": [
                {"step_id": 1, "action": "code", "model": "auto", "input": "写函数"}]}
            return json.dumps(plan, ensure_ascii=False), None
        return "ok", None

    out = Orchestrator(MODELS, call, probe=lambda: rows, crosscheck_ratio=1.0).run("t")

    assert out["degraded"] is True
    assert out["crosschecked"] == 0
    assert out["calls"] == 2  # 只花规划 + 执行
    assert out["needs_user"] is False
    assert "单模型降级" in out["reason"]


def test_syntax_error_in_code_step_escalates_without_extra_calls():
    """代码步产物语法错误：本地解析即拦住，不再花复算/审议调用。"""
    def call(messages, model):
        if _is_planner(messages):
            plan = {"task": "t", "steps": [
                {"step_id": 1, "action": "code", "model": "auto", "input": "写函数"}]}
            return json.dumps(plan, ensure_ascii=False), None
        return "```python\ndef f(:\n    pass\n```", None

    out = Orchestrator(MODELS, call, probe=lambda: ROWS, crosscheck_ratio=1.0).run("t")

    assert out["needs_user"] is True
    assert "语法错误" in out["reason"]
    assert out["calls"] == 2  # 规划 + 执行
    assert out["crosschecked"] == 0


def test_syntax_check_skips_non_python_blocks():
    """语言不是 Python 的代码块不参与语法检查，避免误杀。"""
    def call(messages, model):
        if _is_planner(messages):
            plan = {"task": "t", "steps": [
                {"step_id": 1, "action": "code", "model": "auto", "input": "写查询"}]}
            return json.dumps(plan, ensure_ascii=False), None
        return "```sql\nSELEC * FORM t\n```", None

    out = Orchestrator(MODELS, call, probe=lambda: ROWS, crosscheck_ratio=0).run("t")

    assert out["needs_user"] is False


def test_empty_code_block_is_rejected():
    """空代码块能过语法解析，但仍是无效产物，必须拦下。"""
    def call(messages, model):
        if _is_planner(messages):
            plan = {"task": "t", "steps": [
                {"step_id": 1, "action": "code", "model": "auto", "input": "写函数"}]}
            return json.dumps(plan, ensure_ascii=False), None
        return "```python\n\n```", None

    out = Orchestrator(MODELS, call, probe=lambda: ROWS, crosscheck_ratio=0).run("t")

    assert out["needs_user"] is True
    assert "代码块为空" in out["reason"]
    assert out["calls"] == 2


def test_failed_plan_is_not_cached_and_retries():
    """规划解析失败的计划不得进缓存，下一轮必须重新规划。"""
    cache = {}
    attempts = {"n": 0}

    def call(messages, model):
        if _is_planner(messages):
            attempts["n"] += 1
            if attempts["n"] == 1:
                return "这不是 JSON", None
            plan = {"task": "t", "steps": [
                {"step_id": 1, "action": "answer", "model": "auto", "input": "答"}]}
            return json.dumps(plan, ensure_ascii=False), None
        if _is_reviewer(messages):
            return '{"confirmed": true, "reason": "可继续"}', None
        return "ok", None

    orch = Orchestrator(MODELS, call, probe=lambda: ROWS, crosscheck_ratio=0,
                        plan_cache=cache)
    first = orch.run("t")
    second = orch.run("t")

    assert first["plan"].get("error")
    assert attempts["n"] == 2  # 第二轮重新规划，而非复用失败计划
    assert second["plan"].get("error") is None
    assert second["plan"]["source"] == "model"


def test_secret_task_never_reaches_cloud_end_to_end(monkeypatch, tmp_path):
    """真实网关分级 → 编排器端到端：机密任务云端模型零调用，事件落盘可查。"""
    from types import SimpleNamespace

    import farquest.fevents as FE
    from yuanheng.core import YuanHengAgent

    monkeypatch.setattr(FE, "EVENTS_DIR", tmp_path)
    used = []

    def call(messages, model):
        used.append(model)
        if _is_planner(messages):
            plan = {"task": "t", "steps": [
                {"step_id": 1, "action": "answer", "model": "auto", "input": "答"}]}
            return json.dumps(plan, ensure_ascii=False), None
        return "ok", None

    # 不 mock 分级：直接拿真实的 GuardPipeline 判定
    agent = SimpleNamespace()
    # 2026-12-13：_guard_precheck 改为委托 _write_guard_event，轻量对象要补上这个方法
    agent._write_guard_event = lambda *a, **kw: YuanHengAgent._write_guard_event(
        agent, *a, **kw)
    guard = lambda text, task_type="chat": YuanHengAgent._guard_precheck(
        agent, text, task_type)
    out = Orchestrator(MODELS, call, probe=lambda: ROWS, crosscheck_ratio=0,
                       guard=guard).run("执行 import os; os.system('cat /etc/passwd')")

    assert out["needs_user"] is False
    assert set(used) == {"qwen2.5:7b"}  # 云端模型一次都没被调用
    assert out["roles"]["planner"] == "qwen2.5:7b"
    assert out["degraded"] is True

    files = list(tmp_path.glob("*.jsonl"))
    assert files, "网关事件必须落盘"
    rows = [json.loads(x) for f in files
            for x in f.read_text(encoding="utf-8").splitlines() if x.strip()]
    assert any(r["data_class"] == "secret" for r in rows)
    assert any(r["verdict"] == "BLOCK" for r in rows)


def test_review_step_crosscheck_picks_a_different_model():
    """review 步由 planner 执行时，复算不得再选同一个模型（等于自问自答）。"""
    used = []

    def call(messages, model):
        used.append(model)
        if _is_planner(messages):
            plan = {"task": "t", "steps": [
                {"step_id": 1, "action": "review", "model": "auto", "input": "检查代码"}]}
            return json.dumps(plan, ensure_ascii=False), None
        return "```python\nprint(1)\n```", None

    out = Orchestrator(MODELS, call, probe=lambda: ROWS, crosscheck_ratio=1.0).run("t")

    assert out["crosschecked"] == 1
    assert len(used) == 3
    assert used[1] != used[2]  # 执行与复算必须是两个模型


def test_sweep_ratio_records_cost():
    def call(messages, model):
        if _is_planner(messages):
            plan = {"task": "t", "steps": [
                {"step_id": 1, "action": "code", "model": "auto", "input": "写函数"}]}
            return json.dumps(plan, ensure_ascii=False), None
        if _is_reviewer(messages):
            return '{"confirmed": true, "reason": "ok"}', None
        return "same", None

    orch = Orchestrator(MODELS, call, probe=lambda: ROWS, crosscheck_ratio=0)
    rows = orch.sweep_ratio("t", [0, 1])

    assert [r["ratio"] for r in rows] == [0, 1]
    assert rows[0]["calls"] == 2   # 规划 + 执行
    assert rows[1]["calls"] == 3   # 多一次复算（结果一致，不审议）
    assert all(r["needs_user"] is False for r in rows)


def test_memory_records_steps_and_finishes(tmp_path):
    def call(messages, model):
        if _is_planner(messages):
            return json.dumps(PLAN_TWO, ensure_ascii=False), None
        return "ok", None

    mem = TaskMemory(tmp_path / "mem.jsonl")
    out = Orchestrator(MODELS, call, probe=lambda: ROWS, crosscheck_ratio=0,
                       memory=mem).run("写计算器")

    tid = task_id("写计算器")
    rows = mem.load(tid)
    steps = [row for row in rows if row["kind"] == "step"]
    assert [row["action"] for row in steps] == ["plan", "code", "answer"]
    assert all(row["status"] == "ok" for row in steps)
    assert rows[-1]["kind"] == "summary"
    assert rows[-1]["steps"] == 2 and rows[-1]["errors"] == 0
    # 完成摘要必须承载任务与产物，不能只是“计划按承诺执行完毕”这句空话
    summary = rows[-1]["summary"]
    assert "写计算器" in summary
    assert out["reason"] in summary
    assert "ok" in summary
    assert mem.pending() == []
    assert mem.handoff(limit=1)[0]["task_id"] == tid


def test_handoff_summaries_injected_into_planner(tmp_path):
    """跨会话续做：上一任务摘要进规划提示词；当前任务自己的摘要不回灌。"""
    prompts = []

    def call(messages, model):
        if _is_planner(messages):
            prompts.append(messages[1]["content"])
            return json.dumps(PLAN_TWO, ensure_ascii=False), None
        return "ok", None

    mem = TaskMemory(tmp_path / "mem.jsonl")
    mem.finish(task_id("上一件事"), "上一件事完成：加法函数已写好")
    orch = Orchestrator(MODELS, call, probe=lambda: ROWS, crosscheck_ratio=0,
                        memory=mem)

    out = orch.run("写计算器")
    assert out["needs_user"] is False
    assert "加法函数已写好" in prompts[0]

    # 再跑同一任务：自己的完成摘要不注入（避免自我循环）
    orch.run("写计算器")
    assert "加法函数已写好" in prompts[1]
    assert "计划按承诺执行完毕" not in prompts[1]


def test_incomplete_run_is_not_marked_done(tmp_path):
    """中途停下（needs_user=True）不能写完成摘要，否则 pending 查不到。"""
    def call(messages, model):
        if _is_planner(messages):
            return json.dumps(PLAN_TWO, ensure_ascii=False), None
        return None, "boom"

    mem = TaskMemory(tmp_path / "m.jsonl")
    out = Orchestrator(MODELS, call, probe=lambda: ROWS, crosscheck_ratio=0,
                       memory=mem).run("会失败的任务")

    assert out["needs_user"] is True
    assert task_id("会失败的任务") in mem.pending()


def test_plan_failure_respects_call_budget():
    """规划失败要审议，但预算只剩 0 次时必须停下，不得越过 max_calls。"""
    def call(messages, model):
        if _is_planner(messages):
            return "这不是 JSON", None
        raise AssertionError("预算已满，不应再调用模型")

    out = Orchestrator(MODELS, call, probe=lambda: ROWS, crosscheck_ratio=0,
                       max_calls=1).run("t")

    assert out["needs_user"] is True
    assert out["calls"] == 1
    assert "调用上限" in out["reason"]


def test_step_failure_review_respects_call_budget():
    """步失败后的审议同样要受上限约束。"""
    def call(messages, model):
        if _is_planner(messages):
            plan = {"task": "t", "steps": [
                {"step_id": 1, "action": "answer", "model": "auto", "input": "做"}]}
            return json.dumps(plan, ensure_ascii=False), None
        return None, "boom"

    out = Orchestrator(MODELS, call, probe=lambda: ROWS, crosscheck_ratio=0,
                       max_calls=2).run("t")

    assert out["calls"] == 2
    assert out["needs_user"] is True
    assert "调用上限" in out["reason"]


def test_mismatch_review_respects_call_budget():
    """复算用掉最后一格预算后，不得再调审议模型。"""
    def call(messages, model):
        if _is_planner(messages):
            plan = {"task": "t", "steps": [
                {"step_id": 1, "action": "code", "model": "auto", "input": "写函数"}]}
            return json.dumps(plan, ensure_ascii=False), None
        return ("def f(): pass" if model == "qwen2.5:7b" else "def g(): pass"), None

    out = Orchestrator(MODELS, call, probe=lambda: ROWS, crosscheck_ratio=1.0,
                       max_calls=3).run("t")

    assert out["calls"] == 3
    assert out["needs_user"] is True
    assert "调用上限" in out["reason"]


def test_on_plan_and_on_step_hooks_order():
    """界面回调：先给计划（含行/角色），再按步给（step_id, action, model）。"""
    events = []

    def call(messages, model):
        if _is_planner(messages):
            return json.dumps(PLAN_TWO, ensure_ascii=False), None
        return "ok", None

    out = Orchestrator(MODELS, call, probe=lambda: ROWS, crosscheck_ratio=0,
                       on_plan=lambda rows, roles, plan, degraded: events.append(
                           ("plan", len(plan.get("steps", [])), roles["worker"])),
                       on_step=lambda sid, action, model: events.append(
                           ("step", sid, action, model))).run("写计算器")

    assert out["needs_user"] is False
    assert events[0] == ("plan", 2, "qwen2.5:7b")
    assert events[1:] == [("step", 1, "code", "qwen2.5:7b"),
                          ("step", 2, "answer", "qwen2.5:7b")]


def test_hook_errors_do_not_break_run():
    """界面回调抛错只影响显示，编排照常完成。"""
    def call(messages, model):
        if _is_planner(messages):
            return json.dumps(PLAN_TWO, ensure_ascii=False), None
        return "ok", None

    def boom(*_args):
        raise RuntimeError("ui down")

    out = Orchestrator(MODELS, call, probe=lambda: ROWS, crosscheck_ratio=0,
                       on_plan=boom, on_step=boom).run("写计算器")

    assert out["needs_user"] is False
    assert out["calls"] == 3
