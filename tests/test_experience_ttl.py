"""TTL tests for the experience store."""

import json
import time

from yuanheng.experience import ExperienceStore


def make(tmp_path, stamp):
    path = tmp_path / "exp.jsonl"
    entry = {"ts": stamp, "key": "what is kv cache", "answer": "A", "model": "m", "contract": {}}
    path.write_text(json.dumps(entry, ensure_ascii=False) + "\n", encoding="utf-8")
    return ExperienceStore(str(path), threshold=0.5)


def test_fresh_entry_is_reused(tmp_path):
    stamp = time.strftime("%Y-%m-%dT%H:%M:%S")
    store = make(tmp_path, stamp)
    assert store.lookup("what is kv cache", model="m") is not None


def test_stale_entry_is_skipped(tmp_path):
    old = time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(time.time() - 86400 * 40))
    store = make(tmp_path, old)
    assert store.lookup("what is kv cache", model="m") is None
    assert store.stats()["misses"] == 1


def test_zero_ttl_disables_expiry(tmp_path):
    old = time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(time.time() - 86400 * 400))
    store = ExperienceStore(str(tmp_path / "exp.jsonl"), threshold=0.5, ttl_days=0)
    (tmp_path / "exp.jsonl").write_text(
        json.dumps({"ts": old, "key": "x y", "answer": "A", "model": "m"}) + "\n", encoding="utf-8"
    )
    assert store.lookup("x y", model="m") is not None
