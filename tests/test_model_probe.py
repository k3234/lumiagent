# tests/test_model_probe.py — 模型连接测试：可达判定 / 记录落盘 / TTL 缓存

import json

from yuanheng.model_probe import ReachabilityCache, probe_model, record_probes


class FakeResp:
    def __init__(self, status):
        self.status_code = status


LOCAL = {"name": "qwen2.5:7b", "type": "local",
         "api_url": "http://127.0.0.1:11434/api/generate"}
CLOUD = {"name": "deepseek-chat", "type": "cloud",
         "api_url": "https://api.deepseek.com/chat/completions",
         "api_key_env": "TEST_KEY_NOT_SET_XYZ"}


def test_local_200_reachable():
    row = probe_model(LOCAL, http_get=lambda url, timeout: FakeResp(200))
    assert row["reachable"] is True
    assert row["detail"] == "status=200"
    assert row["auth_configured"] is None  # 本地模型不需要 key


def test_local_non200_unreachable():
    row = probe_model(LOCAL, http_get=lambda url, timeout: FakeResp(404))
    assert row["reachable"] is False


def test_cloud_any_status_means_host_alive():
    row = probe_model(CLOUD, http_get=lambda url, timeout: FakeResp(401))
    assert row["reachable"] is True
    assert row["auth_configured"] is False  # 只看变量名，不读值


def test_exception_unreachable():
    def boom(url, timeout):
        raise TimeoutError

    row = probe_model(LOCAL, http_get=boom)
    assert row["reachable"] is False
    assert row["detail"] == "TimeoutError"


def test_record_appends(tmp_path):
    path = tmp_path / "reach.jsonl"
    record_probes([{"name": "a"}, {"name": "b"}], path)
    record_probes([{"name": "c"}], path)
    rows = [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines()]
    assert [r["name"] for r in rows] == ["a", "b", "c"]


def test_cache_ttl_and_usable(tmp_path):
    calls = []

    def get(url, timeout):
        calls.append(url)
        return FakeResp(200)

    cache = ReachabilityCache(ttl=60, path=tmp_path / "r.jsonl", http_get=get)
    cache.probe([LOCAL])
    cache.probe([LOCAL])  # TTL 内不再打网络
    assert len(calls) == 1
    assert ReachabilityCache.usable(cache._rows) == ["qwen2.5:7b"]


def test_usable_excludes_missing_key_cloud():
    rows = [
        {"name": "local-ok", "reachable": True, "auth_configured": None},
        {"name": "cloud-no-key", "reachable": True, "auth_configured": False},
        {"name": "dead", "reachable": False, "auth_configured": True},
    ]
    assert ReachabilityCache.usable(rows) == ["local-ok"]


def test_record_failure_does_not_break_probe(monkeypatch, tmp_path):
    """记录落盘失败只影响数据积累，不能把编排带崩。"""
    import yuanheng.model_probe as MP

    def boom(*_args, **_kwargs):
        raise PermissionError("disk full")

    monkeypatch.setattr(MP, "record_probes", boom)
    cache = ReachabilityCache(path=tmp_path / "r.jsonl",
                              http_get=lambda url, timeout: FakeResp(200))
    rows = cache.probe([LOCAL])

    assert rows[0]["reachable"] is True
