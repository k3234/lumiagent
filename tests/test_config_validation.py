# tests/test_config_validation.py — 新增/导入模型时的落盘前校验

import json

from yuanheng.config import ModelConfig

VALID = {"name": "ok", "type": "local", "api_url": "http://127.0.0.1:11434/api/generate"}


def _config(tmp_path, models=None):
    path = tmp_path / "models.json"
    path.write_text(json.dumps({"models": models or [VALID]}), encoding="utf-8")
    return ModelConfig(str(path))


def test_add_model_accepts_valid_entry(tmp_path):
    cfg = _config(tmp_path)
    ok, msg = cfg.add_model({"name": "new", "type": "cloud",
                             "api_url": "https://api.example.com/chat/completions"})

    assert ok, msg
    assert cfg.get_model_info("new") is not None


def test_add_model_rejects_unknown_type(tmp_path):
    cfg = _config(tmp_path)
    ok, msg = cfg.add_model({"name": "bad", "type": "edge", "api_url": "http://x"})

    assert not ok
    assert "type" in msg
    assert cfg.get_model_info("bad") is None


def test_add_model_rejects_bad_url(tmp_path):
    cfg = _config(tmp_path)
    ok, msg = cfg.add_model({"name": "bad", "type": "local", "api_url": "127.0.0.1"})

    assert not ok
    assert "api_url" in msg


def test_add_model_rejects_missing_name(tmp_path):
    cfg = _config(tmp_path)
    ok, msg = cfg.add_model({"type": "local", "api_url": "http://x"})

    assert not ok
    assert "name" in msg


def test_add_models_skips_invalid_entries(tmp_path):
    cfg = _config(tmp_path)
    added, skipped = cfg.add_models([
        {"name": "good", "type": "cloud", "api_url": "https://api.example.com/v1/chat"},
        {"name": "no_type", "api_url": "https://api.example.com/v1/chat"},
        {"name": "", "type": "local", "api_url": "http://x"},
    ])

    assert added == ["good"]
    assert set(skipped) == {"no_type", ""}


def test_options_and_keep_alive_validation(tmp_path):
    cfg = _config(tmp_path)
    ok, msg = cfg.add_model({"name": "tuned", "type": "local",
                             "api_url": "http://127.0.0.1:11434/api/chat",
                             "options": {"num_ctx": 512, "num_thread": 4},
                             "keep_alive": "30m"})
    assert ok, msg

    ok, msg = cfg.add_model({"name": "bad_opt", "type": "local",
                             "api_url": "http://127.0.0.1:11434/api/chat",
                             "options": "num_ctx=512"})
    assert not ok and "options" in msg

    ok, msg = cfg.add_model({"name": "bad_keep", "type": "local",
                             "api_url": "http://127.0.0.1:11434/api/chat",
                             "keep_alive": {"seconds": 30}})
    assert not ok and "keep_alive" in msg

    ok, msg = cfg.add_model({"name": "bad_style", "type": "local",
                             "api_url": "http://127.0.0.1:8080/v1/chat/completions",
                             "api_style": "grpc"})
    assert not ok and "api_style" in msg

    ok, msg = cfg.add_model({"name": "tuned_t", "type": "local",
                             "api_url": "http://127.0.0.1:11434/api/chat",
                             "timeout": 8.5})
    assert ok, msg

    ok, msg = cfg.add_model({"name": "bad_timeout", "type": "local",
                             "api_url": "http://127.0.0.1:11434/api/chat",
                             "timeout": 0})
    assert not ok and "timeout" in msg


def test_update_model_merges_and_validates(tmp_path):
    cfg = _config(tmp_path)
    ok, msg = cfg.update_model("ok", {"options": {"num_thread": 4},
                                      "keep_alive": "10m"})
    assert ok, msg
    info = cfg.get_model_info("ok")
    assert info["options"]["num_thread"] == 4 and info["keep_alive"] == "10m"

    ok, msg = cfg.update_model("ok", {"api_style": "grpc"})
    assert not ok and "api_style" in msg

    ok, msg = cfg.update_model("missing", {})
    assert not ok and "不存在" in msg
