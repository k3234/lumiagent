"""yuanheng/engines/base.py — 内核只依赖这一层

内核（Commons）不认识模型配置、价格或厂商，只认识 Engine：
    generate(messages, options) -> EngineResult
    capabilities() -> {stream, tools, json_mode}
    close()

换引擎 = 换实现，不改内核。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

__version__ = "0.4.0"  # 2026-12-06：契约补 cancel（取消生成），与 capabilities 承诺对齐


@dataclass
class EngineResult:
    """一次生成的结果；错误走 error 字段，不抛异常打断内核"""
    text: str = ""
    tokens_in: int = 0
    tokens_out: int = 0
    seconds: float = 0.0
    first_token_ms: float = 0.0
    error: str = ""


@dataclass
class EngineChunk:
    """流式块：delta 给界面立刻显示；最后一块的 result 带完整用量"""
    delta: str = ""
    thinking: str = ""
    done: bool = False
    result: Optional[EngineResult] = None


class Engine:
    """引擎接口：所有实现只保证这一个方法签名"""

    name = "base"

    def generate(self, messages, options=None):
        raise NotImplementedError

    def generate_stream(self, messages, options=None):
        """默认退化为一次性生成，保证旧引擎也能被流式调用方使用"""
        result = self.generate(messages, options)
        if result.error:
            yield EngineChunk(done=True, result=result)
            return
        yield EngineChunk(delta=result.text, done=True, result=result)

    def capabilities(self):
        return {"stream": False, "tools": False, "json_mode": False}

    def cancel(self):
        """请求取消当前生成：实现方应让流式循环尽快返回已得内容。默认无操作"""
        return False

    def close(self):
        """释放连接/子进程；默认无操作"""
