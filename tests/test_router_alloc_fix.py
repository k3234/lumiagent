"""Allocation fixes: short acks stay local, complex asks skip 1.5B models, cloud cost 0 is unknown."""

from yuanheng.model_pool import rank_models
from yuanheng.router import HermesRouter

MODELS = [
    {
        "name": "qwen2.5:7b",
        "type": "local",
        "footprint_mb": 4392,
        "api_url": "http://127.0.0.1:11434/api/generate",
        "description": "局域网服务器模型，擅长Python代码生成、任务拆解、基础问答，适合日常辅助",
    },
    {
        "name": "qwen2.5:3b",
        "type": "local",
        "footprint_mb": 0,
        "api_url": "http://127.0.0.1:11434/api/generate",
        "description": "轻量千问，响应快，适合做交叉复算与审议",
    },
    {
        "name": "deepseek-r1:1.5b",
        "type": "local",
        "footprint_mb": 0,
        "api_url": "http://127.0.0.1:11434/api/generate",
        "description": "擅长推理与代码解释",
    },
    {
        "name": "deepseek-chat",
        "type": "cloud",
        "cost_per_1k": 0,
        "api_url": "https://api.deepseek.com/chat/completions",
        "description": "擅长复杂代码生成、数学推理、长文写作",
    },
]


class StubConfig:
    def __init__(self, models):
        self.models = models


def router():
    return HermesRouter(StubConfig(MODELS))


def test_short_ack_is_simple_and_stays_local():
    ask = "只回覆 OK"
    assert router().assess_complexity(ask) == "简单"
    assert router().route(ask)["recommended_model"] in {"qwen2.5:7b", "qwen2.5:3b", "deepseek-r1:1.5b"}


def test_complex_design_picks_large_local_model():
    ask = "设计一套完整的本地优先路由方案"
    result = router().route(ask)
    assert result["complexity"] == "复杂"
    assert result["recommended_model"] == "qwen2.5:7b"


def test_cloud_zero_cost_ranks_after_free_local():
    ranked = [m["name"] for m in rank_models(MODELS, data_class="public")]
    assert ranked.index("qwen2.5:7b") < ranked.index("deepseek-chat")
