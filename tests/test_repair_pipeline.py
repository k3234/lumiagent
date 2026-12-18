# tests/test_repair_pipeline.py —— hard 档修复回路端到端接线测试
#
# 目的：unit 测试（test_repair.py）只证明 RepairLoop 自己能再生成；
# 本文件证明**执行图真的把再生成接通了**，并把它记进 trace ——
# 这是 phase1 实验里"9 次动作全是 deterministic_patch、0 次 regenerate"缺的证据链。

from types import SimpleNamespace

from farquest.routing.execution_graph import run_pipeline
from farquest.verify.repair import RepairLoop


class FakeGuard:
    def _ev(self):
        return SimpleNamespace(verdict="ALLOW", rule_id="FAKE-RULE")

    def inspect_input(self, query):
        return self._ev()

    def inspect_output(self, text):
        return self._ev()


class FakeAdapter:
    def __init__(self, content):
        self.content = content
        self.calls = 0

    def chat(self, messages, **kw):
        self.calls += 1
        return {"model": "fake-model",
                "choices": [{"message": {"content": self.content}}]}


def make_factory(adapter):
    return lambda role, dry_run: adapter


class ScriptedVerifier:
    """按输出内容判分：含 good → 通过；否则按 repairable 判定是否值得修。"""

    def __init__(self, repairable):
        self.repairable = repairable
        self.calls = 0

    def verify(self, output, input_text=None, source_code=None):
        self.calls += 1
        if "good" in output:
            return SimpleNamespace(passed=True, repairable=False, error_types=[])
        return SimpleNamespace(passed=False, repairable=self.repairable,
                               error_types=["schema_field_missing"])


def test_hard_pipeline_actually_regenerates():
    """缺字段 → 确定性补丁无用 → 生成器兜底 → 第二轮通过。"""
    regen_inputs = []

    def regen(current):
        regen_inputs.append(current)
        return "good answer"

    loop = RepairLoop(verifier=ScriptedVerifier(repairable=True),
                      regenerator=regen, max_rounds=3)
    trace = run_pipeline(
        "hard", {"query": "q"}, dry_run=False, log=False,
        guard=FakeGuard(),
        adapter_factory=make_factory(FakeAdapter("bad answer")),
        repair_loop=loop,
    )

    last = trace["steps"][-1]
    assert last["step"] == "verify_repair"
    assert last["attempts"] == 1
    assert last["action_verbs"] == ["regenerate"]      # 真的走了再生成
    assert regen_inputs == ["bad answer"]              # 生成器收到的是原文
    assert trace["final_output"] == "good answer"      # 最终交付的是修好的文本
    assert trace["verified"] is True
    assert trace["final_status"] == "completed"


def test_hard_pipeline_non_repairable_never_regenerates():
    """repairable=False（如 answer_mismatch）→ 一枪未发，直接 fail-visible。"""
    regen_inputs = []

    def regen(current):                                 # pragma: no cover - 不应被调用
        regen_inputs.append(current)
        return "good answer"

    loop = RepairLoop(verifier=ScriptedVerifier(repairable=False),
                      regenerator=regen, max_rounds=3)
    trace = run_pipeline(
        "hard", {"query": "q"}, dry_run=False, log=False,
        guard=FakeGuard(),
        adapter_factory=make_factory(FakeAdapter("wrong answer")),
        repair_loop=loop,
    )

    last = trace["steps"][-1]
    assert last["attempts"] == 0
    assert last["action_verbs"] == []
    assert regen_inputs == []
    assert trace["final_output"] == "wrong answer"      # 不粉饰
    assert trace["verified"] is False
    assert trace["final_status"] == "completed"         # fail-visible ≠ 异常
