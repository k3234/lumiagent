"""任务编排闭环（TaskPipeline）：意图 → 能力 → 计划 → 授权 → 分派 → 合并

目标（2026-12-07）：让强模型/云端只做"意图识别 + 拆解计划"，执行尽量落到
本地小模型；把大模型用量压到最低，降成本、保隐私，同时防止小模型空跑。

流程：
1. 意图识别：可注入 route_fn（云端/强模型或 HermesRouter）；未注入则跳过。
2. 能力采集：连模型时从 models.json 读 context_tokens / quant 等，构造 ModelCapability。
3. 拆解计划：按"最小可用预算"拆块，保证每块所有候选模型都装得下；再分派。
4. 授权闸门：默认超过阈值或出现装不下的块，就要用户确认；预授权可跳过。
5. 分派执行：按计划逐块调用，装不下的块不执行（绝不空跑）。
6. 统一合并：按序拼接子结果，并给出本地/云端步数等指标。
"""

from yuanheng.task_router import (
    ModelCapability,
    allocate,
    merge_results,
    split_by_budget,
)

__version__ = "0.1.0"  # 2026-12-07：v0 编排闭环（意图/能力/计划/授权/分派/合并）

# 自动放行的块数上限：超过就让用户确认，避免悄悄跑一大堆调用
DEFAULT_AUTO_CHUNK_LIMIT = 3


def collect_capabilities(models):
    """从模型条目构造能力列表（缺字段走保守默认）"""
    return [ModelCapability.from_model(m) for m in models]


def build_plan(task, models, route_fn=None, max_chars=None):
    """生成执行计划：拆块 + 分派 + 标注本地/云端步数

    Args:
        task: 原始任务文本
        models: models.json 的模型条目列表
        route_fn: 可选，task -> 意图信息；用于云端/强模型做意图识别
        max_chars: 可选，强制块字符上限；默认取"最小可用预算"，保证每块都装得下
    Returns:
        dict：intent / chunks / plan / unassigned / chunk_count / local_steps / cloud_steps
    """
    caps = collect_capabilities(models)
    by_name = {m["name"]: m for m in models}
    intent = route_fn(task) if route_fn else None

    if not caps:
        return {"intent": intent, "chunks": [], "plan": [], "unassigned": [],
                "chunk_count": 0, "local_steps": 0, "cloud_steps": 0,
                "error": "没有可用模型"}

    # 按最小可用预算拆：这样即使最弱的小模型也装得下每一块 → 执行时优先本地
    limit = max_chars or min(c.max_input_chars for c in caps)
    chunks = split_by_budget(task, max(1, limit))
    alloc, unassigned = allocate(chunks, caps)

    steps = []
    for item in alloc:
        model = by_name.get(item["model"], {})
        steps.append({**item, "type": model.get("type", "unknown")})

    cloud_steps = sum(1 for s in steps if s["type"] == "cloud")
    return {
        "intent": intent,
        "chunks": chunks,
        "plan": steps,
        "unassigned": unassigned,
        "chunk_count": len(chunks),
        "local_steps": len(steps) - cloud_steps,
        "cloud_steps": cloud_steps,
    }


def needs_confirmation(plan, preauthorized=False, auto_chunk_limit=DEFAULT_AUTO_CHUNK_LIMIT):
    """是否需要用户确认：预授权直接放行；否则装不下或块数超限就要确认"""
    if preauthorized:
        return False
    return bool(plan.get("unassigned")) or plan.get("chunk_count", 0) > auto_chunk_limit


def render_plan(plan):
    """把计划渲染成给用户看的一屏文本（用于"直接发给用户确认"）"""
    lines = [f"意图：{plan.get('intent')}",
             f"块数：{plan.get('chunk_count', 0)}"
             f"（本地步 {plan.get('local_steps', 0)} / 云端步 {plan.get('cloud_steps', 0)}）"]
    for step in plan.get("plan", []):
        lines.append(f"  #{step['index']} → {step['model']}"
                     f"（{step['tokens']} tokens，{step.get('type', 'unknown')}）")
    if plan.get("unassigned"):
        lines.append(f"  装不下：{len(plan['unassigned'])} 块（需降尺寸或换更大模型）")
    if plan.get("error"):
        lines.append(f"  计划退化：{plan['error']}")
    return "\n".join(lines)


def execute_plan(plan, executor, on_step=None):
    """按计划逐块执行并合并

    Args:
        plan: build_plan 的返回值
        executor: (model_name, chunk) -> {"text":..., "error":...}
        on_step: 可选回调 (step_dict)，用于进度展示
    Returns:
        dict：results / merged / metrics
    """
    results = []
    for step in plan.get("plan", []):
        if on_step:
            on_step(step)
        chunk = plan["chunks"][step["index"]]
        out = executor(step["model"], chunk) or {}
        results.append({
            "index": step["index"],
            "model": step["model"],
            "text": out.get("text", ""),
            "error": out.get("error"),
        })

    merged = merge_results(results)
    empty = sum(1 for r in results if not r["text"])
    return {
        "results": results,
        "merged": merged,
        "metrics": {
            "steps": len(results),
            "empty_runs": empty,
            "local_steps": plan.get("local_steps", 0),
            "cloud_steps": plan.get("cloud_steps", 0),
            "unassigned": len(plan.get("unassigned", [])),
        },
    }
