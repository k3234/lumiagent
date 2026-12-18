"""Step planner: turns a goal into ordered steps, validated before execution."""

import json
import re

KINDS = {"code", "typeset", "plan", "generic"}
MAX_STEPS = 8

PLAN_PROMPT = (
    "把目标拆成 3 到 6 个可执行步骤。只输出 JSON 数组，不要解释。"
    '每个元素形如 {"id":1,"goal":"...","kind":"code|typeset|plan|generic","depends_on":[]}。'
    "目标：{goal}"
)


def extract_json(text):
    """Pulls the first JSON array out of model output, tolerating code fences and prose."""
    if not text:
        return None
    fenced = re.search(r"```(?:json)?\s*(\[.*?\])\s*```", text, re.S)
    candidate = fenced.group(1) if fenced else None
    if candidate is None:
        start, end = text.find("["), text.rfind("]")
        if start == -1 or end <= start:
            return None
        candidate = text[start : end + 1]
    try:
        data = json.loads(candidate)
    except json.JSONDecodeError:
        return None
    return data if isinstance(data, list) else None


def validate_plan(steps):
    """Rejects empty, oversized, unknown-kind or forward-referencing plans; returns (ok, reason)."""
    if not isinstance(steps, list) or not steps:
        return False, "empty plan"
    if len(steps) > MAX_STEPS:
        return False, "too many steps"
    seen = set()
    for index, step in enumerate(steps, start=1):
        if not isinstance(step, dict):
            return False, "step not an object"
        if step.get("kind") not in KINDS:
            return False, f"bad kind at step {index}"
        if not str(step.get("goal", "")).strip():
            return False, f"empty goal at step {index}"
        for dep in step.get("depends_on") or []:
            if dep not in seen:
                return False, f"forward dependency {dep}"
        seen.add(step.get("id", index))
    return True, "ok"


def fallback_plan(goal):
    """Deterministic three-step plan used when the model output cannot be parsed."""
    return [
        {"id": 1, "goal": f"明确验收标准：{goal}", "kind": "plan", "depends_on": []},
        {"id": 2, "goal": f"实现并自测：{goal}", "kind": "code", "depends_on": [1]},
        {"id": 3, "goal": f"复检输出格式与成本：{goal}", "kind": "generic", "depends_on": [2]},
    ]


def plan(goal, call):
    """Asks the model for a plan; falls back to the rule plan and reports the source."""
    try:
        raw = call(PLAN_PROMPT.replace("{goal}", goal))
    except Exception:
        return fallback_plan(goal), "fallback_error"
    steps = extract_json(raw)
    ok, _ = validate_plan(steps)
    if not ok:
        return fallback_plan(goal), "fallback_invalid"
    return steps, "model"
