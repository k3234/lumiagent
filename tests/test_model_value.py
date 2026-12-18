# tests/test_model_value.py — 输出驱动的模型价值排序：归一化 / 方向 / 权重 / 缺信号

from yuanheng.model_value import cost_units, rank_by_value


def _usage(tokens_in=0, tokens_out=0, seconds=0.0):
    return {"tokens_in": tokens_in, "tokens_out": tokens_out, "seconds": seconds}


def test_cost_units_adds_tokens_and_seconds():
    usage = _usage(tokens_in=1000, tokens_out=2000, seconds=10)

    assert cost_units(usage) == 3.0 + 10.0


def test_cheap_fast_wins_when_effect_equal():
    usage = {
        "slow": _usage(tokens_in=100, tokens_out=1000, seconds=50),
        "fast": _usage(tokens_in=100, tokens_out=200, seconds=5),
    }
    out = rank_by_value(usage, effect_by_model={"slow": 1, "fast": 1})

    assert out["ranking"][0][0] == "fast"


def test_effect_weight_can_outweigh_cost():
    usage = {
        "cheap": _usage(tokens_out=10, seconds=1),
        "good": _usage(tokens_out=500, seconds=20),
    }
    out = rank_by_value(usage, effect_by_model={"cheap": 0, "good": 1},
                        weights={"effect": 5})

    assert out["ranking"][0][0] == "good"


def test_custom_range_clamps_outliers():
    usage = {
        "low": _usage(tokens_out=0, seconds=1),
        "high": _usage(tokens_out=1000, seconds=1),
    }
    out = rank_by_value(usage, ranges={"tokens_out": (0, 100), "cost": (0, 100),
                                       "seconds": (0, 100)})

    # high 的 tokens_out 被区间上限截住，但仍是该指标最差；low 在该指标最好
    assert out["details"]["low"]["metrics"]["tokens_out"]["normalized"] == 1.0
    assert out["details"]["high"]["metrics"]["tokens_out"]["normalized"] == 0.0


def test_no_effect_signal_skips_effect_metric():
    out = rank_by_value({"a": _usage(tokens_out=10, seconds=1)})

    assert "effect" not in out["metrics"]


def test_equal_observations_are_tie_and_keep_order():
    same = _usage(tokens_in=10, tokens_out=10, seconds=1)
    out = rank_by_value({"first": dict(same), "second": dict(same)})

    assert [name for name, _, _ in out["ranking"]] == ["first", "second"]
    assert out["ranking"][0][1] == out["ranking"][1][1]
