#!/usr/bin/env python3
"""pricing.py —— LLM 实收成本计价表（Task 8 收尾；2026-10-16 价格核验版）

分工（两段式 token 账本）：
  事前预估 = dispatcher/core.py 字符启发式 → 管调度决策
  事后实收 = adapter 提取 usage 真值 × 本表单价 → 管审计对账
两者差值（预估 vs 实收）是 Task 9 的分析素材。

两层价格（勿混）：
  1) MODEL_PRICES —— **权威配置**：官方分项单价（输入缓存命中 / 输入缓存未命中 / 输出），
     币种随厂商（CNY 或 USD），来源见 PRICE_SOURCES（含 URL + 访问日期）。
     方向感知计价走 cost_cny_directional()；"1M 入 + 1M 出"合计价走 mixed_usd()。
  2) USD_PER_MTOK —— **历史兼容层**：方向无关"混合均价"（USD / 百万 tokens），
     仅 cost_usd() 使用（execution_graph 运行时账本 + 既有测试依赖其形状）。
     2026-10-16 经 experiments/price_verify.py 复核：flash/pro 与官方派生值吻合；
     glm / claude-sonnet-5 与派生值有差额，见 LEGACY_DELTAS——**保留原值不静默修改**，
     差异由验证报告披露，等口径确认后再动。

混合均价派生公式（用于复现与核验历史值；命名沿用历史，严格说不是"均值"）：
  mixed_usd = round((输入未命中单价 + 输出单价) 折美元, 2)
  即"1M 输入 + 1M 输出"的合计价折美元。请勿当作"平均 token 单价"使用。

诚实边界：
- 未收录模型 cost_usd 返回 0.0 = "待补价"，不是"免费"——勿当真实零成本。
- 本地模型显式入表为 0.0，与"未收录"区分开。
- 本表为**公开牌价**，不含任何商务折扣；实际结算价不同须另开覆盖表，勿直接改本表。
- 官方页未列出的档位（如 Claude 缓存命中价）一律置 None 并标注，**不猜数**。
"""
from __future__ import annotations

from typing import Optional

# 折算口径（与《Task1-10 全量测试全球对标与定价》报告一致）
USD_CNY = 7.13

# 官方来源：URL + 访问日期（复核时逐条回访，访问日期须随价格更新）
PRICE_SOURCES: dict[str, dict[str, str]] = {
    "deepseek": {
        "url": "https://api-docs.deepseek.com/zh-cn/quick_start/pricing",
        "accessed": "2026-10-16",
    },
    "zhipu": {
        "url": "https://bigmodel.cn/pricing",
        "accessed": "2026-10-16",
    },
    "aliyun": {
        "url": "https://help.aliyun.com/zh/model-studio/qwen-max",
        "accessed": "2026-10-16",
    },
    "kimi": {
        "url": "https://platform.kimi.com/docs/pricing/chat-k26",
        "accessed": "2026-10-16",
    },
    "anthropic": {
        "url": "https://platform.claude.com/docs/en/models/sonnet-5/overview",
        "accessed": "2026-10-16",
    },
    "local": {"url": "local", "accessed": "-"},
}

# 权威分项单价。currency=CNY → 元/百万 tokens；currency=USD → 美元/百万 tokens。
# key 与 farquest/models/registry.py 的模型 key 对齐。
MODEL_PRICES: dict[str, dict] = {
    # ---- 本地模型：显式零成本（与"未收录返回 0"语义不同）----
    "mark-router": {"currency": "CNY", "input_cache_hit": 0.0, "input_cache_miss": 0.0,
                    "output": 0.0, "source": "local", "official_model": "本机"},
    "mark-guard": {"currency": "CNY", "input_cache_hit": 0.0, "input_cache_miss": 0.0,
                   "output": 0.0, "source": "local", "official_model": "本机"},
    "qwen-local": {"currency": "CNY", "input_cache_hit": 0.0, "input_cache_miss": 0.0,
                   "output": 0.0, "source": "local", "official_model": "本机"},
    # ---- 云端：官方牌价（2026-10-16 核验）----
    "deepseek-v4-flash": {"currency": "CNY", "input_cache_hit": 0.02,
                          "input_cache_miss": 1.0, "output": 2.0,
                          "source": "deepseek", "official_model": "deepseek-v4-flash"},
    "deepseek-v4-pro": {"currency": "CNY", "input_cache_hit": 0.025,
                        "input_cache_miss": 3.0, "output": 6.0,
                        "source": "deepseek", "official_model": "deepseek-v4-pro"},
    "glm": {"currency": "CNY", "input_cache_hit": 0.23, "input_cache_miss": 0.8,
            "output": 2.8, "source": "zhipu", "official_model": "glm-5.3-flash",
            "note": "标准价；智谱另有【限时五折】0.115/0.4/1.4（活动价，不并入牌价）"},
    "qwen-cloud": {"currency": "CNY", "input_cache_hit": 0.48, "input_cache_miss": 2.4,
                   "output": 9.6, "source": "aliyun", "official_model": "qwen-max",
                   "note": "华北2（北京）站；国际站为 2.349/11.743/46.971（贵约 4.9 倍），"
                           "选站会直接改变成本口径"},
    "kimi": {"currency": "CNY", "input_cache_hit": 1.10, "input_cache_miss": 6.50,
             "output": 27.0, "source": "kimi", "official_model": "kimi-k2.6",
             "note": "registry 仍写 api_model=kimi-k2；kimi-k2 系列已公告 2026-05-25 下线，"
                     "此处按在售的 kimi-k2.6 计价"},
    "claude-sonnet-5": {"currency": "USD", "input_cache_hit": None,
                        "input_cache_miss": 2.0, "output": 10.0,
                        "source": "anthropic", "official_model": "claude-sonnet-5",
                        "note": "官方页仅列输入 $2 / 输出 $10；缓存命中价未列，置 None 不猜"},
}

# 历史兼容层：方向无关"混合均价"（USD / 百万 tokens），仅 cost_usd() 使用。
USD_PER_MTOK: dict[str, float] = {
    # 本地模型：显式零成本
    "mark-router": 0.0,
    "mark-guard": 0.0,
    "qwen-local": 0.0,
    # 云端模型：历史口径（flash/pro 经 2026-10-16 核验与官方派生值吻合）
    "deepseek-v4-flash": 0.42,
    "deepseek-v4-pro": 1.26,
    "glm": 0.36,               # ⚠️ 与官方派生值 0.50 有差，见 LEGACY_DELTAS
    "claude-sonnet-5": 8.64,   # ⚠️ 与官方派生值 12.00 有差，见 LEGACY_DELTAS
    # 2026-10-16 新补价（此前为"待补价 0.0"）：由 MODEL_PRICES 派生
    "qwen-cloud": 1.68,
    "kimi": 4.70,
}

# 历史值与官方派生值的差额台账（**只记录，不自动改写**）：
# 两处差额均为派生值的约 0.72 倍（glm 0.713 / claude 0.720），疑似同一系数所致
# （商务折扣？口径误算？），用途待人工确认后再决定是否对齐。
LEGACY_DELTAS: dict[str, dict] = {
    "glm": {"configured": 0.36, "derived": 0.50,
            "ratio": 0.72, "impact": "若按 0.36 计价，GLM-5.3-Flash 成本被低估约 28%"},
    "claude-sonnet-5": {"configured": 8.64, "derived": 12.00,
                        "ratio": 0.72, "impact": "若按 8.64 计价，Claude Sonnet 5 成本被低估约 28%"},
}


def mixed_usd(model_key: str) -> Optional[float]:
    """派生"1M 输入（未命中）+ 1M 输出"合计价（USD/百万 tokens）。

    未收录或关键档位缺失 → None（区别于本地模型的 0.0）。
    """
    row = MODEL_PRICES.get(model_key)
    if row is None:
        return None
    miss, out = row.get("input_cache_miss"), row.get("output")
    if miss is None or out is None:
        return None
    total = miss + out
    if row["currency"] == "CNY":
        return round(total / USD_CNY, 2)
    return round(total, 2)


def cost_cny_directional(model_key: str, prompt_tokens: int, completion_tokens: int,
                         cache_hit_tokens: int = 0) -> Optional[float]:
    """方向感知实收成本（元）。与实验侧 cost_cny() 同口径，供运行时/审计复用。

    未收录或非人民币计价的模型 → None（勿当 0 元）。
    """
    row = MODEL_PRICES.get(model_key)
    if row is None or row["currency"] != "CNY":
        return None
    p = max(0, int(prompt_tokens or 0))
    c = max(0, int(completion_tokens or 0))
    hit = min(max(0, int(cache_hit_tokens or 0)), p)
    miss = p - hit
    return (hit * row["input_cache_hit"] + miss * row["input_cache_miss"]
            + c * row["output"]) / 1_000_000


def cost_usd(model_key: str, prompt_tokens: int, completion_tokens: int) -> float:
    """按历史"混合均价"计实收成本。未收录模型返回 0.0（待补价，见模块 docstring）。"""
    price = USD_PER_MTOK.get(model_key)
    if price is None:
        return 0.0
    return (prompt_tokens + completion_tokens) / 1_000_000 * price


def priced_models() -> list[str]:
    """已配置单价的模型 key（含本地零价），供完备性核验使用。"""
    return sorted(MODEL_PRICES)
