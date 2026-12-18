"""Tests for the step planner."""

from yuanheng.stepplan import extract_json, fallback_plan, plan, validate_plan

GOOD = '[{"id":1,"goal":"定义验收","kind":"plan","depends_on":[]},{"id":2,"goal":"写代码","kind":"code","depends_on":[1]}]'


def test_extract_json_from_fence():
    assert extract_json("说明文字\n```json\n" + GOOD + "\n```") == __import__("json").loads(GOOD)


def test_extract_json_from_prose():
    assert len(extract_json("计划如下：" + GOOD)) == 2


def test_extract_json_returns_none_on_garbage():
    assert extract_json("这里没有 JSON") is None


def test_validate_rejects_forward_dependency():
    bad = '[{"id":2,"goal":"b","kind":"code","depends_on":[1]}]'
    ok, reason = validate_plan(__import__("json").loads(bad))
    assert ok is False and "forward" in reason


def test_validate_rejects_bad_kind():
    bad = '[{"id":1,"goal":"x","kind":"bogus","depends_on":[]}]'
    ok, reason = validate_plan(__import__("json").loads(bad))
    assert ok is False and "kind" in reason


def test_validate_accepts_good_plan():
    ok, reason = validate_plan(__import__("json").loads(GOOD))
    assert ok is True and reason == "ok"


def test_plan_uses_model_output():
    steps, source = plan("加一个导出功能", lambda _: GOOD)
    assert source == "model" and len(steps) == 2


def test_plan_falls_back_on_invalid_output():
    steps, source = plan("加一个导出功能", lambda _: "随便说说")
    assert source == "fallback_invalid" and len(steps) == 3


def test_plan_falls_back_on_call_error():
    def boom(_):
        raise RuntimeError("endpoint down")

    steps, source = plan("加一个导出功能", boom)
    assert source == "fallback_error" and steps == fallback_plan("加一个导出功能")

