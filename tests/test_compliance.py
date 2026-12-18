#!/usr/bin/env python3
"""Compliance/Policy Gate（SPRC Task 2）测试

覆盖验收点：
  1. 未登记 model/provider 100% 拒接（fail-closed）。
  2. 数据驻留不满足 → 出域前拦截（境外 provider 只承载 public，传 pi/secret 即拒）。
  3. 本地模型承载全部数据类别（secret 也放行，不出境）。
  4. 国产境内云承载 public/pi 但不承载 secret。
  5. 拦截/放行均落审计（JSONL 持久化 + 内存 recent）。
  6. 网关集成：X-Farquest-Data-Class 声明敏感数据打到境外 → HTTP 403，并留审计。
    （注：registry 未登记模型的 400 拒接属注册表层，单测直接覆盖本门的未登记 provider 分支。）
全 dry_run / 只读查表，不真正联网、不出现任何真实凭据。
"""
import json
import pytest

from farquest.gateway.compliance import ComplianceGate


@pytest.fixture
def gate(tmp_path):
    gate = ComplianceGate(audit_path=str(tmp_path / "comp_audit.jsonl"))
    return gate


# ---- 1. 未登记 100% 拒接（fail-closed） ----
def test_unregistered_model_rejected(gate):
    v = gate.evaluate("totally-made-up-model")
    assert not v.allowed
    assert v.reason.startswith("unregistered_provider")


def test_unregistered_provider_rejected(gate):
    v = gate.evaluate("openai")  # 未在本项目合规表登记
    assert not v.allowed
    assert v.reason.startswith("unregistered_provider")


def test_bare_provider_name_without_registry_not_allowed(gate):
    # 裸 provider 名=登记过也直接拒（策略保守：必须走登记模型卡查询）
    v = gate.evaluate("configurable")  # status=blocked
    assert not v.allowed
    assert "compliance_status" in v.reason or "blocked" in v.reason


# ---- 2. 数据驻留不满足 → 出域拦截 ----
def test_overseas_rejects_pi(gate):
    v = gate.evaluate("claude-sonnet-5", data_class="pi")
    assert not v.allowed
    assert "data_residency_egress_blocked" in v.reason


def test_overseas_rejects_secret(gate):
    v = gate.evaluate("claude-sonnet-5", data_class="secret")
    assert not v.allowed


def test_overseas_allows_public(gate):
    v = gate.evaluate("claude-sonnet-5", data_class="public")
    assert v.allowed
    assert v.reason == "ok"


# ---- 3. 本地模型承载全部（secret 也不出域） ----
def test_local_handles_secret(gate):
    v = gate.evaluate("qwen-local", data_class="secret")
    assert v.allowed


def test_local_policy_guard_allowed(gate):
    v = gate.evaluate("mark-guard", data_class="pi")
    assert v.allowed
    assert v.provider == "local"


# ---- 4. 国产境内云承载 public/pi，不承载 secret ----
def test_cn_cloud_public_and_pi_ok(gate):
    assert gate.evaluate("deepseek-v4-flash", data_class="public").allowed
    assert gate.evaluate("deepseek-v4-flash", data_class="pi").allowed
    assert gate.evaluate("glm", data_class="public").allowed
    assert gate.evaluate("qwen-cloud", data_class="pi").allowed


def test_cn_cloud_secret_egress_blocked(gate):
    v = gate.evaluate("deepseek-v4-flash", data_class="secret")
    assert not v.allowed
    assert "data_residency_egress_blocked" in v.reason


# ---- 5. 审计落盘 ----
def test_audit_persisted_and_recent(gate, tmp_path):
    v = gate.evaluate("claude-sonnet-5", data_class="secret")
    rec = gate.audit("claude-sonnet-5", "secret", v, extra={"trigger": "unit"})
    assert rec["allowed"] is False
    assert len(gate.recent) == 1

    lines = (tmp_path / "comp_audit.jsonl").read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == 1
    stored = json.loads(lines[0])
    assert stored["model_key"] == "claude-sonnet-5"
    assert stored["allowed"] is False
    assert stored["trace"]["trigger"] == "unit"


# ---- 6. 网关集成（FastAPI TestClient，dry_run） ----
def test_gateway_blocks_overseas_secret_and_audits(monkeypatch, tmp_path):
    import farquest.gateway.app as app_mod
    from fastapi.testclient import TestClient

    monkeypatch.setenv("FARQUEST_DRY_RUN", "1")
    # 用临时审计文件，隔离测试产物
    app_mod._gate = ComplianceGate(audit_path=str(tmp_path / "gw_audit.jsonl"))
    client = TestClient(app_mod.app)

    payload = {
        "model": "claude-sonnet-5",
        "messages": [{"role": "user", "content": "分析一段含密钥的配置"}],
        "max_tokens": 512,
    }
    resp = client.post("/v1/chat/completions", json=payload,
                       headers={"X-Farquest-Data-Class": "secret"})
    assert resp.status_code == 403
    assert "data_residency_egress_blocked" in resp.json()["detail"]

    # 拦截已留审计
    lines = (tmp_path / "gw_audit.jsonl").read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == 1
    assert json.loads(lines[0])["data_class"] == "secret"


def test_gateway_allows_public_to_overseas(monkeypatch):
    import farquest.gateway.app as app_mod
    from fastapi.testclient import TestClient

    monkeypatch.setenv("FARQUEST_DRY_RUN", "1")
    client = TestClient(app_mod.app)
    payload = {
        "model": "claude-sonnet-5",
        "messages": [{"role": "user", "content": "公开技术问答"}],
    }
    resp = client.post("/v1/chat/completions", json=payload,
                       headers={"X-Farquest-Data-Class": "public"})
    assert resp.status_code == 200
    assert resp.json().get("dry_run") is True


def test_list_models_exposes_compliance():
    from farquest.gateway.app import list_models
    out = list_models()["roles"]
    for role, card in out.items():
        assert "compliance_status" in card, f"角色 {role} 缺少 compliance_status"


def test_all_default_providers_registered():
    """每个默认角色的 provider 都必须在合规表里（否则该角色永远 403）。"""
    from farquest.gateway.roles import DEFAULT_MODEL_ROLES
    from farquest.gateway.compliance import PROVIDER_COMPLIANCE
    from farquest.models.registry import build_registry

    reg = build_registry()
    for role in DEFAULT_MODEL_ROLES:
        from farquest.gateway.roles import resolve_role
        key = resolve_role(role)
        provider = reg.get(key)["provider"]
        assert provider in PROVIDER_COMPLIANCE, f"角色 {role} 的 provider {provider} 未登记合规表"