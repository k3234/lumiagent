#!/usr/bin/env python3
"""ModelAdapter — OpenAI 兼容模型调用抽象层（SPRC 阶段1 静态流水线 + 角色化）

铁律：
- 无厂商 SDK 直连：统一走 httpx 发 OpenAI 兼容 /chat/completions。
- 密钥不落盘：API Key 一律从 auth_ref 指定的环境变量读取，缺失则明确报错。
- 不修改业务代码换模型：由 gateway/roles.py 的角色表决定调哪个 registry 卡。

用法：
  1. 取角色卡：adapter = ModelAdapter.for_role("FAST_MODEL")
  2. dry_run=True 只构造请求不真发（demo/测试，绝不联网）。
  3. 真实调用需在环境变量里配好对应 auth_ref 的 Key + 网络可达（云端）。
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

import httpx

from farquest.gateway.roles import resolve_role
from farquest.models.registry import build_registry

DEFAULT_TIMEOUT_S = 60.0


class ModelConfigError(RuntimeError):
    """模型卡缺失 auth_ref / base_url 不可用等配置错误。"""


class ModelAdapter:
    """针对单个模型卡(local 或云端)的 OpenAI 兼容调用适配器。"""

    def __init__(self, card: Dict[str, Any], *, dry_run: bool = False, timeout: float = DEFAULT_TIMEOUT_S):
        self.card = card
        self.key = card.get("key")
        self.dry_run = dry_run
        self.timeout = timeout
        self.auth_ref = card.get("auth_ref")
        self.base_url = card.get("base_url") or "local"
        self.api_model = card.get("api_model")
        self.privacy_class = card.get("privacy_class", "local")
        # 局域网 Ollama 无需密钥：显式声明才跳过 Authorization，避免"忘了配 Key"被静默放行
        self.no_auth = bool(card.get("no_auth", False))

    # ---- 工厂 ----
    @classmethod
    def for_role(cls, role: str, *, dry_run: bool = False) -> "ModelAdapter":
        card = build_registry().get(resolve_role(role))
        if card is None:
            raise ValueError(f"角色 {role} 映射的模型未注册")
        return cls(dict(card, key=resolve_role(role)), dry_run=dry_run)

    @classmethod
    def for_key(cls, model_key: str, *, dry_run: bool = False) -> "ModelAdapter":
        """直接按 registry 的模型 key 构造（OpenAI model 参数的等价物）。"""
        card = build_registry().get(model_key)
        if card is None:
            raise KeyError(f"no such model in registry: {model_key}")
        return cls(dict(card, key=model_key), dry_run=dry_run)

    @classmethod
    def for_lan_model(cls, name: Optional[str] = None, *, dry_run: bool = False,
                      config_path: Optional[Union[str, Path]] = None) -> "ModelAdapter":
        """从仓库根 models.json 构造局域网 Ollama 适配器（走 /v1 OpenAI 兼容端点）。

        内网地址绝不进源码/注册表：models.json 被 .gitignore 排除，这里只运行时读取，
        缺失即明确报错，不静默回退云端（否则私密数据会误出境）。
        api_url 形如 http://host:11434/api/generate → 取 origin 拼 /v1。
        """
        path = Path(config_path or Path(__file__).resolve().parents[2] / "models.json")
        if not path.exists():
            raise ModelConfigError(f"缺少本地模型配置 {path}（含内网地址，不入 git）")
        cfg = json.loads(path.read_text(encoding="utf-8"))
        target = name or cfg.get("default_model")
        card = next((m for m in cfg.get("models", []) if m.get("name") == target), None)
        if card is None:
            raise KeyError(f"models.json 中无模型 {target!r}")
        url = card.get("api_url") or card.get("base_url") or ""
        if not url:
            raise ModelConfigError(f"模型 {target!r} 未配置 api_url")
        root = url.split("/api/")[0].rstrip("/")
        card_out = {
            "name": target, "key": target, "api_model": target,
            "base_url": root if root.endswith("/v1") else f"{root}/v1",
            "auth_ref": None, "no_auth": True,
            "privacy_class": "local",  # 局域网内闭环，不出公网
        }
        return cls(card_out, dry_run=dry_run)

    @staticmethod
    def _api_key(auth_ref: Optional[str]) -> str:
        if not auth_ref:
            raise ModelConfigError("该模型卡无 auth_ref（应为本地模型），不可发网络请求。")
        key = os.environ.get(auth_ref)
        if not key:
            raise ModelConfigError(
                f"环境变量 {auth_ref} 未配置。请先 export {auth_ref}=<你的 key>，"
                f"不要在任何代码/仓库/配置里写明文凭据。"
            )
        return key

    # ---- 主入口（OpenAI 兼容）----
    def chat(
        self,
        messages: List[Dict[str, str]],
        *,
        max_tokens: int = 1024,
        temperature: float = 0.2,
        **extra: Any,
    ) -> Dict[str, Any]:
        """发送一条 OpenAI 风格对话请求。dry_run=True 时只回构造的 payload，不联网。"""
        if self.base_url == "local" or self.base_url is None:
            if not self.dry_run:
                raise ModelConfigError(f"模型 '{self.key or self.card.get('name')}' 是 local，仅能在本地推理，无网络 endpoint。")
            # dry_run 下本地仍返回请求帧，方便 demo 角色映射
            return self._frame(messages, max_tokens, temperature, extra, sent_to="local")

        body: Dict[str, Any] = {
            "model": self.api_model,
            "messages": messages,
            "max_tokens": max_tokens,
            "temperature": temperature,
            # 厂商差异（如 DeepSeek 官方默认思考模式，直答须 thinking disabled）
            # 集中在 registry 卡 extra_body；调用方显式传参优先，可覆盖。
            **self.card.get("extra_body", {}),
            **extra,
        }
        if self.dry_run:
            return self._frame(messages, max_tokens, temperature, extra, sent_to=self.base_url, body=body)

        headers = {"Content-Type": "application/json"}
        if not self.no_auth:
            headers["Authorization"] = f"Bearer {self._api_key(self.auth_ref)}"
        url = f"{self.base_url.rstrip('/')}/chat/completions"
        with httpx.Client(timeout=self.timeout) as client:
            resp = client.post(url, json=body, headers=headers)
            resp.raise_for_status()
            return resp.json()

    @staticmethod
    def extract_usage(resp: Dict[str, Any]) -> tuple:
        """OpenAI 兼容响应 → (prompt_tokens, completion_tokens) 实收真值。

        dry_run 帧 / 兼容端点未回 usage 块 → (0, 0)：缺数据不算调用失败，
        但成本会少记——调用方（trace 层）据 (0, 0) 可识别"实收缺口"。
        """
        try:
            usage = resp["usage"]
            return int(usage["prompt_tokens"]), int(usage["completion_tokens"])
        except (KeyError, TypeError, ValueError):
            return (0, 0)

    def _frame(self, messages, max_tokens, temperature, extra, *, sent_to: str, body: Optional[Dict] = None):
        """构造 dry-run 请求帧（含验证明细，不含真实请求结果）。"""
        return {
            "dry_run": True,
            "role_key": self.key,
            "api_model": self.api_model,
            "sent_to": sent_to,
            "privacy_class": self.privacy_class,
            "auth_ref": self.auth_ref,  # 只暴露环境变量名，绝不暴露 Key
            "payload": body or {
                "model": self.api_model,
                "messages": messages,
                "max_tokens": max_tokens,
                "temperature": temperature,
                **extra,
            },
        }

    def __repr__(self) -> str:
        return f"ModelAdapter(key={self.key!r}, base_url={self.base_url!r}, dry_run={self.dry_run})"