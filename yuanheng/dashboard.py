"""One-line resource dashboard plus running totals, printed once per request."""

STATS = {"calls": 0, "hits": 0, "latency_s": 0.0, "cost": 0.0}


def line(model, latency_s, cost=0.0, hit=False, context_tokens=None):
    """Formats one dashboard line and folds it into the running totals."""
    STATS["calls"] += 1
    STATS["hits"] += 1 if hit else 0
    STATS["latency_s"] += max(0.0, float(latency_s))
    STATS["cost"] += max(0.0, float(cost))
    ctx = "?" if context_tokens is None else str(context_tokens)
    return (
        f"model={model} lat={float(latency_s):.2f}s cost={float(cost):.4f} "
        f"hit={int(bool(hit))} ctx={ctx}"
    )


def summary():
    """Aggregates what the dashboard has seen so far."""
    calls = STATS["calls"]
    return {
        "calls": calls,
        "hits": STATS["hits"],
        "hit_rate": round(STATS["hits"] / calls, 3) if calls else 0.0,
        "mean_latency_s": round(STATS["latency_s"] / calls, 2) if calls else 0.0,
        "total_cost": round(STATS["cost"], 6),
    }


def reset():
    """Clears the totals, used between experiment arms."""
    for key in STATS:
        STATS[key] = 0 if key in ("calls", "hits") else 0.0
