"""Tests for the experience store."""

import json

from yuanheng.experience import ExperienceStore, normalize, similarity


def test_exact_prompt_hits(tmp_path):
    store = ExperienceStore(path=tmp_path / "exp.jsonl")
    store.record("用中文一句话说明什么是上下文窗口。", "上下文窗口是模型一次能看的 token 上限。", True, model="qwen2.5:3b")
    hit = store.lookup("用中文一句话说明什么是上下文窗口。")
    assert hit is not None
    assert "token" in hit["answer"]
    assert store.stats()["hits"] == 1


def test_punctuation_variant_hits(tmp_path):
    store = ExperienceStore(path=tmp_path / "exp.jsonl")
    store.record("把 a 1 / bb 22 / ccc 333 排成表格", "| a | 1 |", True)
    assert store.lookup("把 a 1 / bb 22 / ccc 333 排成表格。") is not None


def test_unrelated_prompt_misses(tmp_path):
    store = ExperienceStore(path=tmp_path / "exp.jsonl")
    store.record("排成表格", "| a | 1 |", True)
    assert store.lookup("解释 Rust 所有权") is None
    assert store.stats()["misses"] == 1


def test_failed_verdict_not_recorded(tmp_path):
    store = ExperienceStore(path=tmp_path / "exp.jsonl")
    assert store.record("任意问题", "错的答案", False) is False
    assert store.load() == []


def test_stats_and_saved_calls(tmp_path):
    store = ExperienceStore(path=tmp_path / "exp.jsonl")
    store.record("同一条问题", "答案", True)
    store.lookup("同一条问题")
    store.lookup("完全不同的问题内容")
    stats = store.stats()
    assert stats["saved_calls"] == 1
    assert stats["hit_rate"] == 0.5


def test_normalize_and_similarity():
    assert normalize("  Hello，World！ ") == "hello world"
    assert similarity("a b c", "a b c") == 1.0
    assert similarity("a b", "c d") == 0.0


def test_jsonl_line_is_valid(tmp_path):
    store = ExperienceStore(path=tmp_path / "exp.jsonl")
    store.record("问题", "答案", True, contract={"contains": ["答案"]}, model="m", cost=0.0012)
    entry = json.loads(store.path.read_text(encoding="utf-8").strip())
    assert entry["contract"]["contains"] == ["答案"]
    assert entry["cost"] == 0.0012


def test_duplicate_key_overwrites_instead_of_growing(tmp_path):
    store = ExperienceStore(path=tmp_path / "exp.jsonl")
    store.record("同一个问题", "旧答案", True)
    store.record("同一个问题", "新答案", True)
    entries = store.load()
    assert len(entries) == 1 and entries[0]["answer"] == "新答案"


def test_second_lookup_uses_cache(tmp_path):
    store = ExperienceStore(path=tmp_path / "exp.jsonl")
    store.record("缓存测试问题", "答案", True)
    first = store.load()
    second = store.load()
    assert first is second


def test_lookup_can_be_restricted_to_one_model(tmp_path):
    store = ExperienceStore(path=tmp_path / "exp.jsonl")
    store.record("同一问题内容", "7b 的答案", True, model="qwen2.5:7b")
    assert store.lookup("同一问题内容", model="qwen2.5:7b") is not None
    assert store.lookup("同一问题内容", model="deepseek-r1:1.5b") is None
