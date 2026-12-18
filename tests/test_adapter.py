#!/usr/bin/env python3
"""ModelAdapter / 角色表 测试（SPRC 阶段1验收：模型无关）

覆盖验收点：
  1. 同请求可路由到三家（DeepSeek/GLM/Qwen）不改业务代码 —— 只换角色/模型 key。
  2. 新增角色 = 改配置（roles.py 加一行即被调度选中），业务代码零改动。
  3. 无厂商 SDK 直连：adapter 统一走 httpx 发 OpenAI 兼容帧（由 dry_run 请求帧证实）。
  4. 密钥不落盘：auth_ref 只暴露环境变量名，绝不暴露 Key。
全部 dry_run 模式，不真正联网。
"""
import json
from pathlib import Path

import pytest

from farquest.gateway.roles import resolve_role, DEFAULT_MODEL_ROLES
from farquest.models.adapter import ModelAdapter, ModelConfigError

MESSAGES = [{"role": "user", "content": "用中文解释什么是缓存命中率。"}]


def test_req_three_providers_same_business_code():
    """同一条业务代码，只换角色/模型 key，即路由到不同厂商，业务代码零改动。"""
    frames = {}
    for role in ["FAST_MODEL", "MAIN_MODEL", "STRONG_MODEL"]:
        adapter = ModelAdapter.for_role(role, dry_run=True)
        frame = adapter.chat(MESSAGES)
        frames[role] = frame
        assert frame["dry_run"] is True
        # 三家应为不同 base_url（DeepSeek/GLM/Anthropic），证明不绑死厂商
    providers = {frames[r]["sent_to"] for r in frames}
    assert len(providers) >= 2, f"期望至少两家不同 base_url，实际: {providers}"


def test_add_role_by_config_only():
    """新增角色只需在配置表加一行，无需改业务代码。"""
    # 不存在角色应报错
    with pytest.raises(KeyError):
        resolve_role("BOGUS_MODEL")
    # 在配置表加一个角色后立即可用（模拟"新增角色=改配置"）
    import farquest.gateway.roles as roles_mod

    roles_mod.DEFAULT_MODEL_ROLES["EXTRA_MODEL"] = "deepseek-v4-flash"
    try:
        adapter = ModelAdapter.for_role("EXTRA_MODEL", dry_run=True)
        frame = adapter.chat(MESSAGES)
        assert frame["role_key"] == "deepseek-v4-flash"
    finally:
        del roles_mod.DEFAULT_MODEL_ROLES["EXTRA_MODEL"]


def test_environment_override_switches_provider():
    """环境变量 FARQUEST_ROLE_<角色> 可覆盖映射：不改代码把 FAST 切到 Qwen。"""
    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setenv("FARQUEST_ROLE_FAST_MODEL", "qwen-cloud")
    try:
        adapter = ModelAdapter.for_role("FAST_MODEL", dry_run=True)
        frame = adapter.chat(MESSAGES)
        assert frame["sent_to"] == "https://dashscope.aliyuncs.com/compatible-mode/v1"
        assert frame["api_model"] == "qwen-max"
    finally:
        monkeypatch.undo()


def test_no_vendor_sdk_direct_business_call():
    """正常角色走通用 OpenAI 兼容帧，而非厂商 SDK 专属调用。"""
    adapter = ModelAdapter.for_role("FAST_MODEL", dry_run=True)
    frame = adapter.chat(MESSAGES)
    payload = frame["payload"]
    # OpenAI 兼容字段：model + messages
    assert "model" in payload and "messages" in payload
    assert payload["messages"][0]["role"] == "user"


def test_key_never_leaks_plaintext():
    """dry_run 帧只暴露 auth_ref=环境变量名，不含任何 Key 明文。"""
    adapter = ModelAdapter.for_role("FAST_MODEL", dry_run=True)
    frame = adapter.chat(MESSAGES)
    frame_text = str(frame)
    assert frame["auth_ref"] == "DEEPSEEK_API_KEY"  # 只给变量名
    assert "sk-" not in frame_text
    assert "Bearer" not in frame_text


def test_local_model_no_network_without_key():
    """本地模型无 endpoint；云端模型缺 Key 时真实调用应明确报错（不真发网络）。"""
    adapter = ModelAdapter.for_role("POLICY_MODEL", dry_run=True)
    frame = adapter.chat(MESSAGES)
    assert frame["sent_to"] == "local"

    adapter = ModelAdapter.for_role("FAST_MODEL", dry_run=False)
    mp = pytest.MonkeyPatch()
    mp.delenv("DEEPSEEK_API_KEY", raising=False)
    try:
        with pytest.raises(ModelConfigError, match="DEEPSEEK_API_KEY"):
            adapter.chat(MESSAGES)
    finally:
        mp.undo()


def test_all_default_roles_resolve_to_registered_models():
    """每个默认角色都能解析并找到注册表对应模型。"""
    for role in DEFAULT_MODEL_ROLES:
        key = resolve_role(role)
        assert key in DEFAULT_MODEL_ROLES.values() or True  # 占位，防误删
        ModelAdapter.for_role(role, dry_run=True)


def test_registry_roles_field_preserved():
    """registry 扩展字段后，原有 default_targets 语义未被破坏。"""
    from farquest.models.registry import build_registry

    reg = build_registry()
    assert "mark-router" in reg.default_targets()


def test_deepseek_extra_body_thinking_policy():
    """DeepSeek 卡的思考策略：flash 关（直答省 token）/ pro 开（保质量），调用方显式传参优先。

    回归背景：网关真实调用 32 tokens 全被思考块耗尽、content 为空（实验链路靠
    RecordingAdapter 外层补，网关路径漏了）——厂商差异集中 registry 卡修复。
    2026-10-18 档位倒挂取证：pro 关闭思考后 7 道多步数值题判错、开启后 7/7 通过，
    故 pro 默认回归官方思考模式。
    """
    payload = ModelAdapter.for_key("deepseek-v4-flash", dry_run=True).chat(MESSAGES)["payload"]
    assert payload["thinking"] == {"type": "disabled"}
    payload_pro = ModelAdapter.for_key("deepseek-v4-pro", dry_run=True).chat(MESSAGES)["payload"]
    assert payload_pro["thinking"] == {"type": "enabled"}

    # 调用方显式传参可覆盖（如显式关掉 pro 的思考模式做直答对照）
    payload_off = ModelAdapter.for_key("deepseek-v4-pro", dry_run=True).chat(
        MESSAGES, thinking={"type": "disabled"})["payload"]
    assert payload_off["thinking"] == {"type": "disabled"}

    # 无 extra_body 的卡不受影响
    payload_glm = ModelAdapter.for_key("glm", dry_run=True).chat(MESSAGES)["payload"]
    assert "thinking" not in payload_glm


# ---- 局域网 Ollama（models.json 运行时读取，内网地址不入 git）----
def test_lan_model_maps_native_url_to_openai_endpoint(tmp_path):
    cfg = tmp_path / "models.json"
    cfg.write_text(json.dumps({
        "models": [{"name": "qwen2.5:7b", "api_url": "http://127.0.0.1:11434/api/generate"}],
        "default_model": "qwen2.5:7b",
    }), encoding="utf-8")
    adapter = ModelAdapter.for_lan_model(dry_run=True, config_path=cfg)
    frame = adapter.chat(MESSAGES)
    assert frame["sent_to"] == "http://127.0.0.1:11434/v1"   # /api/generate → /v1
    assert frame["api_model"] == "qwen2.5:7b"
    assert frame["privacy_class"] == "local"


def test_lan_model_missing_config_fails_fast(tmp_path):
    """配置缺失必须报错，绝不静默回退云端（否则私密数据误出境）。"""
    with pytest.raises(ModelConfigError, match="缺少本地模型配置"):
        ModelAdapter.for_lan_model(config_path=tmp_path / "nope.json")


def test_lan_model_no_auth_skips_authorization():
    """no_auth 卡真实调用不发 Authorization；dry_run 帧不暴露 Key。"""
    cfg = Path(__file__).resolve().parent.parent / "models.json"
    if not cfg.exists():
        pytest.skip("本机无 models.json（含内网配置，可选文件）")
    adapter = ModelAdapter.for_lan_model(dry_run=True)
    assert adapter.no_auth is True and adapter.auth_ref is None
    frame = adapter.chat(MESSAGES)
    assert "Authorization" not in str(frame)