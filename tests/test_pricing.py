# tests/test_pricing.py —— Task 8 收尾：实收计价表 + usage 提取
# 2026-10-16 更新：价格表升级为「官方来源分项单价（MODEL_PRICES）+ 历史兼容层
# （USD_PER_MTOK）」。原 "qwen-cloud/kimi 待补价" 断言已随补价失效，改用真正未收录的 key。

import pytest

from farquest.models.adapter import ModelAdapter
from farquest.models.pricing import (
    LEGACY_DELTAS,
    MODEL_PRICES,
    PRICE_SOURCES,
    USD_PER_MTOK,
    cost_cny_directional,
    cost_usd,
    mixed_usd,
    priced_models,
)


def test_cost_math():
    """混合均价心算：1M tokens 的 flash = 0.42 USD；1M 输入的 sonnet = 8.64 USD。"""
    assert cost_usd("deepseek-v4-flash", 500_000, 500_000) == pytest.approx(0.42)
    assert cost_usd("claude-sonnet-5", 1_000_000, 0) == pytest.approx(8.64)


def test_local_models_explicit_zero():
    """本地模型显式入表 0.0——与"未收录返回 0"语义不同（免费 vs 待补价）。"""
    for key in ("mark-router", "mark-guard", "qwen-local"):
        assert USD_PER_MTOK[key] == 0.0
        assert mixed_usd(key) == 0.0


def test_unknown_model_is_zero():
    """未收录模型（gpt-5.6-sol 未入表）→ 0.0，不抛错不虚报。"""
    assert "gpt-5.6-sol" not in MODEL_PRICES
    assert cost_usd("gpt-5.6-sol", 1000, 1000) == 0.0
    assert mixed_usd("gpt-5.6-sol") is None      # 未收录 ≠ 零价
    assert cost_cny_directional("gpt-5.6-sol", 1000, 1000) is None


def test_newly_priced_models():
    """2026-10-16 补价：qwen-cloud / kimi 不再是"待补价 0.0"，且与官方派生值一致。"""
    for key in ("qwen-cloud", "kimi"):
        assert key in MODEL_PRICES
        assert USD_PER_MTOK[key] > 0
        assert USD_PER_MTOK[key] == mixed_usd(key)
    # kimi-k2 系列已下线，配置须指向在售的 kimi-k2.6
    assert MODEL_PRICES["kimi"]["official_model"] == "kimi-k2.6"


def test_derivation_matches_legacy_for_verified_models():
    """flash/pro 的历史混合均价与官方派生值逐字吻合（核验通过项）。"""
    for key in ("deepseek-v4-flash", "deepseek-v4-pro"):
        assert USD_PER_MTOK[key] == mixed_usd(key)


def test_legacy_deltas_are_disclosed():
    """glm / claude-sonnet-5 的历史值与官方派生值有差——差额必须显式登记，不得静默。"""
    for key, d in LEGACY_DELTAS.items():
        assert USD_PER_MTOK[key] == d["configured"]
        assert mixed_usd(key) == d["derived"]
        assert USD_PER_MTOK[key] != mixed_usd(key)


def test_sources_have_url_and_access_date():
    """每个非本地来源都必须带 URL 与访问日期，否则无法复核。"""
    for row in MODEL_PRICES.values():
        src = PRICE_SOURCES[row["source"]]
        if row["source"] == "local":
            continue
        assert src["url"].startswith("https://")
        assert src["accessed"] != "-"


def test_cost_cny_directional():
    """方向感知计价：命中/未命中/输出分项计费，与实验侧 cost_cny() 同口径。"""
    # 1M 输出、0 输入 → 纯输出价
    assert cost_cny_directional("deepseek-v4-pro", 0, 1_000_000) == pytest.approx(6.0)
    # 1M 输入全部缓存命中 → 命中价
    assert cost_cny_directional("deepseek-v4-pro", 1_000_000, 0,
                               cache_hit_tokens=1_000_000) == pytest.approx(0.025)
    # 命中数不得超过输入数（防越界：10 输入配 999 命中 → 按 10 命中计）
    assert cost_cny_directional("deepseek-v4-pro", 10, 0,
                               cache_hit_tokens=999) == pytest.approx(10 * 0.025 / 1e6)
    # 非人民币计价模型 → None（勿当 0 元）
    assert cost_cny_directional("claude-sonnet-5", 1000, 1000) is None


def test_priced_models_covers_registry_cloud_models():
    """注册表里的云端模型都应已配置单价（完备性核验的最小断言）。"""
    priced = set(priced_models())
    for key in ("deepseek-v4-flash", "deepseek-v4-pro", "glm", "qwen-cloud", "kimi",
                "claude-sonnet-5"):
        assert key in priced


def test_extract_usage_real_frame():
    """OpenAI 兼容真响应：usage 块齐全 → 提取双值。"""
    resp = {"usage": {"prompt_tokens": 12, "completion_tokens": 34}}
    assert ModelAdapter.extract_usage(resp) == (12, 34)


def test_extract_usage_missing_block():
    """dry_run 帧 / 空响应 / usage 缺字段 → (0, 0)，一律不抛错。"""
    assert ModelAdapter.extract_usage({"dry_run": True, "payload": {}}) == (0, 0)
    assert ModelAdapter.extract_usage({}) == (0, 0)
    assert ModelAdapter.extract_usage({"usage": {}}) == (0, 0)
