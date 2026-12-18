# tests/test_core_engine_style.py — 本地引擎协议：Ollama 与 OpenAI 兼容（Rust/C++ 引擎）

from yuanheng.core import YuanHengAgent


class FakeResponse:
    def __init__(self, payload):
        self.status_code = 200
        self._payload = payload

    def json(self):
        return self._payload


class FakeConfig:
    def __init__(self, info):
        self.info = info

    def get_model_info(self, _name):
        return self.info

    def resolve_api_key(self, _info):
        return ""


def _agent(style, info):
    agent = YuanHengAgent.__new__(YuanHengAgent)
    agent.model = "local-engine"
    agent.api_type = "local"
    agent.api_style = style
    agent.api_url = "http://127.0.0.1:11434/api/generate"
    agent.chat_url = ("http://127.0.0.1:8080/v1/chat/completions"
                      if style == "openai" else "http://127.0.0.1:11434/api/chat")
    agent.config = FakeConfig(info)
    agent.last_usage = {}
    agent.metrics = {}
    agent.call_count = 0
    agent._save_metrics = lambda: None  # 单元测试不落盘
    return agent


def test_ollama_payload_passes_tuning_fields(monkeypatch):
    captured = {}

    def fake_post(url, json=None, headers=None, timeout=None):
        captured.update({"url": url, "json": json, "headers": headers, "timeout": timeout})
        return FakeResponse({"message": {"content": "ok"},
                             "prompt_eval_count": 11, "eval_count": 7})

    monkeypatch.setattr("requests.post", fake_post)
    agent = _agent("ollama", {"options": {"num_thread": 4}, "keep_alive": "10m",
                              "timeout": 12})
    answer, err = agent._call_chat_raw([{"role": "user", "content": "hi"}])

    assert (answer, err) == ("ok", None)
    assert captured["url"].endswith("/api/chat")
    assert captured["json"]["options"] == {"num_thread": 4}
    assert captured["json"]["keep_alive"] == "10m"
    assert captured["timeout"] == 12  # 模型条目的 timeout 透传给引擎
    assert agent.last_usage == {"prompt": 11, "completion": 7}


def test_local_openai_style_uses_full_url_without_key(monkeypatch):
    captured = {}

    def fake_post(url, json=None, headers=None, timeout=None):
        captured.update({"url": url, "json": json, "headers": headers})
        return FakeResponse({"choices": [{"message": {"content": "ok"}}],
                             "usage": {"prompt_tokens": 5, "completion_tokens": 3}})

    monkeypatch.setattr("requests.post", fake_post)
    agent = _agent("openai", {"options": {"num_thread": 4}, "keep_alive": "10m"})
    answer, err = agent._call_chat_raw([{"role": "user", "content": "hi"}])

    assert (answer, err) == ("ok", None)
    assert captured["url"].endswith("/v1/chat/completions")
    assert captured["headers"] == {}  # 本地引擎不带鉴权
    # OpenAI 兼容引擎不注入 Ollama 专用字段
    assert "options" not in captured["json"] and "keep_alive" not in captured["json"]
    assert agent.last_usage == {"prompt": 5, "completion": 3}


def test_core_stream_sets_error_without_raising(monkeypatch):
    def fake_post(url, json=None, headers=None, timeout=None, stream=False):
        class Response:
            status_code = 200

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def iter_lines(self):
                return iter([b'data: {"choices":[{"delta":{"content":"ok"}}]}',
                             b'data: {"choices":[],"usage":{"prompt_tokens":2,'
                             b'"completion_tokens":1}}',
                             b'data: [DONE]'])

        return Response()

    monkeypatch.setattr("requests.post", fake_post)
    agent = _agent("openai", {})
    text = "".join(agent._call_chat_stream([{"role": "user", "content": "hi"}]))

    assert text == "ok"
    assert agent.last_stream_error is None
    assert agent.last_usage == {"prompt": 2, "completion": 1}


def test_may_think_by_model_name_and_config():
    """推理模型按名字识别；配置 thinking=true 也认；普通模型不误标。"""
    agent = _agent("ollama", {})
    agent.model = "deepseek-r1:1.5b"
    assert agent._may_think() is True
    agent.model = "qwen2.5:7b"
    assert agent._may_think() is False
    agent.model = "any-model"
    agent.config = FakeConfig({"thinking": True})
    assert agent._may_think() is True


def test_core_stream_marks_thinking_seen(monkeypatch):
    """思考块只置 thinking_seen，不进入答案文本。"""
    def fake_post(url, json=None, headers=None, timeout=None, stream=False):
        class Response:
            status_code = 200

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def iter_lines(self):
                return iter([b'data: {"choices":[{"delta":{"reasoning_content":"think"}}]}',
                             b'data: {"choices":[{"delta":{"content":"ok"}}]}',
                             b'data: [DONE]'])

        return Response()

    monkeypatch.setattr("requests.post", fake_post)
    agent = _agent("openai", {})
    text = "".join(agent._call_chat_stream([{"role": "user", "content": "hi"}]))

    assert text == "ok"
    assert agent.thinking_seen is True
    # 流式调用也要计入承诺式预算与失败率账本
    assert agent.call_count == 1
    assert agent.metrics["local-engine"]["calls"] == 1
    assert agent.metrics["local-engine"]["fails"] == 0


class FakeConfigMulti:
    def __init__(self, infos):
        self.infos = infos

    def get_model_info(self, name):
        return self.infos.get(name)

    def resolve_api_key(self, _info):
        return ""


def test_chat_stream_switches_model_and_restores(monkeypatch):
    """编排逐步流式：临时切到指定模型，结束后恢复用户当前选择。"""
    captured = {}

    def fake_post(url, json=None, headers=None, timeout=None, stream=False):
        captured["model"] = json.get("model")
        captured["url"] = url

        class Response:
            status_code = 200

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def iter_lines(self):
                return iter([b'data: {"choices":[{"delta":{"content":"ok"}}]}',
                             b'data: [DONE]'])

        return Response()

    monkeypatch.setattr("requests.post", fake_post)
    agent = YuanHengAgent.__new__(YuanHengAgent)
    agent.model = "model-a"
    agent.api_type = "local"
    agent.api_style = "ollama"
    agent.api_url = "http://127.0.0.1:11434/api/generate"
    agent.chat_url = "http://127.0.0.1:11434/api/chat"
    agent.base_url = "http://127.0.0.1:11434"
    agent.config = FakeConfigMulti({
        "model-a": {"name": "model-a", "type": "local",
                    "api_url": "http://127.0.0.1:11434/api/generate"},
        "model-b": {"name": "model-b", "type": "local", "api_style": "openai",
                    "api_url": "http://127.0.0.1:8080/v1/chat/completions"},
    })
    agent.metrics = {}
    agent.call_count = 0
    agent._save_metrics = lambda: None

    text = "".join(agent.chat_stream([{"role": "user", "content": "hi"}], "model-b"))

    assert text == "ok"
    assert captured["model"] == "model-b"
    assert captured["url"] == "http://127.0.0.1:8080/v1/chat/completions"
    # 调用结束恢复用户当前选择
    assert agent.model == "model-a"
    assert agent.chat_url == "http://127.0.0.1:11434/api/chat"


def test_status_exposes_last_release():
    """状态快照要能看到上次内存归还结果（否则用户不知道释放没释放）。"""
    agent = YuanHengAgent.__new__(YuanHengAgent)
    agent.model = "m"
    agent.auto_route = True
    agent.device_mode = "标准"
    agent.history = []
    agent.summary = ""
    agent.pending_pool = []
    agent.facts = {}
    agent._loaded_cache = {"at": 0.0, "names": []}
    agent.last_release = (True, "Windows", "EmptyWorkingSet")

    status = agent.get_status()

    assert status["last_release"] == (True, "Windows", "EmptyWorkingSet")


def test_retry_with_fallback_restores_primary_on_failure():
    """备选也失败时必须切回原模型，不能把会话停在失效模型上。"""
    agent = YuanHengAgent.__new__(YuanHengAgent)
    agent.model = "primary"
    agent.last_routing = {"fallback_model": "backup"}
    switched = []

    class Cfg:
        current_model = "primary"

        def switch_model(self, name):
            switched.append(name)
            self.current_model = name
            return True, "ok"

    agent.config = Cfg()
    agent.update_api_url = lambda: None
    agent._call_chat = lambda messages: (None, "boom")

    assert agent._retry_with_fallback([]) == (None, None)
    assert agent.model == "primary"
    assert switched == ["backup", "primary"]


def test_process_stream_resets_length_before_run():
    """流式失败不能让休眠沿用上一轮的回答长度。"""
    agent = _agent("ollama", {})
    agent.last_response_length = 99
    agent.last_guard = {}
    agent._guard_precheck = lambda *a, **k: "public"
    agent._build_messages = lambda text: []
    agent._may_think = lambda: False

    def failing_stream(_messages):
        agent.last_stream_error = "boom"
        return iter(())

    agent._call_chat_stream = failing_stream
    agent._retry_with_fallback = lambda messages: (None, None)

    chunks = list(agent.process_stream("hi"))

    assert "boom" in "".join(chunks)
    assert agent.last_response_length == 0


from yuanheng.engines.base import EngineChunk, EngineResult


class FakeEngine:
    """测试用引擎：记录 cancel/close 次数，流式给一段内容"""

    def __init__(self):
        self.closed = 0
        self.cancelled = 0

    def generate(self, messages, options=None):
        return EngineResult(text="ok", tokens_in=1, tokens_out=2)

    def generate_stream(self, messages, options=None):
        yield EngineChunk(delta="ok")
        yield EngineChunk(done=True, result=EngineResult(text="ok", tokens_in=1, tokens_out=2))

    def cancel(self):
        self.cancelled += 1
        return True

    def close(self):
        self.closed += 1


def test_stream_closes_engine_after_run(monkeypatch):
    """正常结束要 close 活动引擎并清空引用，调用照常计成功。"""
    engine = FakeEngine()
    monkeypatch.setattr("yuanheng.core.build_engine", lambda *a, **k: engine)
    agent = _agent("ollama", {})

    text = "".join(agent._call_chat_stream([{"role": "user", "content": "hi"}]))

    assert text == "ok"
    assert engine.closed == 1
    assert agent._active_engine is None
    assert agent.metrics["local-engine"]["calls"] == 1


def test_cancel_current_notifies_active_engine():
    """有活动引擎时通知其 cancel，并置取消标记；无活动引擎返回 False。"""
    engine = FakeEngine()
    agent = _agent("ollama", {})
    agent._active_engine = engine
    agent._cancel_requested = False

    assert agent.cancel_current() is True
    assert engine.cancelled == 1
    assert agent._cancel_requested is True

    agent._active_engine = None
    assert agent.cancel_current() is False


class _CancelEngine(FakeEngine):
    """流式中途把内核标记为取消，模拟用户按 Ctrl+C 后引擎返回部分内容"""

    def __init__(self, agent):
        super().__init__()
        self.agent = agent

    def generate_stream(self, messages, options=None):
        yield EngineChunk(delta="par")
        self.agent._cancel_requested = True
        yield EngineChunk(done=True, result=EngineResult(text="par", error="错误：生成已取消"))


def test_cancelled_stream_not_recorded(monkeypatch):
    """取消的流式调用不计成败（不污染 p_fail），但引擎仍要 close。"""
    agent = _agent("ollama", {})
    engine = _CancelEngine(agent)
    monkeypatch.setattr("yuanheng.core.build_engine", lambda *a, **k: engine)

    text = "".join(agent._call_chat_stream([{"role": "user", "content": "hi"}]))

    assert text == "par"
    assert engine.closed == 1
    assert agent.metrics.get("local-engine") is None


def test_process_stream_cancel_yields_notice_without_history():
    """process_stream 取消后只给提示，不触发回退、不写历史。"""
    agent = _agent("ollama", {})
    agent.last_guard = {}
    agent.history = []
    agent._guard_precheck = lambda *a, **k: "public"
    agent._build_messages = lambda text: []
    agent._may_think = lambda: False

    def cancel_stream(_messages):
        agent._cancel_requested = True
        return iter(())

    agent._call_chat_stream = cancel_stream

    chunks = list(agent.process_stream("hi"))

    assert "已取消" in "".join(chunks)
    assert agent.history == []
