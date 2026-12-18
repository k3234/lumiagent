"""yuanheng/model_value.py — 输出驱动的模型价值评估（第一创新算法）

只吃实际执行观测：token、耗时、效果；不看模型名字、厂商或描述。
成本与价值都先用无量纲单位计算，真实价格/汇率留给后续独立模块。

公式：
  cost  = w_in·tokens_in/1000 + w_out·tokens_out/1000 + w_time·seconds
  每个指标先按区间归一化到 [0,1]，再按方向翻转（1=越大越好，-1=越小越好）
  score = Σ(weight_i × normalized_i) / Σ(weight_i)
"""

__version__ = "0.1.0"  # 2026-12-05：首版，多指标归一化 + 成本单位

# 每个指标至少要有：名字、方向、权重；上限 5 个，防止指标过多在小样本上过拟合
MAX_METRICS = 5

DEFAULT_WEIGHTS = {"effect": 1.0, "cost": 1.0, "seconds": 0.5, "tokens_out": 0.5}

# 成本单位权重：用户可按自己的设备/计费口径覆盖；不是货币
DEFAULT_UNIT_WEIGHTS = {"in_per_1k": 1.0, "out_per_1k": 1.0, "second": 1.0}


def cost_units(usage, unit_weights=None):
    """把一次/一组调用的用量折成无量纲成本

    Args:
        usage: {"tokens_in", "tokens_out", "seconds"}（调用次数可选）
        unit_weights: 覆盖 DEFAULT_UNIT_WEIGHTS 的权重
    """
    weights = dict(DEFAULT_UNIT_WEIGHTS)
    weights.update(unit_weights or {})
    return (usage.get("tokens_in", 0) / 1000 * weights["in_per_1k"]
            + usage.get("tokens_out", 0) / 1000 * weights["out_per_1k"]
            + usage.get("seconds", 0) * weights["second"])


def _normalize(value, low, high, direction):
    """按区间归一化并按方向翻转；区间无效时返回 0.5（中性，不产生区分）"""
    if high <= low:
        return 0.5
    x = (value - low) / (high - low)
    x = min(1.0, max(0.0, x))
    return x if direction > 0 else 1.0 - x


def rank_by_value(usage_by_model, effect_by_model=None, weights=None,
                  ranges=None, unit_weights=None):
    """按多指标价值排序；同分保持传入顺序

    Args:
        usage_by_model: {模型名: {"tokens_in", "tokens_out", "seconds", "calls"}}
        effect_by_model: {模型名: 0~1}；None 表示本轮没有效果信号，效果指标不参与
        weights: 指标权重覆盖（effect/cost/seconds/tokens_out）
        ranges: 指标归一化区间 {指标名: (low, high)}；缺省用本批观测的最小/最大值
        unit_weights: 成本单位权重
    Returns:
        {"ranking": [(模型名, score, cost), ...],
         "details": {模型名: {"metrics": {...}, "score": float, "cost": float}},
         "metrics": [...参与的指标名...]}
    """
    if not usage_by_model:
        return {"ranking": [], "details": {}, "metrics": []}

    weight_map = dict(DEFAULT_WEIGHTS)
    weight_map.update(weights or {})

    rows = {}
    for name, usage in usage_by_model.items():
        row = {
            "cost": cost_units(usage, unit_weights),
            "seconds": float(usage.get("seconds", 0) or 0),
            "tokens_out": float(usage.get("tokens_out", 0) or 0),
        }
        if effect_by_model is not None:
            # 没有效果信号的模型按 0 处理（fail-closed），不默认满分
            row["effect"] = float(effect_by_model.get(name, 0) or 0)
        rows[name] = row

    metrics = ["cost", "seconds", "tokens_out"]
    if effect_by_model is not None:
        metrics.insert(0, "effect")
    metrics = [m for m in metrics if weight_map.get(m, 0) > 0][:MAX_METRICS]

    # 每个指标的归一化区间：用户给了就用用户的，否则用本批最小/最大
    bounds = {}
    for metric in metrics:
        if ranges and metric in ranges:
            bounds[metric] = ranges[metric]
        else:
            values = [row[metric] for row in rows.values()]
            bounds[metric] = (min(values), max(values))

    directions = {"effect": 1, "cost": -1, "seconds": -1, "tokens_out": -1}
    total_weight = sum(weight_map[m] for m in metrics)

    details = {}
    for name, row in rows.items():
        contributions = {}
        score = 0.0
        for metric in metrics:
            low, high = bounds[metric]
            normalized = _normalize(row[metric], low, high, directions[metric])
            contributions[metric] = {
                "raw": round(row[metric], 4),
                "normalized": round(normalized, 4),
                "weight": weight_map[metric],
            }
            score += weight_map[metric] * normalized
        details[name] = {
            "metrics": contributions,
            "score": round(score / total_weight, 4) if total_weight else 0.0,
            "cost": round(row["cost"], 4),
        }

    ranking = sorted(
        ((name, detail["score"], detail["cost"]) for name, detail in details.items()),
        key=lambda item: item[1],
        reverse=True,
    )
    return {"ranking": ranking, "details": details, "metrics": metrics}
