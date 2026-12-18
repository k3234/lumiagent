"""承诺式自规划验收：计划契约、调用预算、失败即停。

判据（开跑前锁定）：
1. 规划阶段只调用 1 次模型；计划非法不重试第二次
2. 执行阶段每步恰好 1 次调用；失败即停，不重新规划
3. 调用次数如实返回（calls / agent_calls），作为与自由模式对比的尺子
"""
import json
from types import SimpleNamespace

from yuanheng.core import YuanHengAgent
from yuanheng.planner import MAX_STEPS, TaskPlanner


def fake_calls(answers, errors=None):
    """假模型：记录每次调用参数；answers 可为单条或按调用序号排列的列表"""
    calls = []

    def call(messages, model="auto"):
        calls.append((messages, model))
        idx = len(calls) - 1
        if errors and idx < len(errors) and errors[idx]:
            return None, errors[idx]
        return (answers[idx] if isinstance(answers, list) else answers), None

    return call, calls


def test_plan_contract_normalized():
    payload = {"task": "写个计算器", "steps": [
        {"step_id": 9, "action": "code", "model": "deepseek-chat", "input": "写核心函数"},
        {"step_id": 1, "action": "???", "input": "补测试"},
    ]}
    call, calls = fake_calls(json.dumps(payload, ensure_ascii=False))
    plan = TaskPlanner(call).plan("写个计算器", ["deepseek-chat"])

    assert len(calls) == 1 and calls[0][1] == "auto"  # 规划只花 1 次调用
    assert plan["source"] == "model"
    assert [s["step_id"] for s in plan["steps"]] == [1, 2]  # 按数组顺序重排
    assert plan["steps"][0]["model"] == "deepseek-chat"
    assert plan["steps"][1]["action"] == "answer"  # 未知动作降级为直接交活


def test_bad_plan_falls_back_without_retry():
    call, calls = fake_calls("我觉得应该分三步")
    plan = TaskPlanner(call).plan("写个计算器")

    assert len(calls) == 1  # 承诺：不重试
    assert plan["source"] == "default"
    assert len(plan["steps"]) == 1
    assert "error" in plan


def test_planning_error_falls_back():
    call, calls = fake_calls("", errors=["连接超时"])
    plan = TaskPlanner(call).plan("写个计算器")

    assert len(calls) == 1
    assert plan["source"] == "default"
    assert plan["error"] == "连接超时"


def test_history_injected_into_planning_prompt():
    call, calls = fake_calls(json.dumps(
        {"task": "新任务", "steps": [{"step_id": 1, "action": "answer", "input": "做"}]},
        ensure_ascii=False))
    TaskPlanner(call).plan("新任务", history="- 上一任务：加法函数已写好")

    prompt = calls[0][0][1]["content"]
    assert "此前的任务摘要" in prompt
    assert "加法函数已写好" in prompt


def test_empty_history_not_injected():
    call, calls = fake_calls("我觉得应该分三步")
    TaskPlanner(call).plan("写个计算器")

    assert "此前的任务摘要" not in calls[0][0][1]["content"]


def test_execute_one_call_per_step_and_carries_context():
    plan = {"task": "写计算器", "steps": [
        {"step_id": 1, "action": "code", "model": "auto", "input": "写加法函数"},
        {"step_id": 2, "action": "review", "model": "auto", "input": "检查加法函数"},
    ]}
    call, calls = fake_calls(["def add(a, b): return a + b", "没有发现问题"])
    result = TaskPlanner(call).execute(plan)

    assert result["calls"] == 2 and len(calls) == 2
    assert result["stopped_at"] is None and result["error"] is None
    # 第二步的系统提示里必须带上第一步产物，否则步骤之间是断的
    assert "def add" in calls[1][0][0]["content"]


def test_execute_stops_on_failure():
    plan = {"task": "写计算器", "steps": [
        {"step_id": 1, "action": "code", "model": "auto", "input": "第一步"},
        {"step_id": 2, "action": "code", "model": "auto", "input": "第二步"},
        {"step_id": 3, "action": "review", "model": "auto", "input": "第三步"},
    ]}
    call, calls = fake_calls(["ok", None, "不该被调用"], errors=[None, "429 限流"])
    result = TaskPlanner(call).execute(plan)

    assert len(calls) == 2  # 失败即停，不重新规划、不偷偷续跑
    assert result["calls"] == 2
    assert result["stopped_at"] == 2
    assert len(result["results"]) == 1


def test_local_step_runs_without_model_call():
    plan = {"task": "t", "steps": [
        {"step_id": 1, "action": "local", "model": "auto", "input": "count_text:hello"},
        {"step_id": 2, "action": "answer", "model": "auto", "input": "说明"},
    ]}
    call, calls = fake_calls(["done"])
    result = TaskPlanner(call).execute(plan, local_runner=lambda _s: "本地结果")

    assert len(calls) == 1  # local 步不碰模型
    assert result["calls"] == 1
    assert result["results"][0]["answer"] == "本地结果"
    assert result["results"][1]["answer"] == "done"


def test_local_step_without_runner_stops():
    plan = {"task": "t", "steps": [
        {"step_id": 1, "action": "local", "model": "auto", "input": "now"}]}
    call, calls = fake_calls("never")

    result = TaskPlanner(call).execute(plan)

    assert len(calls) == 0
    assert result["stopped_at"] == 1
    assert "未配置本地执行器" in result["error"]


def test_local_step_failure_stops():
    plan = {"task": "t", "steps": [
        {"step_id": 1, "action": "local", "model": "auto", "input": "unknown:x"},
        {"step_id": 2, "action": "answer", "model": "auto", "input": "不该执行"}]}
    call, calls = fake_calls(["不该调用"])

    def boom(_step_input):
        raise ValueError("未知本地操作")

    result = TaskPlanner(call).execute(plan, local_runner=boom)
    assert len(calls) == 0
    assert result["stopped_at"] == 1


def test_steps_capped():
    payload = {"steps": [{"input": f"第{i}步"} for i in range(10)]}
    call, _ = fake_calls(json.dumps(payload, ensure_ascii=False))
    plan = TaskPlanner(call).plan("大任务")

    assert len(plan["steps"]) == MAX_STEPS
    assert plan["truncated"] is True


def test_pre_step_failure_does_not_block():
    """网关埋点抛错属于观测失败，不得阻断计划执行。"""
    plan = {"task": "t", "steps": [
        {"step_id": 1, "action": "answer", "model": "auto", "input": "做一件事"},
    ]}
    call, _ = fake_calls(["done"])

    def boom(_step):
        raise RuntimeError("guard down")

    result = TaskPlanner(call).execute(plan, pre_step=boom)
    assert result["calls"] == 1 and result["error"] is None


def test_agent_execute_plan_counts_calls():
    """元衡层：agent_calls 必须等于真实消耗的模型调用数。"""
    agent = SimpleNamespace(call_count=0, _guard_precheck=lambda *a, **k: "public",
                            _reachable_default_model=lambda: "current-model")

    def chat(_messages, model="auto"):
        agent.call_count += 1
        return "ok", None

    agent._chat_for_plan = chat
    plan = {"task": "t", "steps": [
        {"step_id": 1, "action": "answer", "model": "auto", "input": "a"},
        {"step_id": 2, "action": "answer", "model": "auto", "input": "b"},
    ]}
    result = YuanHengAgent.execute_plan(agent, plan)

    assert result["calls"] == 2
    assert result["agent_calls"] == 2
    assert agent.call_count == 2


def test_agent_plan_task_uses_reachable_model():
    """规划阶段也必须换到可达模型，否则默认本地模型宕机时 /plan 直接退化。"""
    agent = SimpleNamespace(
        _guard_precheck=lambda *a, **k: None,
        config=SimpleNamespace(models=[{"name": "qwen"}, {"name": "ds"}]),
        _reachable_default_model=lambda: "ds",
    )
    seen = []

    def chat(_messages, model="auto"):
        seen.append(model)
        return json.dumps({"steps": [{"input": "做事"}]}, ensure_ascii=False), None

    agent._chat_for_plan = chat
    plan = YuanHengAgent.plan_task(agent, "t")

    assert seen == ["ds"]
    assert plan["source"] == "model"


def test_agent_plan_task_injects_memory(tmp_path):
    """单模型 /plan 与 /orchestrate 共用同一注入口径：任务账本摘要进规划提示词。"""
    from yuanheng.task_memory import TaskMemory, task_id

    mem = TaskMemory(str(tmp_path / "m.jsonl"))
    mem.record(task_id("旧任务"), 1, "answer", "worker", "local", seconds=1)
    mem.finish(task_id("旧任务"), "旧任务完成：写了排序函数")

    agent = SimpleNamespace(
        _guard_precheck=lambda *a, **k: None,
        config=SimpleNamespace(models=[{"name": "qwen"}]),
        _reachable_default_model=lambda: "qwen",
    )
    prompts = []

    def chat(messages, model="auto"):
        prompts.append(messages[1]["content"])
        return json.dumps({"steps": [{"input": "做事"}]}, ensure_ascii=False), None

    agent._chat_for_plan = chat
    YuanHengAgent.plan_task(agent, "新任务", memory=mem)

    assert "写了排序函数" in prompts[0]


def test_execute_on_step_hook_reports_steps():
    """逐步显示：模型步与 local 步都要在执行前回调（顺序一致）。"""
    seen = []
    plan = {"task": "t", "steps": [
        {"step_id": 1, "action": "answer", "model": "m1", "input": "a"},
        {"step_id": 2, "action": "local", "model": "local", "input": "count:a b"}]}

    TaskPlanner(lambda messages, model: ("ok", None)).execute(
        plan, local_runner=lambda text: "2",
        on_step=lambda sid, action, model: seen.append((sid, action, model)))

    assert seen == [(1, "answer", "m1"), (2, "local", "local")]


def test_agent_execute_plan_streams_when_on_chunk_given():
    """/plan 执行给了 on_chunk 就走流式：增量回调、最终答案仍完整。"""
    agent = SimpleNamespace(call_count=0, _guard_precheck=lambda *a, **k: "public",
                            _reachable_default_model=lambda: "m",
                            last_stream_error=None)

    def stream(_messages, model="auto"):
        agent.call_count += 1
        yield "he"
        yield "llo"

    agent.chat_stream = stream
    plan = {"task": "t", "steps": [
        {"step_id": 1, "action": "answer", "model": "auto", "input": "a"}]}
    pieces = []

    result = YuanHengAgent.execute_plan(agent, plan, on_chunk=pieces.append)

    assert pieces == ["he", "llo"]
    assert result["results"][0]["answer"] == "hello"
    assert result["calls"] == 1


def test_agent_execute_plan_maps_auto_to_reachable_model():
    """默认模型宕机时，计划里 model=auto 必须改用可达模型，而不是原地失败。"""
    agent = SimpleNamespace(call_count=0, _guard_precheck=lambda *a, **k: "public",
                            _reachable_default_model=lambda: "deepseek-chat")
    used = []

    def chat(_messages, model="auto"):
        used.append(model)
        agent.call_count += 1
        return "ok", None

    agent._chat_for_plan = chat
    plan = {"task": "t", "steps": [
        {"step_id": 1, "action": "answer", "model": "auto", "input": "a"}]}
    result = YuanHengAgent.execute_plan(agent, plan)

    assert used == ["deepseek-chat"]
    assert result["agent_calls"] == 1

def test_extract_json_repairs_bare_values():
    """小模型常漏引号：action: answer / model: auto 也要能解析。"""
    raw = ('{"task": "t", "steps": [{"step_id": 1, "action": "code", "model": "auto", '
           '"input": "a"}, {"step_id": 2, "action": answer, "model": auto, '
           '"input": "b"}]}')
    plan = TaskPlanner._extract_json(raw)

    assert plan["steps"][1]["action"] == "answer"
    assert plan["steps"][1]["model"] == "auto"


def test_extract_json_stops_at_first_object():
    """JSON 后面跟说明（且说明里还有大括号）时，不能把尾巴一起吃进来。"""
    raw = '{"steps": [{"input": "a"}]} 备注：占位用 {x} 表示'
    data = TaskPlanner._extract_json(raw)

    assert data["steps"][0]["input"] == "a"
