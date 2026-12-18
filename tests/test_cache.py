# tests/test_cache.py —— Task 7 验收：假阳近0 / 版本失效 / verified 门槛 / 持久化

import farquest.cache.key as key_mod
from farquest.cache.store import CacheStore


def make_store(tmp_path) -> CacheStore:
    """每条测试独立 JSONL 文件，互不污染。"""
    return CacheStore(path=tmp_path / "cache_log.jsonl")


def test_l1_exact_hit(tmp_path):
    """验收1前提：精确键构造上零假阳——同输入必命中。"""
    store = make_store(tmp_path)
    store.store("帮我写一个Python函数", "code", {"answer": "def f(): pass"}, verified=True)
    hit = store.lookup("帮我写一个Python函数", "code")
    assert hit == {"answer": "def f(): pass"}


def test_normalization_equivalence(tmp_path):
    """大小写与空白差异 → 同键 → 仍算精确命中。"""
    store = make_store(tmp_path)
    store.store("Hello   World", "conversation", {"answer": "hi"}, verified=True)
    hit = store.lookup("hello world", "conversation")
    assert hit == {"answer": "hi"}


def test_l2_semantic_hit_and_miss(tmp_path):
    """验收1核心：相似度 ≥0.95 才回放；低于阈值宁可 miss（假阳防线）。"""
    store = make_store(tmp_path)
    store.store("计算1到100所有整数的和并给出结果", "analysis",
                {"answer": "5050"}, verified=True)
    # 极相似（只差一个标点）：ratio ≥ 0.95 → 语义命中
    hit = store.lookup("计算1到100所有整数的和，并给出结果", "analysis")
    assert hit == {"answer": "5050"}
    # 只共享片段的低相似输入：必须 miss，不许回放
    miss = store.lookup("帮我分析一下这只股票的走势", "analysis")
    assert miss is None


def test_task_type_isolation(tmp_path):
    """同文本不同 task_type：键成分不同 → 互不串台。"""
    store = make_store(tmp_path)
    store.store("写一段开场白", "creation", {"answer": "A"}, verified=True)
    assert store.lookup("写一段开场白", "code") is None


def test_version_bump_invalidates(tmp_path, monkeypatch):
    """验收2：prompt 版本更新 → 旧键失配 → 不回放旧策略。"""
    store = make_store(tmp_path)
    store.store("修复登录bug", "code", {"answer": "旧策略"}, verified=True)
    monkeypatch.setattr(key_mod, "PROMPT_VERSION", "2")   # 模拟 prompt 升版
    assert store.lookup("修复登录bug", "code") is None


def test_l3_verified_gate(tmp_path):
    """L3 执行门槛：verifier 未通过的结果禁止入库。"""
    store = make_store(tmp_path)
    returned_key = store.store("求解方程", "analysis", {"answer": "错"}, verified=False)
    assert returned_key == ""          # 拒收：不给键
    assert len(store) == 0             # 内存无条目
    assert store.lookup("求解方程", "analysis") is None


def test_persistence_reload(tmp_path):
    """JSONL 落盘 → 新实例 load() 回放 → 照常命中（重启不丢命中率）。"""
    path = tmp_path / "cache_log.jsonl"
    store1 = CacheStore(path=path)
    store1.store("列出三个排序算法", "code", {"answer": "快排/归并/堆排"}, verified=True)
    store2 = CacheStore(path=path)
    assert store2.load() == 1
    assert store2.lookup("列出三个排序算法", "code") == {"answer": "快排/归并/堆排"}
