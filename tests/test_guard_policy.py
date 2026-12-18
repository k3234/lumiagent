# tests/test_guard_policy.py — 网关失败三档策略

from yuanheng.guard_policy import DEFAULT_MODE, MODES, mode, on_guard_error


def test_mode_default_and_invalid(monkeypatch):
    monkeypatch.delenv("YUANHENG_GUARD_POLICY", raising=False)
    assert mode() == DEFAULT_MODE == "balanced"
    monkeypatch.setenv("YUANHENG_GUARD_POLICY", "unknown")
    assert mode() == "balanced"
    monkeypatch.setenv("YUANHENG_GUARD_POLICY", "STRICT")
    assert mode() == "strict"


def test_on_guard_error_mapping(monkeypatch):
    assert on_guard_error("strict") == "deny"
    assert on_guard_error("balanced") == "secret"
    assert on_guard_error("open") == "allow"
    monkeypatch.setenv("YUANHENG_GUARD_POLICY", "open")
    assert on_guard_error() == "allow"
    assert set(MODES) == {"strict", "balanced", "open"}


def test_set_mode_validates_and_applies(monkeypatch):
    """CLI /guard 切换：合法值写入环境变量，非法值不改动当前档位。"""
    from yuanheng.guard_policy import set_mode

    monkeypatch.setenv("YUANHENG_GUARD_POLICY", "balanced")
    assert set_mode("STRICT") is True
    assert mode() == "strict"
    assert set_mode("weird") is False
    assert mode() == "strict"


def _orch(guard):
    from yuanheng.orchestrator import Orchestrator
    models = [
        {"name": "local-a", "type": "local", "api_url": "http://127.0.0.1:1",
         "api_style": "ollama"},
        {"name": "cloud-b", "type": "cloud", "api_url": "https://example.com/v1",
         "api_style": "openai", "api_key_env": "TEST_KEY"},
    ]
    return Orchestrator(models, lambda m, p: ("ok", None), guard=guard)


def test_gate_follows_policy(monkeypatch):
    def boom(text, task_type):
        raise RuntimeError("guard down")

    orch = _orch(boom)
    monkeypatch.setenv("YUANHENG_GUARD_POLICY", "strict")
    assert orch._gate("x", "t") == "deny"
    monkeypatch.setenv("YUANHENG_GUARD_POLICY", "balanced")
    assert orch._gate("x", "t") == "secret"
    monkeypatch.setenv("YUANHENG_GUARD_POLICY", "open")
    assert orch._gate("x", "t") is None


def test_strict_mode_stops_orchestrate(monkeypatch):
    def boom(text, task_type):
        raise RuntimeError("guard down")

    monkeypatch.setenv("YUANHENG_GUARD_POLICY", "strict")
    out = _orch(boom).run("写一个函数")
    assert out["needs_user"] is True
    assert "严格模式" in out["reason"]


def test_core_fallback_follows_policy(monkeypatch):
    from yuanheng.core import YuanHengAgent
    agent = YuanHengAgent.__new__(YuanHengAgent)  # 只测回落逻辑，不初始化模型

    monkeypatch.setenv("YUANHENG_GUARD_POLICY", "strict")
    assert agent._guard_fallback(RuntimeError("down")) == "deny"
    assert agent.last_guard["deny"] is True

    monkeypatch.setenv("YUANHENG_GUARD_POLICY", "balanced")
    assert agent._guard_fallback(RuntimeError("down")) == "secret"
    assert agent.last_guard["data_class"] == "secret"

    monkeypatch.setenv("YUANHENG_GUARD_POLICY", "open")
    assert agent._guard_fallback(RuntimeError("down")) is None
    assert "data_class" not in agent.last_guard


def test_balanced_mode_only_local(monkeypatch):
    def boom(text, task_type):
        raise RuntimeError("guard down")

    monkeypatch.setenv("YUANHENG_GUARD_POLICY", "balanced")
    orch = _orch(boom)
    orch.data_class = orch._gate("x", "t")
    names = [info["name"] for info in orch._allowed([
        {"name": "local-a", "type": "local"}, {"name": "cloud-b", "type": "cloud"}])]
    assert names == ["local-a"]
