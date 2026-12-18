"""Runtime state of loaded Ollama models: /api/ps detail must reach the status panel."""

from yuanheng.core import YuanHengAgent


class FakeResponse:
    status_code = 200

    def __init__(self, payload):
        self._payload = payload

    def json(self):
        return self._payload


def _agent(cache=None):
    agent = YuanHengAgent.__new__(YuanHengAgent)
    agent.base_url = "http://127.0.0.1:11434"
    agent._loaded_cache = cache or {"at": 0.0, "names": []}
    return agent


def test_loaded_runtime_reports_window_and_vram(monkeypatch):
    calls = []

    def fake_get(url, timeout=None):
        calls.append(url)
        return FakeResponse({"models": [{
            "name": "QWEN2.5:7B",
            "context_length": 4096,
            "size_vram": 3 * 1048576,
        }]})

    monkeypatch.setattr("requests.get", fake_get)
    agent = _agent()

    runtime = agent.get_loaded_runtime()

    assert runtime == [{"name": "qwen2.5:7b", "context_length": 4096, "size_vram_mb": 3}]
    assert agent.get_loaded_models() == ["qwen2.5:7b"]
    assert len(calls) == 1, "5 秒 TTL 内只允许打一次 /api/ps"


def test_loaded_runtime_is_empty_when_ps_fails(monkeypatch):
    def fake_get(url, timeout=None):
        raise OSError("connection refused")

    monkeypatch.setattr("requests.get", fake_get)
    agent = _agent()

    assert agent.get_loaded_runtime() == []
    assert agent.get_loaded_models() == []
