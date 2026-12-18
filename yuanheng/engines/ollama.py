"""yuanheng/engines/ollama.py — Ollama 协议引擎

只负责：拼 payload、发请求、解析 message/用量/耗时；不做模型选择与配置管理。
"""

from __future__ import annotations

import json
import time

import requests

from .base import Engine, EngineChunk, EngineResult

__version__ = "0.5.0"  # 2026-12-06：取消生成 / json_mode / 单次重试 / 能力声明对齐

# 只对临时性状态重试一次；退避节奏交给调用方，引擎不自己 sleep
RETRY_STATUS = frozenset({429, 500, 502, 503, 504})


class OllamaEngine(Engine):
    name = "ollama"

    def __init__(self, model, url, options=None, keep_alive=None, timeout=60, post=None):
        self.model = model
        self.url = url
        self.options = dict(options or {})
        self.keep_alive = keep_alive
        self.timeout = timeout
        self._post = post or requests.post
        self._active = None       # 正在流式读取的响应；cancel 时关闭
        self._cancelled = False

    def _payload(self, messages, stream, options):
        """统一拼 payload：json_mode 翻译成 format=json，伪字段不传给服务端"""
        merged = dict(self.options)
        merged.update(options or {})
        json_mode = bool(merged.pop("json_mode", False))
        payload = {"model": self.model, "messages": messages, "stream": stream}
        if merged:
            payload["options"] = merged
        if json_mode:
            payload["format"] = "json"
        if self.keep_alive is not None:
            payload["keep_alive"] = self.keep_alive
        return payload

    def generate(self, messages, options=None):
        payload = self._payload(messages, False, options)
        started = time.perf_counter()
        try:
            response = self._post(self.url, json=payload, timeout=self.timeout)
            if response.status_code in RETRY_STATUS:
                response = self._post(self.url, json=payload, timeout=self.timeout)
            wall = time.perf_counter() - started
            if response.status_code != 200:
                try:
                    detail = response.json().get("error", "")
                except Exception:
                    detail = response.text[:100]
                return EngineResult(seconds=wall,
                                    error=f"错误：Ollama 返回 {response.status_code}（{detail}）")
            data = response.json()
            eval_ns = int(data.get("eval_duration", 0) or 0)
            # 首 token 延迟 ≈ 总时长 - 纯生成时长；拿不到就留 0，不编造
            first_ms = max(0.0, wall * 1000 - eval_ns / 1e6) if eval_ns else 0.0
            return EngineResult(
                text=data.get("message", {}).get("content", "未获取到回答"),
                tokens_in=int(data.get("prompt_eval_count", 0) or 0),
                tokens_out=int(data.get("eval_count", 0) or 0),
                seconds=wall, first_token_ms=first_ms)
        except requests.exceptions.Timeout:
            return EngineResult(error=f"错误：模型响应超时（{self.timeout} 秒内无响应，"
                                      f"可在 models.json 调整该模型的 timeout）")
        except requests.exceptions.ConnectionError:
            return EngineResult(error="错误：无法连接到模型服务（本地 Ollama 未启动或网络不通）")
        except json.JSONDecodeError:
            return EngineResult(error="错误：收到无效的响应数据")
        except Exception:
            return EngineResult(error="错误：请求处理时发生未知问题")

    @staticmethod
    def _cancelled_chunk(started, parts, first_ms):
        """取消后的收尾块：带上已收到的部分内容，不算错误之外的额外惩罚"""
        return EngineChunk(done=True, result=EngineResult(
            text="".join(parts), seconds=time.perf_counter() - started,
            first_token_ms=first_ms, error="错误：生成已取消"))

    def generate_stream(self, messages, options=None):
        """流式生成：Ollama 每行一个 JSON（NDJSON），逐行取 message.content"""
        payload = self._payload(messages, True, options)
        started = time.perf_counter()
        parts = []
        first_ms = 0.0
        final = {}
        self._cancelled = False
        try:
            with self._post(self.url, json=payload, timeout=self.timeout,
                             stream=True) as response:
                self._active = response
                if response.status_code != 200:
                    detail = response.text[:100]
                    yield EngineChunk(done=True, result=EngineResult(
                        seconds=time.perf_counter() - started,
                        error=f"错误：Ollama 返回 {response.status_code}（{detail}）"))
                    return
                for line in response.iter_lines():
                    if self._cancelled:
                        yield self._cancelled_chunk(started, parts, first_ms)
                        return
                    if not line:
                        continue
                    data = json.loads(line)
                    if data.get("error"):
                        yield EngineChunk(done=True, result=EngineResult(
                            seconds=time.perf_counter() - started,
                            error=f"错误：Ollama 返回（{data['error']}）"))
                        return
                    piece = data.get("message", {}).get("content", "")
                    thinking = data.get("message", {}).get("thinking", "")
                    if thinking:
                        if not first_ms:
                            first_ms = (time.perf_counter() - started) * 1000
                        yield EngineChunk(thinking=thinking)
                    if piece:
                        # 首活动时间只记一次：思考块已先到则保留思考时间，不被正文覆盖
                        if not parts and not first_ms:
                            first_ms = (time.perf_counter() - started) * 1000
                        parts.append(piece)
                        yield EngineChunk(delta=piece)
                    if data.get("done"):
                        final = data
            if self._cancelled:
                yield self._cancelled_chunk(started, parts, first_ms)
                return
            eval_ns = int(final.get("eval_duration", 0) or 0)
            yield EngineChunk(done=True, result=EngineResult(
                text="".join(parts),
                tokens_in=int(final.get("prompt_eval_count", 0) or 0),
                tokens_out=int(final.get("eval_count", 0) or 0),
                seconds=time.perf_counter() - started,
                first_token_ms=first_ms))
        except requests.exceptions.Timeout:
            yield EngineChunk(done=True, result=EngineResult(
                error=f"错误：模型响应超时（{self.timeout} 秒内无响应，"
                      f"可在 models.json 调整该模型的 timeout）"))
        except requests.exceptions.ConnectionError:
            if self._cancelled:
                yield self._cancelled_chunk(started, parts, first_ms)
                return
            yield EngineChunk(done=True, result=EngineResult(
                error="错误：无法连接到模型服务（本地 Ollama 未启动或网络不通）"))
        except json.JSONDecodeError:
            yield EngineChunk(done=True, result=EngineResult(error="错误：收到无效的响应数据"))
        except Exception:
            if self._cancelled:
                yield self._cancelled_chunk(started, parts, first_ms)
                return
            yield EngineChunk(done=True, result=EngineResult(error="错误：请求处理时发生未知问题"))
        finally:
            self._active = None

    def cancel(self):
        """请求取消：关闭活动连接，流式循环把已收内容作为部分结果返回"""
        self._cancelled = True
        active, self._active = self._active, None
        if active is None:
            return False
        try:
            active.close()
        except Exception:
            pass
        return True

    def close(self):
        self.cancel()

    def capabilities(self):
        return {"stream": True, "tools": False, "json_mode": True}
