"""Routing policy: local first, escalate to cloud only over the window or on failure."""

from yuanheng.core import YuanHengAgent


class FakeConfig:
    def __init__(self, infos):
        self.infos = infos

    def get_model_info(self, name):
        return self.infos.get(name)


class FakeRouter:
    def __init__(self, payload):
        self.payload = payload

    def route(self, _user_input):
        return dict(self.payload)


def _agent(candidates, policy="local_first", loaded=None, window=4096):
    agent = YuanHengAgent.__new__(YuanHengAgent)
    agent.model = "cloud-model"
    agent.routing_policy = policy
    agent.device_mode = "标准"
    agent.device_penalties = {"标准": 0.6}
    agent.config = FakeConfig({
        "local-model": {"type": "local"},
        "cloud-model": {"type": "cloud"},
    })
    agent.router = FakeRouter({
        "recommended_model": "cloud-model",
        "fallback_model": "local-model",
        "all_candidates": candidates,
        "routing_log": [],
    })
    agent.get_loaded_models = lambda: loaded or []
    agent.get_loaded_runtime = lambda: (
        [{"name": "local-model", "context_length": window, "size_vram_mb": 0}]
        if loaded else []
    )
    agent.local_window_tokens = lambda name: window
    agent.switched = []

    def fake_switch(name):
        agent.switched.append(name)
        agent.model = name
        return True, f"switched to {name}"

    agent.switch_model = fake_switch
    return agent


def test_local_first_beats_higher_cloud_score():
    agent = _agent([("cloud-model", 0.9), ("local-model", 0.5)])

    result = agent.route("你好")

    assert result["recommended_model"] == "local-model"
    assert result["local_first"] is True
    assert agent.switched == ["local-model"]
    assert any("本地优先" in line for line in result["routing_log"])


def test_over_window_escalates_to_cloud():
    agent = _agent([("cloud-model", 0.9), ("local-model", 0.5)], window=4096)
    long_input = "字" * 4000

    result = agent.route(long_input)

    assert result["recommended_model"] == "cloud-model"
    assert "local_first" not in result
    assert any("超窗升云" in line for line in result["routing_log"])


def test_score_first_keeps_old_ordering():
    agent = _agent([("cloud-model", 0.9), ("local-model", 0.5)], policy="score_first")

    result = agent.route("你好")

    assert result["recommended_model"] == "cloud-model"
    assert "local_first" not in result


def test_token_estimate_is_conservative():
    assert YuanHengAgent.estimate_tokens("你好") == 2
    assert YuanHengAgent.estimate_tokens("abcdefgh") == 2
    assert YuanHengAgent.estimate_tokens("") == 1
