"""Local-only switch: cloud entries must disappear before routing or fallback."""

import json

import pytest

from yuanheng.config import ModelConfig


def write_config(tmp_path, models, default="qwen2.5:7b"):
    path = tmp_path / "models.json"
    path.write_text(json.dumps({"models": models, "default_model": default}), encoding="utf-8")
    return str(path)


LOCAL = {"name": "qwen2.5:7b", "api_url": "http://127.0.0.1:11434/api/generate", "type": "local"}
CLOUD = {
    "name": "deepseek-chat",
    "api_url": "https://api.deepseek.com/chat/completions",
    "type": "cloud",
    "api_key_env": "DEEPSEEK_API_KEY",
}


def test_local_only_drops_cloud(tmp_path, monkeypatch):
    monkeypatch.setenv("YUANHENG_LOCAL_ONLY", "1")
    cfg = ModelConfig(write_config(tmp_path, [LOCAL, CLOUD]))
    assert [m["name"] for m in cfg.models] == ["qwen2.5:7b"]


def test_local_only_resets_cloud_default(tmp_path, monkeypatch):
    monkeypatch.setenv("YUANHENG_LOCAL_ONLY", "1")
    cfg = ModelConfig(write_config(tmp_path, [CLOUD, LOCAL], default="deepseek-chat"))
    assert cfg.default_model == "qwen2.5:7b"
    assert cfg.current_model == "qwen2.5:7b"


def test_default_keeps_all_models(tmp_path, monkeypatch):
    monkeypatch.delenv("YUANHENG_LOCAL_ONLY", raising=False)
    cfg = ModelConfig(write_config(tmp_path, [LOCAL, CLOUD]))
    assert [m["name"] for m in cfg.models] == ["qwen2.5:7b", "deepseek-chat"]


def test_local_only_without_local_models_fails(tmp_path, monkeypatch):
    monkeypatch.setenv("YUANHENG_LOCAL_ONLY", "1")
    with pytest.raises(ValueError):
        ModelConfig(write_config(tmp_path, [CLOUD], default="deepseek-chat"))
