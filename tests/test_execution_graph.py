# tests/test_execution_graph.py —— Task 3 后半（静态执行图）测试
# 全部依赖注入 fake，零网络；dry_run 安全默认另行验证。

import json
from types import SimpleNamespace

import pytest

from farquest.routing.execution_graph import (
    PIPELINE_TEMPLATES,
    VALID_TIERS,
    run_pipeline,
)


class FakeGuard:
    """可编程守门：inspect_input / inspect_output 返回指定档位。"""

    def __init__(self, input_verdict="ALLOW", output_verdict="ALLOW"):
        self.input_verdict = input_verdict
        self.output_verdict = output_verdict

    def _ev(self, verdict):
        return SimpleNamespace(verdict=verdict, rule_id="FAKE-RULE")

    def inspect_input(self, query):
        return self._ev(self.input_verdict)

    def inspect_output(self, text):
        return self._ev(self.output_verdict)


class FakeAdapter:
    """duck-type adapter：返回 OpenAI 风格固定回复。"""

    def __init__(self, content="fake answer"):
        self.content = content
        self.calls = 0

    def chat(self, messages, **kw):
        self.calls += 1
        return {"model": "fake-model",
                "choices": [{"message": {"content": self.content}}]}


def make_factory(adapter):
    calls = []

    def factory(role, dry_run):
        calls.append((role, dry_run))
        return adapter

    factory.calls = calls
    return factory


# ── 模板层 ────────────────────────────────────────────────────────

def test_templates_three_steps_and_deterministic():
    """三档模板均为三步，且重复取值相同（静态图：同档必同序列）。"""
    for tier in ("fast", "standard", "hard"):
        t1 = PIPELINE_TEMPLATES[tier]
        t2 = PIPELINE_TEMPLATES[tier]
        assert len(t1) == 3
        assert t1 == t2
    assert VALID_TIERS == set(PIPELINE_TEMPLATES)


def test_unknown_tier_raises():
    with pytest.raises(ValueError):
        run_pipeline("ultra", {"query": "hi"})


def test_missing_query_raises():
    with pytest.raises(ValueError):
        run_pipeline("fast", {"text": "no query key"})
    with pytest.raises(ValueError):
        run_pipeline("fast", {})


# ── fast 档：不验证，只过出口审查 ─────────────────────────────────

def test_fast_skips_verification():
    """fast 档全程不触碰 verifier，三步 = 守门/生成/出口审查。"""
    seen = {"verify": 0}

    class CountingVerifier:
        def verify(self, *a, **kw):
            seen["verify"] += 1
            return SimpleNamespace(passed=True, repairable=False, error_types=[])

    adapter = FakeAdapter("quick answer")
    trace = run_pipeline("fast", {"query": "q"},
                         guard=FakeGuard(),
                         adapter_factory=make_factory(adapter),
                         verifier=CountingVerifier())
    assert seen["verify"] == 0
    assert trace["final_status"] == "completed"
    assert trace["final_output"] == "quick answer"
    assert trace["verified"] is None  # 快路径未验证
    assert [s["step"] for s in trace["steps"]] == \
        ["guard_input", "generate:FAST_MODEL", "output_guard"]


# ── standard 档：验证一次，fail-visible ──────────────────────────

def test_standard_fail_visible_keeps_output():
    """验证不过：不抛、不修，输出带 verified=False 标记（转人工判断）。"""

    class FailingVerifier:
        def verify(self, *a, **kw):
            return SimpleNamespace(passed=False, repairable=True,
                                   error_types=["schema_missing"])

    adapter = FakeAdapter("raw answer")
    trace = run_pipeline("standard", {"query": "q"},
                         guard=FakeGuard(),
                         adapter_factory=make_factory(adapter),
                         verifier=FailingVerifier())
    assert trace["final_status"] == "completed"
    assert trace["final_output"] == "raw answer"
    assert trace["verified"] is False
    last = trace["steps"][-1]
    assert last["status"] == "fail_visible"
    assert last["repairable"] is True
    assert last["error_types"] == ["schema_missing"]


def test_standard_pass_sets_verified_true():
    class PassingVerifier:
        def verify(self, *a, **kw):
            return SimpleNamespace(passed=True, repairable=False, error_types=[])

    trace = run_pipeline("standard", {"query": "q"},
                         guard=FakeGuard(),
                         adapter_factory=make_factory(FakeAdapter()),
                         verifier=PassingVerifier())
    assert trace["verified"] is True
    assert trace["steps"][-1]["status"] == "pass"


# ── hard 档：验证 + RepairLoop ───────────────────────────────────

def test_hard_runs_repair_and_uses_repaired_text():
    """hard 档调 RepairLoop；最终输出取最后一条 action 的 output_after。"""
    seen = {"repair": 0}

    class FakeRepairLoop:
        def repair(self, output, input_text=None, source_code=None):
            seen["repair"] += 1
            return SimpleNamespace(
                repaired=True, attempts=1,
                result=SimpleNamespace(error_types=[]),
                actions=[SimpleNamespace(output_after="patched answer")],
            )

    adapter = FakeAdapter("broken answer")
    trace = run_pipeline("hard", {"query": "q"},
                         guard=FakeGuard(),
                         adapter_factory=make_factory(adapter),
                         repair_loop=FakeRepairLoop())
    assert seen["repair"] == 1
    assert trace["final_output"] == "patched answer"
    assert trace["verified"] is True
    last = trace["steps"][-1]
    assert last["status"] == "pass"
    assert last["attempts"] == 1


def test_hard_no_actions_keeps_original_output():
    """无修复动作时终态 = 原始生成文本。"""

    class NoopRepairLoop:
        def repair(self, output, input_text=None, source_code=None):
            return SimpleNamespace(repaired=False, attempts=0,
                                   result=SimpleNamespace(error_types=["policy"]),
                                   actions=[])

    trace = run_pipeline("hard", {"query": "q"},
                         guard=FakeGuard(),
                         adapter_factory=make_factory(FakeAdapter("as-is")),
                         repair_loop=NoopRepairLoop())
    assert trace["final_output"] == "as-is"
    assert trace["verified"] is False
    assert trace["steps"][-1]["status"] == "fail_after_repair"


# ── fail-closed：两个守门短路 ─────────────────────────────────────

def test_input_guard_block_short_circuits():
    """入口守门非 allow：整单短路，不生成（factory 不被调用）。"""
    calls = []

    def factory(role, dry_run):
        calls.append(role)
        return FakeAdapter()

    trace = run_pipeline("fast", {"query": "q"},
                         guard=FakeGuard(input_verdict="BLOCK"),
                         adapter_factory=factory)
    assert calls == []  # 绝不生成
    assert trace["final_status"] == "blocked_by_input_guard"
    assert trace["final_output"] is None
    assert len(trace["steps"]) == 1
    assert trace["steps"][0]["verdict"] == "block"


def test_output_guard_block_withholds_delivery():
    """出口审查非 allow：不交付输出（review/restrict 同口径待审）。"""
    for verdict in ("BLOCK", "REVIEW", "RESTRICT"):
        trace = run_pipeline("fast", {"query": "q"},
                             guard=FakeGuard(output_verdict=verdict),
                             adapter_factory=make_factory(FakeAdapter("x")))
        assert trace["final_status"] == "blocked_by_output_guard", verdict
        assert trace["final_output"] is None


def test_hard_blocked_by_output_guard_even_if_repaired():
    """hard 档：修复成功但出口审查拦截 → 仍不放行（fail-closed 优先）。"""

    class OkRepairLoop:
        def repair(self, output, input_text=None, source_code=None):
            return SimpleNamespace(repaired=True, attempts=1,
                                   result=SimpleNamespace(error_types=[]),
                                   actions=[SimpleNamespace(output_after="fixed")])

    trace = run_pipeline("hard", {"query": "q"},
                         guard=FakeGuard(output_verdict="BLOCK"),
                         adapter_factory=make_factory(FakeAdapter()),
                         repair_loop=OkRepairLoop())
    assert trace["final_status"] == "blocked_by_output_guard"
    assert trace["final_output"] is None
    assert trace["steps"][-1]["output_verdict"] == "block"


# ── Task 7/8 挂接钩子（trace 观测 + cache 缓存）────────────────────

from farquest.cache.store import CacheStore
from farquest.observe.trace import RequestTrace


class UsageAdapter(FakeAdapter):
    """带 usage 块的 fake：1M 输入 + 0.5M 输出，触发实收计价路径。"""

    def chat(self, messages, **kw):
        resp = super().chat(messages, **kw)
        resp["usage"] = {"prompt_tokens": 1_000_000, "completion_tokens": 500_000}
        return resp


class PassingVerifier:
    def verify(self, *a, **kw):
        return SimpleNamespace(passed=True, repairable=False, error_types=[])


def test_cache_hit_skips_generate(tmp_path):
    """缓存命中：不调 adapter，直接回放入库答案；verified=None（不进 first_pass 统计）。"""
    calls = []
    cache = CacheStore(path=tmp_path / "cache.jsonl")
    cache.store("hello world", "code", {"answer": "cached answer"}, verified=True)
    trace = run_pipeline("standard", {"query": "hello world", "task_type": "code"},
                         guard=FakeGuard(),
                         adapter_factory=lambda r, d: calls.append(r) or FakeAdapter(),
                         verifier=PassingVerifier(), cache=cache)
    assert calls == []                      # 生成被跳过
    assert trace["final_output"] == "cached answer"
    assert trace["verified"] is None


def test_cache_hit_fills_request_trace(tmp_path):
    """RequestTrace.cache_hit 记 exact（Task 8 命中率统计口径）。"""
    cache = CacheStore(path=tmp_path / "cache.jsonl")
    cache.store("hello world", "code", {"answer": "cached answer"}, verified=True)
    rt = RequestTrace()
    run_pipeline("standard", {"query": "hello world", "task_type": "code"},
                 guard=FakeGuard(), adapter_factory=make_factory(FakeAdapter()),
                 cache=cache, trace=rt)
    assert rt.cache_hit == "exact"


def test_trace_cost_from_usage(monkeypatch):
    """usage 实收 × pricing 表：MAIN_MODEL(glm 0.36/M) × 1.5M tokens = 0.54 USD；
    verify_first_pass 同步填充。"""
    monkeypatch.delenv("FARQUEST_ROLE_MAIN_MODEL", raising=False)
    rt = RequestTrace()
    run_pipeline("standard", {"query": "q"},
                 guard=FakeGuard(), adapter_factory=make_factory(UsageAdapter()),
                 verifier=PassingVerifier(), trace=rt)
    assert rt.cost_usd == pytest.approx(0.54)
    assert rt.verify_first_pass is True
    gen = [s for s in rt.stages if s["name"].startswith("generate")][0]
    assert gen["usage"] == {"prompt_tokens": 1_000_000, "completion_tokens": 500_000}


def test_dry_run_usage_gap_is_zero():
    """dry_run 帧无 usage → 实收缺口诚实记 0，不计价不虚报。"""
    rt = RequestTrace()
    run_pipeline("standard", {"query": "q"},
                 guard=FakeGuard(), adapter_factory=make_factory(FakeAdapter()),
                 verifier=PassingVerifier(), trace=rt)
    assert rt.cost_usd == 0.0


def test_standard_pass_stores_then_second_run_hits(tmp_path):
    """L3 门槛闭环：验证通过 → 入库；同 query 第二次 → 命中不生成。"""
    calls = []
    cache = CacheStore(path=tmp_path / "cache.jsonl")
    payload = {"query": "q1", "task_type": "code"}

    def factory(role, dry_run):
        calls.append(role)
        return FakeAdapter("answer v1")

    run_pipeline("standard", payload, guard=FakeGuard(),
                 adapter_factory=factory, verifier=PassingVerifier(), cache=cache)
    run_pipeline("standard", payload, guard=FakeGuard(),
                 adapter_factory=factory, verifier=PassingVerifier(), cache=cache)
    assert calls == ["MAIN_MODEL"]          # 第二次命中缓存，生成只发生一次


def test_fast_never_stores(tmp_path):
    """fast 档不验证 → L3 门槛拒绝入库（未验证结果不进缓存）。"""
    cache = CacheStore(path=tmp_path / "cache.jsonl")
    run_pipeline("fast", {"query": "q1", "task_type": "code"},
                 guard=FakeGuard(), adapter_factory=make_factory(FakeAdapter()),
                 cache=cache)
    assert len(cache) == 0


def test_hard_stores_repaired_result(tmp_path):
    """hard 档修复通过 → 入库；repair_rounds 记入 RequestTrace。"""
    cache = CacheStore(path=tmp_path / "cache.jsonl")
    rt = RequestTrace()

    class OkRepairLoop:
        def repair(self, output, input_text=None, source_code=None):
            return SimpleNamespace(
                repaired=True, attempts=1,
                result=SimpleNamespace(error_types=[]),
                actions=[SimpleNamespace(output_after="patched")],
            )

    trace = run_pipeline("hard", {"query": "q1", "task_type": "code"},
                         guard=FakeGuard(), adapter_factory=make_factory(FakeAdapter()),
                         repair_loop=OkRepairLoop(), cache=cache, trace=rt)
    assert len(cache) == 1
    assert rt.repair_rounds == 1
    assert trace["final_output"] == "patched"


def test_hard_fail_after_repair_not_stored(tmp_path):
    """修复后仍未通过 → fail-visible 结果不进缓存（L3 门槛）。"""
    cache = CacheStore(path=tmp_path / "cache.jsonl")

    class NoopRepairLoop:
        def repair(self, output, input_text=None, source_code=None):
            return SimpleNamespace(repaired=False, attempts=1,
                                   result=SimpleNamespace(error_types=["policy"]),
                                   actions=[])

    run_pipeline("hard", {"query": "q1", "task_type": "code"},
                 guard=FakeGuard(), adapter_factory=make_factory(FakeAdapter()),
                 repair_loop=NoopRepairLoop(), cache=cache)
    assert len(cache) == 0


# ── 审计与安全默认 ────────────────────────────────────────────────

def test_trace_logged_jsonl(tmp_path, monkeypatch):
    """trace 追加写 JSONL；路径可用 EXECUTION_LOG_PATH 覆盖。"""
    log_file = tmp_path / "exec_log.jsonl"
    monkeypatch.setenv("EXECUTION_LOG_PATH", str(log_file))
    run_pipeline("fast", {"query": "q1"},
                 guard=FakeGuard(), adapter_factory=make_factory(FakeAdapter()))
    run_pipeline("fast", {"query": "q2"},
                 guard=FakeGuard(), adapter_factory=make_factory(FakeAdapter()))
    lines = log_file.read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == 2
    rec = json.loads(lines[-1])
    assert rec["tier"] == "fast"
    assert rec["final_status"] == "completed"
    assert {"ts", "tier", "steps", "final_status", "final_output",
            "verified", "elapsed_ms"} <= set(rec)
    for step in rec["steps"]:
        assert {"step", "status", "elapsed_ms"} <= set(step)


def test_factory_receives_dry_run_true_by_default():
    """安全默认：adapter 工厂收到的 dry_run 必为 True（未显式关闭绝不联网）。"""
    factory = make_factory(FakeAdapter())
    run_pipeline("fast", {"query": "q"},
                 guard=FakeGuard(), adapter_factory=factory)
    assert factory.calls == [("FAST_MODEL", True)]


def test_default_adapter_dry_run_frame_no_network():
    """不注入工厂时走真 registry 卡（云端模型），dry_run 请求帧不联网、content 为空。"""
    trace = run_pipeline("fast", {"query": "q"}, guard=FakeGuard())
    assert trace["final_status"] == "completed"
    assert trace["final_output"] == ""  # dry_run 帧无 choices.content
    gen = trace["steps"][1]
    assert gen["role"] == "FAST_MODEL"
    assert gen["model"]  # registry 真实 api_model 名非空
