"""Farquest API 网关包：统一 OpenAI 兼容入口 + 角色化模型抽象。"""
from farquest.gateway.roles import resolve_role, role_registry

__all__ = ["resolve_role", "role_registry"]