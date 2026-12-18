# tests/test_engines.py — 引擎契约：协议解析、错误透传、工厂选择

import requests

from yuanheng.engines import build_engine
from yuanheng.engines.ollama import OllamaEngine
from yuanheng.engines.openai_compat import OpenAICompatEngine


class FakeResponse:
    def __init__(self, status=200, payload=None, text=""):
        self.status_code = status
        self._payload = payload or {}
        self.text = text

    def json(self):
        return self._payload


class FakeStreamResponse(FakeResponse):
    def __init__(self, lines, status=200, text=""):
        super().__init__(status=status, text=text)
        self._lines = lines

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def iter_lines(self):
        return iter(self._lines)


def test_factory_picks_engine_by_style():
    assert isinstance(build_engine("ollama", "m", "http://x/api/chat"), OllamaEngine)
    assert isinstance(build_engine("openai", "m", "http://x/v1/chat/completions"),
                      OpenAICompatEngine)


def test_llamacpp_timings_fill_usage():
    def fake_post(url, json=None, headers=None, timeout=None):
        return FakeResponse(payload={
            "choices": [{"message": {"content": "ok"}}],
            "timings": {"prompt_n": 9, "predicted_n": 7, "predicted_ms": 400},
        })

    engine = OpenAICompatEngine("m", "http://x", post=fake_post)
    result = engine.generate([{"role": "user", "content": "hi"}])

    assert (result.text, result.tokens_in, result.tokens_out) == ("ok", 9, 7)
    assert result.error == ""


def test_ollama_http_error_is_passed_through():
    def fake_post(url, json=None, timeout=None):
        return FakeResponse(status=500, payload={"error": "model not found"})

    engine = OllamaEngine("m", "http://x", post=fake_post)
    result = engine.generate([{"role": "user", "content": "hi"}])

    assert "Ollama 返回 500" in result.error
    assert "model not found" in result.error


def test_ollama_stream_collects_deltas_and_usage():
    lines = [
        b'{"message":{"content":"\xe4\xbd\xa0"},"done":false}',
        b'{"message":{"content":"\xe5\xa5\xbd"},"done":true,'
        b'"prompt_eval_count":5,"eval_count":2,"eval_duration":500000000}',
    ]

    def fake_post(url, json=None, timeout=None, stream=False):
        return FakeStreamResponse(lines)

    engine = OllamaEngine("m", "http://x", post=fake_post)
    chunks = list(engine.generate_stream([{"role": "user", "content": "hi"}]))

    assert [c.delta for c in chunks if c.delta] == ["你", "好"]
    result = chunks[-1].result
    assert (result.text, result.tokens_in, result.tokens_out) == ("你好", 5, 2)
    assert result.first_token_ms > 0


def test_openai_stream_parses_sse_and_usage():
    lines = [
        b'data: {"choices":[{"delta":{"content":"A"}}]}',
        b'data: {"choices":[{"delta":{"content":"B"}}]}',
        b'data: {"choices":[],"usage":{"prompt_tokens":4,"completion_tokens":2}}',
        b'data: [DONE]',
    ]

    def fake_post(url, json=None, headers=None, timeout=None, stream=False):
        return FakeStreamResponse(lines)

    engine = OpenAICompatEngine("m", "http://x", post=fake_post)
    chunks = list(engine.generate_stream([{"role": "user", "content": "hi"}]))

    assert [c.delta for c in chunks if c.delta] == ["A", "B"]
    result = chunks[-1].result
    assert (result.text, result.tokens_in, result.tokens_out) == ("AB", 4, 2)


def test_openai_stream_requests_usage_only_with_key():
    """云端流式要显式请求用量；本地无 key 不发该字段，避免本地引擎不认。"""
    sent = []

    def fake_post(url, json=None, headers=None, timeout=None, stream=False):
        sent.append(json)
        return FakeStreamResponse([b'data: [DONE]'])

    list(OpenAICompatEngine("m", "http://x", api_key="k",
                            post=fake_post).generate_stream([]))
    list(OpenAICompatEngine("m", "http://x", post=fake_post).generate_stream([]))

    assert sent[0]["stream_options"] == {"include_usage": True}
    assert "stream_options" not in sent[1]


def test_openai_stream_retries_without_stream_options_on_400():
    """服务端不认 stream_options 时去掉重试一次，流式照常，token 退回 0。"""
    sent = []
    lines = [
        b'data: {"choices":[{"delta":{"content":"ok"}}]}',
        b'data: [DONE]',
    ]

    def fake_post(url, json=None, headers=None, timeout=None, stream=False):
        sent.append(json)
        if "stream_options" in json:
            return FakeStreamResponse([], status=400, text="unknown field")
        return FakeStreamResponse(lines)

    chunks = list(OpenAICompatEngine("m", "http://x", api_key="k",
                                     post=fake_post).generate_stream([]))

    assert len(sent) == 2
    assert "stream_options" not in sent[1]
    assert chunks[-1].result.text == "ok"
    assert chunks[-1].result.error == ""


def test_timeout_is_classified_not_unknown():
    """超时单列一类（不落到“未知问题”），并提示可调 timeout。"""
    def fake_post(url, json=None, timeout=None):
        raise requests.exceptions.ReadTimeout()

    engine = OllamaEngine("m", "http://x", timeout=5, post=fake_post)
    result = engine.generate([{"role": "user", "content": "hi"}])

    assert "超时" in result.error
    assert "5" in result.error


def test_openai_stream_timeout_is_classified():
    def fake_post(url, json=None, headers=None, timeout=None, stream=False):
        raise requests.exceptions.ReadTimeout()

    engine = OpenAICompatEngine("m", "http://x", timeout=7, post=fake_post)
    chunks = list(engine.generate_stream([{"role": "user", "content": "hi"}]))

    assert chunks[-1].result.error.startswith("错误：模型响应超时")
    assert "7" in chunks[-1].result.error


def test_ollama_stream_keeps_thinking_out_of_answer():
    """R1 类模型先出 message.thinking：只作为思考块，不混进答案正文。"""
    lines = [
        b'{"message":{"thinking":"let me think"},"done":false}',
        b'{"message":{"content":"Hi."},"done":true,'
        b'"prompt_eval_count":3,"eval_count":1}',
    ]

    def fake_post(url, json=None, timeout=None, stream=False):
        return FakeStreamResponse(lines)

    engine = OllamaEngine("m", "http://x", post=fake_post)
    chunks = list(engine.generate_stream([{"role": "user", "content": "hi"}]))

    assert [c.thinking for c in chunks if c.thinking] == ["let me think"]
    assert [c.delta for c in chunks if c.delta] == ["Hi."]
    assert chunks[-1].result.text == "Hi."
    assert chunks[-1].result.first_token_ms > 0  # 首活动时间按思考首块算


def test_openai_stream_parses_reasoning_content():
    """OpenAI 兼容引擎的思考字段同样单独产出，不进入答案。"""
    lines = [
        b'data: {"choices":[{"delta":{"reasoning_content":"step 1"}}]}',
        b'data: {"choices":[{"delta":{"content":"ok"}}]}',
        b'data: [DONE]',
    ]

    def fake_post(url, json=None, headers=None, timeout=None, stream=False):
        return FakeStreamResponse(lines)

    engine = OpenAICompatEngine("m", "http://x", post=fake_post)
    chunks = list(engine.generate_stream([{"role": "user", "content": "hi"}]))

    assert [c.thinking for c in chunks if c.thinking] == ["step 1"]
    assert chunks[-1].result.text == "ok"


def test_openai_stream_cancel_returns_partial():
    """取消要能中途停下，并把已收到的正文作为部分结果返回。"""
    lines = [
        b'data: {"choices":[{"delta":{"content":"A"}}]}',
        b'data: {"choices":[{"delta":{"content":"B"}}]}',
        b'data: [DONE]',
    ]

    def fake_post(url, json=None, headers=None, timeout=None, stream=False):
        return FakeStreamResponse(lines)

    engine = OpenAICompatEngine("m", "http://x", post=fake_post)
    stream = engine.generate_stream([{"role": "user", "content": "hi"}])
    assert next(stream).delta == "A"

    assert engine.cancel() is True
    rest = list(stream)

    assert rest[-1].result.error == "错误：生成已取消"
    assert rest[-1].result.text == "A"


def test_generate_retries_once_on_503():
    """临时性 503 只重试一次，第二次成功就算成功。"""
    calls = []

    def fake_post(url, json=None, headers=None, timeout=None):
        calls.append(1)
        if len(calls) == 1:
            return FakeResponse(status=503, payload={"error": {"message": "busy"}})
        return FakeResponse(payload={"choices": [{"message": {"content": "ok"}}]})

    engine = OpenAICompatEngine("m", "http://x", post=fake_post)
    result = engine.generate([{"role": "user", "content": "hi"}])

    assert len(calls) == 2
    assert (result.text, result.error) == ("ok", "")


def test_json_mode_maps_to_response_format():
    """json_mode 是内核伪字段，要翻译成 response_format，不能原样发给服务端。"""
    sent = {}

    def fake_post(url, json=None, headers=None, timeout=None):
        sent.update(json)
        return FakeResponse(payload={"choices": [{"message": {"content": "{}"}}]})

    engine = OpenAICompatEngine("m", "http://x", post=fake_post)
    engine.generate([], options={"json_mode": True, "temperature": 0})

    assert sent["response_format"] == {"type": "json_object"}
    assert sent["temperature"] == 0
    assert "json_mode" not in sent


def test_ollama_json_mode_maps_to_format():
    """Ollama 的 json_mode 对应 format=json，且不落进 options。"""
    sent = {}

    def fake_post(url, json=None, timeout=None):
        sent.update(json)
        return FakeResponse(payload={"message": {"content": "{}"}})

    engine = OllamaEngine("m", "http://x", post=fake_post)
    engine.generate([], options={"json_mode": True})

    assert sent["format"] == "json"
    assert "json_mode" not in sent.get("options", {})
