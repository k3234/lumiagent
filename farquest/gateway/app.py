#!/usr/bin/env python3
"""Farquest 统一 API 网关（FastAPI 骨架 · OpenAI 兼容）

SPRC 阶段1：单路确定性静态流水线的模型无关入口。
- 端点：
    GET  /health                存活探针
    GET  /v1/models             列出可用角色与当前映射模型
    POST /v1/chat/completions   OpenAI 兼容对话（角色化路由）
- 鉴权：GATEWAY_API_KEY 环境变量。未设置时不强制（本地 demo）；设置后请求头必须
  Authorization: Bearer <key>。
- 角色路由：请求可选带 vendor/model，也可用 X-Farquest-Role 头指定角色
  （FAST/MAIN/STRONG/POLICY），一切由配置角色表决定，业务代码零改动换模型。

运行（需先安装 uvicorn，当前环境未装，仅导出 app 供测试/上线）：
    uvicorn farquest.gateway.app:app --host 127.0.0.1 --port 8000
"""
from __future__ import annotations

import os
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel, Field

from farquest.gateway.compliance import PROVIDER_COMPLIANCE, build_gate
from farquest.gateway.roles import role_registry
from farquest.models.adapter import ModelAdapter

app = FastAPI(title="Farquest API Gateway", version="0.1.0")

# Compliance/Policy Gate（SPRC Task 2）：出网前统一过闸。
# 未登记模型 100% 拒接；数据驻留不满足(敏感类别超 provider 上限)出域前拦截留审计。
_gate = build_gate()


class ChatMessage(BaseModel):
    role: str = Field(..., description="user / assistant / system")
    content: str


class ChatRequest(BaseModel):
    model: Optional[str] = None  # 可选：直接指定 registry key
    messages: List[ChatMessage]
    max_tokens: int = Field(1024, ge=1, le=32768)
    temperature: float = Field(0.2, ge=0.0, le=2.0)


def _require_auth(authorization: Optional[str]) -> None:
    """对比 GATEWAY_API_KEY（环境变量）。为空则跳过（本地 demo），否则强制校验。"""
    expected = os.environ.get("GATEWAY_API_KEY")
    if not expected:
        return  # 未配置密钥：本地演示模式
    if authorization != f"Bearer {expected}":
        raise HTTPException(status_code=401, detail="Invalid or missing API key")


@app.get("/health")
def health() -> Dict[str, str]:
    return {"status": "ok"}


@app.get("/v1/models")
def list_models() -> Dict[str, Any]:
    reg = role_registry()
    return {
        "roles": {
            role: {"model_key": card["key"], "api_model": card.get("api_model"),
                   "provider": card.get("provider"), "privacy_class": card.get("privacy_class"),
                   "compliance_status": PROVIDER_COMPLIANCE.get(card.get("provider"), {}).get("compliance_status")}
            for role, card in reg.items()
        }
    }


@app.post("/v1/chat/completions")
def chat(req: ChatRequest,
         authorization: Optional[str] = Header(default=None),
         x_farquest_role: Optional[str] = Header(default=None),
         x_farquest_data_class: Optional[str] = Header(default=None)) -> Dict[str, Any]:
    _require_auth(authorization)

    # 角色/模型选择：请求 model 参数(registry key) > X-Farquest-Role 头 > 默认 FAST_MODEL
    dry_run = os.environ.get("FARQUEST_DRY_RUN") == "1"
    if req.model:
        try:
            adapter = ModelAdapter.for_key(req.model, dry_run=dry_run)
        except KeyError as e:
            raise HTTPException(status_code=400, detail=str(e))
    else:
        role = (x_farquest_role or "FAST_MODEL").upper()
        try:
            adapter = ModelAdapter.for_role(role, dry_run=dry_run)
        except (KeyError, ValueError) as e:
            raise HTTPException(status_code=400, detail=str(e))

    # ---- Compliance/Policy Gate（Task 2）：未登记拒接 / 出域拦截 ----
    data_class = (x_farquest_data_class or "public").lower()
    model_key = adapter.key or (req.model or x_farquest_role or "FAST_MODEL")
    verdict = _gate.evaluate(model_key, data_class)
    if not verdict.allowed:
        _gate.audit(model_key, data_class, verdict, extra={"trigger": "gateway/chat"})
        raise HTTPException(status_code=403, detail=verdict.reason)

    messages = [{"role": m.role, "content": m.content} for m in req.messages]
    result = adapter.chat(messages, max_tokens=req.max_tokens, temperature=req.temperature)

    # dry-run 帧直接返回（含路由明细，不发真请求，演示模型无关）
    if result.get("dry_run"):
        return result
    # 真实 OpenAI 响应原样透传
    return result