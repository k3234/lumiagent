"""Evidence payloads: every completed request reports what ran and how it was judged."""

REQUIRED = ("model", "elapsed_ms", "calls", "cache_hit", "judged")


def _base(model, elapsed_ms, calls, cache_hit, judged):
    return {
        "model": model,
        "elapsed_ms": round(float(elapsed_ms), 1),
        "calls": int(calls),
        "cache_hit": bool(cache_hit),
        "judged": judged,
    }


def chat_evidence(model, elapsed_ms, cache_hit=False, contract=None, passed=None, extra=None):
    """Chat answer evidence: a cached answer costs zero model calls."""
    data = _base(model, elapsed_ms, 0 if cache_hit else 1, cache_hit,
                 {"contract": contract, "passed": passed})
    if extra:
        data.update(extra)
    return data


def plan_evidence(model, elapsed_ms, steps, source, calls=1):
    """Plan evidence: how many steps, where the plan came from, and whether it is usable."""
    data = _base(model, elapsed_ms, calls, False,
                 {"contract": {"max_steps": 8}, "passed": bool(steps)})
    data["plan"] = {"steps": len(steps), "source": source}
    return data
