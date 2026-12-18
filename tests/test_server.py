# tests/test_server.py — 本地 HTTP 后端：流式 / 取消 / 成本三个新接口

import json
import threading
import http.client

import pytest
from http.server import ThreadingHTTPServer

from yuanheng import server


class FakeAgent:
    """只实现被测接口用到的最小面，避免起真实模型"""

    model = "fake-model"
    auto_route = False

    def __init__(self):
        self.cancelled = 0
        self.last_stream_error = None
        self._cancel_requested = False

    def route(self, _message):
        return {}

    def process_stream(self, _message):
        yield "he"
        yield "llo"

    def cancel_current(self):
        self.cancelled += 1
        self._cancel_requested = True
        return True

    def get_cost_summary(self):
        return {"models": {}, "total": {"calls": 0, "fails": 0,
                                        "prompt_tokens": 0, "completion_tokens": 0,
                                        "cost_cny": 0.0}}


@pytest.fixture
def running_server():
    server.ChatHandler.agent = FakeAgent()
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.ChatHandler)
    port = httpd.server_address[1]
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    try:
        yield port, server.ChatHandler.agent
    finally:
        httpd.shutdown()
        httpd.server_close()
        server.ChatHandler.agent = None


def _post(port, path, payload):
    conn = http.client.HTTPConnection("127.0.0.1", port)
    conn.request("POST", path, body=json.dumps(payload),
                 headers={"Content-Type": "application/json"})
    resp = conn.getresponse()
    data = resp.read()
    conn.close()
    return resp.status, data


def test_cost_endpoint():
    server.ChatHandler.agent = FakeAgent()
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.ChatHandler)
    port = httpd.server_address[1]
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    try:
        conn = http.client.HTTPConnection("127.0.0.1", port)
        conn.request("GET", "/api/cost")
        resp = conn.getresponse()
        data = json.loads(resp.read())
        conn.close()
        assert resp.status == 200
        assert data["total"]["cost_cny"] == 0.0
    finally:
        httpd.shutdown()
        httpd.server_close()
        server.ChatHandler.agent = None


def test_cancel_endpoint(running_server):
    port, agent = running_server
    status, data = _post(port, "/api/cancel", {})
    body = json.loads(data)
    assert status == 200
    assert body["cancelled"] is True
    assert agent.cancelled == 1


def test_stream_endpoint_emits_delta_and_done(running_server):
    port, _agent = running_server
    status, data = _post(port, "/api/chat/stream", {"message": "hi"})
    assert status == 200
    text = data.decode("utf-8")
    frames = [json.loads(line[6:]) for line in text.splitlines() if line.startswith("data: ")]
    assert "".join(f.get("delta", "") for f in frames) == "hello"
    assert frames[-1]["done"] is True


def test_stream_rejects_empty_message(running_server):
    port, _agent = running_server
    status, data = _post(port, "/api/chat/stream", {"message": "   "})
    assert status == 400
