"""Bridge between the Python host and the Rust hermes kernel, plus idle-model unload control.

Rust owns allocation, acceptance and escalation advice; Python keeps the chat loop
and the timer-driven model unload. The bridge is advisory: any failure returns None
so the host keeps its current behaviour.
"""

import json
import os
import subprocess
import time

CLI = os.environ.get("HERMES_CLI", "")
TIMEOUT_S = float(os.environ.get("HERMES_CLI_TIMEOUT", "10"))
IDLE_UNLOAD_S = float(os.environ.get("YUANHENG_IDLE_UNLOAD", "300"))
# Hard limits: cost may rise 20% at most, quality must strictly improve.
COST_CEILING_RATIO = float(os.environ.get("YUANHENG_COST_CEILING", "1.2"))
THINKING_BUDGET_TOKENS = int(os.environ.get("YUANHENG_THINKING_BUDGET", "120"))


def budget_ok(cost, baseline_cost, quality, baseline_quality):
    """Returns (ok, reason): cost must stay within ceiling and quality must improve."""
    if baseline_cost <= 0 or baseline_quality < 0:
        return False, "invalid baseline"
    if cost > baseline_cost * COST_CEILING_RATIO:
        return False, "cost over ceiling"
    if quality <= baseline_quality:
        return False, "quality not improved"
    return True, "ok"


def thinking_ok(note):
    """Cheap guard: thinking notes must stay inside the token budget."""
    return len(note.split()) <= THINKING_BUDGET_TOKENS


def available():
    """True when a hermes_cli path is configured and exists."""
    return bool(CLI) and os.path.exists(CLI)


def allocate_advisory(tasks_path, models_path):
    """Runs `hermes_cli allocate` and returns parsed assignments, or None on any failure."""
    if not available():
        return None
    try:
        done = subprocess.run(
            [CLI, "allocate", tasks_path, models_path],
            capture_output=True,
            timeout=TIMEOUT_S,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if done.returncode != 0:
        return None
    try:
        return json.loads(done.stdout.decode("utf-8", errors="replace"))
    except json.JSONDecodeError:
        return None


def task_kind(prompt):
    """Cheap heuristic: maps a prompt to code / typeset / plan / generic."""
    text = prompt.lower()
    if any(word in prompt for word in ("表格", "排版", "对齐", "列")):
        return "typeset"
    if any(word in text for word in ("def ", "函数", "代码", "sql", "python", "rust")):
        return "code"
    if any(word in prompt for word in ("步骤", "计划", "方案", "先后")):
        return "plan"
    return "generic"


def should_unload(last_used_ts, now_ts=None, idle_s=IDLE_UNLOAD_S):
    """Timer rule: unload a model once it has been idle longer than the threshold."""
    now_ts = time.time() if now_ts is None else now_ts
    return (now_ts - last_used_ts) >= idle_s


def unload_plan(last_used, now_ts=None, idle_s=IDLE_UNLOAD_S):
    """Returns the model names that the timer says must be unloaded."""
    return [name for name, ts in last_used.items() if should_unload(ts, now_ts, idle_s)]
