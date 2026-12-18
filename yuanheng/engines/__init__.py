"""yuanheng/engines/__init__.py — 引擎工厂

内核只调 build_engine()，不直接碰 requests / 协议细节。
"""

from .base import Engine, EngineResult
from .ollama import OllamaEngine
from .openai_compat import OpenAICompatEngine

__version__ = "0.1.0"


def build_engine(style="ollama", model="", url="", options=None, keep_alive=None,
                 api_key="", timeout=60, post=None):
    """按协议名造引擎；style 不合法时按 ollama 处理（保守）"""
    if style == "openai":
        return OpenAICompatEngine(model, url, api_key=api_key, timeout=timeout, post=post)
    return OllamaEngine(model, url, options=options, keep_alive=keep_alive,
                        timeout=timeout, post=post)
