# tests/test_model_pool.py — 模型池漏斗：显存未知不当免费 / 未测失败率不冒充满分

import ast
from pathlib import Path
from types import SimpleNamespace

from yuanheng.router import HermesRouter

ROOT = Path(__file__).resolve().parents[1]


def _router(models):
    return HermesRouter(SimpleNamespace(models=models))


def test_unknown_footprint_is_infeasible_under_vram_cap():
    """footprint=0 是"未知"，不是"不占显存"；有显存约束时必须排除。"""
    models = [
        {"name": "known", "type": "local", "footprint_mb": 1000, "cost_per_1k": 0},
        {"name": "unknown", "type": "local", "footprint_mb": 0, "cost_per_1k": 0},
    ]
    ranked = _router(models).rank_models(vram_mb=2000)

    assert [m["name"] for m in ranked] == ["known"]


def test_unmeasured_fail_rate_is_penalized():
    """没测过的模型不能被当成零失败，排在已实测低失败模型前面。"""
    models = [
        {"name": "unmeasured", "type": "local", "footprint_mb": 1000, "cost_per_1k": 0},
        {"name": "measured", "type": "local", "footprint_mb": 1000,
         "cost_per_1k": 0, "p_fail": 0.1},
    ]
    ranked = _router(models).rank_models()

    assert [m["name"] for m in ranked] == ["measured", "unmeasured"]


def test_measured_rate_overrides_configured():
    """实测失败率优先于配置值。"""
    models = [
        {"name": "a", "type": "local", "footprint_mb": 1000, "cost_per_1k": 0, "p_fail": 0.4},
        {"name": "b", "type": "local", "footprint_mb": 1000, "cost_per_1k": 0, "p_fail": 0.1},
    ]
    ranked = _router(models).rank_models(fail_rates={"a": 0.05})

    assert [m["name"] for m in ranked] == ["a", "b"]


def test_explicit_zero_fail_rate_is_not_treated_as_missing():
    """显式 p_fail=0 是有效值，不能被 0.5 的未测罚分顶掉。"""
    models = [
        {"name": "zero", "type": "local", "footprint_mb": 1000, "cost_per_1k": 0, "p_fail": 0},
        {"name": "ten", "type": "local", "footprint_mb": 1000, "cost_per_1k": 0, "p_fail": 0.1},
    ]
    ranked = _router(models).rank_models()

    assert [m["name"] for m in ranked] == ["zero", "ten"]


def test_missing_cost_is_not_free():
    """DIY 没填单价不能当成免费，否则新加的模型会直接排第一。"""
    models = [
        {"name": "diy", "type": "local", "footprint_mb": 1000},
        {"name": "free", "type": "local", "footprint_mb": 1000, "cost_per_1k": 0},
    ]
    ranked = _router(models).rank_models()

    assert [m["name"] for m in ranked] == ["free", "diy"]


def test_missing_name_does_not_crash():
    """缺 name 的 DIY 条目只应排序靠后，不应让整个模型池抛 KeyError。"""
    models = [
        {"type": "local", "footprint_mb": 1000, "cost_per_1k": 0},
        {"name": "named", "type": "local", "footprint_mb": 1000, "cost_per_1k": 0},
    ]
    ranked = _router(models).rank_models()

    assert {m.get("name") for m in ranked} == {None, "named"}


def test_duplicate_names_keep_first():
    """同名条目只保留第一条，手工复制不让同一个模型占两个坑。"""
    models = [
        {"name": "dup", "type": "local", "footprint_mb": 1000, "cost_per_1k": 9},
        {"name": "DUP", "type": "local", "footprint_mb": 1000, "cost_per_1k": 0},
    ]
    ranked = _router(models).rank_models()

    assert len(ranked) == 1
    assert ranked[0]["cost_per_1k"] == 9


def test_python38_syntax_and_utf8_no_bom():
    """老设备兜底：模型池相关文件必须能被 Python 3.8 解析，且 UTF-8 无 BOM。"""
    for name in ("model_pool.py", "router.py"):
        raw = (ROOT / "yuanheng" / name).read_bytes()
        assert not raw.startswith(b"\xef\xbb\xbf"), f"{name} 带 BOM"
        ast.parse(raw.decode("utf-8"), filename=name, feature_version=(3, 8))
