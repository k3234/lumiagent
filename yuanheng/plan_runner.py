"""Plan runner: executes validated steps in dependency order and stops on first failure."""

MAX_STEPS = 8


def order(steps):
    """Returns step ids in dependency order, raising on cycles or unknown dependencies."""
    by_id = {step.get("id"): step for step in steps}
    if len(by_id) != len(steps):
        raise ValueError("duplicate step id")
    ordered, placed = [], set()
    pending = list(by_id)
    while pending:
        progressed = False
        for step_id in list(pending):
            deps = by_id[step_id].get("depends_on") or []
            missing = [dep for dep in deps if dep not in by_id]
            if missing:
                raise ValueError(f"unknown dependency {missing[0]}")
            if all(dep in placed for dep in deps):
                ordered.append(step_id)
                placed.add(step_id)
                pending.remove(step_id)
                progressed = True
        if not progressed:
            raise ValueError("dependency cycle")
    return ordered


def run(steps, run_step):
    """Runs steps in order, handing each step the notes of already finished steps.

    run_step(kind, goal, context) -> (passed, note); context is a list of {"id", "note"}.
    """
    if not steps or len(steps) > MAX_STEPS:
        raise ValueError("plan size out of range")
    trace, stopped_at, context = [], None, []
    for step_id in order(steps):
        step = next(item for item in steps if item.get("id") == step_id)
        passed, note = run_step(step.get("kind"), step.get("goal"), list(context))
        trace.append({"id": step_id, "kind": step.get("kind"), "passed": bool(passed), "note": note})
        if not passed:
            stopped_at = step_id
            break
        context.append({"id": step_id, "note": note})
    return {"ok": stopped_at is None, "trace": trace, "stopped_at": stopped_at}
