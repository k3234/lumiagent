"""yuanheng/engines/openai_compat.py — OpenAI 兼容引擎（云端 / llama.cpp server / mistral.rs）

同一实现覆盖：
- 云端服务商（需要 key）
- 本地 C++/Rust 推理引擎（通常不需要 key）
额外解析 llama.cpp 返回的 timings，用于首 token 延迟与吞吐对比。
"""

from __future__ import annotations

import json
import time

import requests

from .base import Engine, EngineChunk, EngineResult

__version__ = "0.5.0"  # 2026-12-06：取消生成 / json_mode / 单次重试 / 能力声明对齐

# 只对临时性状态重试一次；退避节奏交给调用方，引擎不自己 sleep
RETRY_STATUS = frozenset({429, 500, 502, 503, 504})


class OpenAICompatEngine(Engine):
    name = "openai"

    def __init__(self, model, url, api_key="", timeout=60, post=None):
        self.model = model
        self.url = url
        self.api_key = api_key or ""
        self.timeout = timeout
        self._post = post or requests.post
        self._active = None       # 正在流式读取的响应；cancel 时关闭
        self._cancelled = False

    def _payload(self, messages, stream, options):
        """统一拼 payload：json_mode 翻译成 response_format，伪字段不传给服务端"""
        payload = {"model": self.model, "messages": messages, "stream": stream}
        opts = dict(options or {})
        if opts.pop("json_mode", False):
            payload["response_format"] = {"type": "json_object"}
        payload.update(opts)
        return payload

    def _headers(self):
        return {"Authorization": f"Bearer {self.api_key}"} if self.api_key else {}

    def generate(self, messages, options=None):
        payload = self._payload(messages, False, options)
        started = time.perf_counter()
        try:
            response = self._post(self.url, json=payload, headers=self._headers(),
                                  timeout=self.timeout)
            if response.status_code in RETRY_STATUS:
                response = self._post(self.url, json=payload, headers=self._headers(),
                                      timeout=self.timeout)
            wall = time.perf_counter() - started
            if response.status_code != 200:
                try:
                    detail = response.json().get("error", {}).get("message", "")
                except Exception:
                    detail = response.text[:100]
                return EngineResult(seconds=wall,
                                    error=f"错误：模型服务返回 {response.status_code}（{detail}）")
            data = response.json()
            usage = data.get("usage", {}) or {}
            timings = data.get("timings", {}) or {}
            tokens_in = int(usage.get("prompt_tokens", 0) or timings.get("prompt_n", 0) or 0)
            tokens_out = int(usage.get("completion_tokens", 0)
                             or timings.get("predicted_n", 0) or 0)
            predicted_ms = float(timings.get("predicted_ms", 0) or 0)
            first_ms = max(0.0, wall * 1000 - predicted_ms) if predicted_ms else 0.0
            text = (data.get("choices", [{}])[0].get("message", {}).get("content")
                    or "未获取到回答")
            return EngineResult(text=text, tokens_in=tokens_in, tokens_out=tokens_out,
                                seconds=wall, first_token_ms=first_ms)
        except requests.exceptions.Timeout:
            return EngineResult(error=f"错误：模型响应超时（{self.timeout} 秒内无响应，"
                                      f"可在 models.json 调整该模型的 timeout）")
        except requests.exceptions.ConnectionError:
            return EngineResult(error="错误：无法连接到模型服务（进程未启动或网络不通）")
        except json.JSONDecodeError:
            return EngineResult(error="错误：收到无效的响应数据")
        except Exception:
            return EngineResult(error="错误：请求处理时发生未知问题")

    @staticmethod
    def _cancelled_chunk(started, parts, first_ms):
        """取消后的收尾块：带上已收到的部分内容"""
        return EngineChunk(done=True, result=EngineResult(
            text="".join(parts), seconds=time.perf_counter() - started,
            first_token_ms=first_ms, error="错误：生成已取消"))

    def generate_stream(self, messages, options=None):
        """流式生成：OpenAI SSE，逐条 data: 解析 delta.content；[DONE] 结束

        云端流式默认不带用量：不声明 stream_options，多数厂商最后一帧没有 usage，
        内核 token 只能记 0。声明后最后一帧带 usage（此时 choices 为空），原解析已兼容。
        个别服务不认这个字段会回 400：去掉该字段重试一次，token 退回按 0 记，不中断流式。
        """
        payload = self._payload(messages, True, options)
        if self.api_key:
            payload["stream_options"] = {"include_usage": True}
        started = time.perf_counter()
        parts = []
        first_ms = 0.0
        usage = {}
        self._cancelled = False
        try:
            response = self._post(self.url, json=payload, headers=self._headers(),
                                  timeout=self.timeout, stream=True)
            if response.status_code == 400 and "stream_options" in payload:
                closer = getattr(response, "close", None)
                if callable(closer):
                    closer()
                payload.pop("stream_options", None)
                response = self._post(self.url, json=payload, headers=self._headers(),
                                      timeout=self.timeout, stream=True)
            with response as stream:
                self._active = stream
                if stream.status_code != 200:
                    yield EngineChunk(done=True, result=EngineResult(
                        seconds=time.perf_counter() - started,
                        error=f"错误：模型服务返回 {stream.status_code}（{stream.text[:100]}）"))
                    return
                for line in stream.iter_lines():
                    if self._cancelled:
                        yield self._cancelled_chunk(started, parts, first_ms)
                        return
                    if not line:
                        continue
                    text = line.decode("utf-8", "ignore") if isinstance(line, bytes) else line
                    if not text.startswith("data:"):
                        continue
                    chunk = text[5:].strip()
                    if chunk == "[DONE]":
                        break
                    data = json.loads(chunk)
                    if data.get("usage"):
                        usage = data["usage"]
                    choices = data.get("choices") or [{}]
                    delta_obj = choices[0].get("delta", {}) or {}
                    reasoning = (delta_obj.get("reasoning_content")
                                 or delta_obj.get("reasoning") or "")
                    if reasoning:
                        if not first_ms:
                            first_ms = (time.perf_counter() - started) * 1000
                        yield EngineChunk(thinking=reasoning)
                    delta = delta_obj.get("content") or ""
                    if delta:
                        # 首活动时间只记一次：思考块已先到则保留思考时间，不被正文覆盖
                        if not parts and not first_ms:
                            first_ms = (time.perf_counter() - started) * 1000
                        parts.append(delta)
                        yield EngineChunk(delta=delta)
            if self._cancelled:
                yield self._cancelled_chunk(started, parts, first_ms)
                return
            yield EngineChunk(done=True, result=EngineResult(
                text="".join(parts),
                tokens_in=int(usage.get("prompt_tokens", 0) or 0),
                tokens_out=int(usage.get("completion_tokens", 0) or 0),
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
                error="错误：无法连接到模型服务（进程未启动或网络不通）"))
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
        # tools 尚未接入解析，先按未实现声明；json_mode 已翻译成 response_format
        return {"stream": True, "tools": False, "json_mode": True}
