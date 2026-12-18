"""条件激活决策点：规则命中、口径边界、shadow 接线。

只测确定性规则，不调模型、不写真实事件流。
"""
from types import SimpleNamespace

from yuanheng.allocator import decide
from yuanheng.core import YuanHengAgent


def test_multi_artifact_by_quantity():
    d = decide("分别写三个 Python 函数：返回第二大的数、判断回文、统计词频；每个函数给一句说明")
    assert d.activated and d.rule_id == "R1_MULTI_ARTIFACT"
    assert d.features["artifacts"] >= 1


def test_multi_artifact_by_count():
    d = decide("写一个函数和一个接口，并说明怎么配合")
    assert d.rule_id == "R1_MULTI_ARTIFACT"


def test_multi_step_markers():
    d = decide("首先查日志，然后定位报错，最后修复")
    assert d.rule_id == "R2_MULTI_STEP"
    assert d.features["step_markers"] >= 2


def test_multi_step_enumerations():
    d = decide("1. 写代码\n2. 跑一遍看看")
    assert d.rule_id == "R2_MULTI_STEP"


def test_external_info():
    d = decide("帮我查一下最新的资料")
    assert d.rule_id == "R3_EXTERNAL_INFO"


def test_verify_build():
    d = decide("写一个函数并加上单元测试")
    assert d.rule_id == "R4_VERIFY_BUILD"


def test_english_multi_artifact():
    d = decide("Write three Python functions and test them")
    assert d.rule_id == "R1_MULTI_ARTIFACT"


def test_english_external_info():
    d = decide("Search the latest docs for the API")
    assert d.rule_id == "R3_EXTERNAL_INFO"


def test_english_plain_not_activated():
    # 「write」单独出现不能算激活：必须同时有验证需求
    assert not decide("Write a short poem about autumn").activated


def test_plain_question_not_activated():
    d = decide("用一句话说明什么是变量")
    assert not d.activated and d.rule_id == ""
    assert "artifacts" in d.features  # 未激活也要留下特征，便于核对


def test_empty_and_non_chat_not_activated():
    assert not decide("").activated
    assert not decide("   ").activated
    # plan / orchestrate 是用户显式命令，不能再判一次（P0 口径混用的坑）
    assert not decide("首先甲，然后乙，最后丙", task_type="plan").activated


def test_alloc_kwargs_off_by_default(monkeypatch):
    monkeypatch.delenv("YUANHENG_ALLOC", raising=False)
    assert YuanHengAgent._alloc_kwargs(SimpleNamespace(), "首先甲，然后乙，最后丙") == {}


def test_alloc_kwargs_shadow_records_both_branches(monkeypatch):
    monkeypatch.setenv("YUANHENG_ALLOC", "shadow")
    agent = SimpleNamespace()
    hit = YuanHengAgent._alloc_kwargs(agent, "首先查日志，然后定位，最后修复")
    miss = YuanHengAgent._alloc_kwargs(agent, "用一句话说明什么是变量")
    assert hit["activation_mode"] == "shadow" and hit["activated_by"]
    # 未命中也必须写 mode：否则分母只剩命中项，a 恒等于 1
    assert miss["activation_mode"] == "shadow" and miss["activated_by"] == ""


def test_alloc_kwargs_ignores_non_chat(monkeypatch):
    monkeypatch.setenv("YUANHENG_ALLOC", "shadow")
    assert YuanHengAgent._alloc_kwargs(
        SimpleNamespace(), "首先甲，然后乙，最后丙", task_type="plan") == {}
