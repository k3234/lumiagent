"""Tests for the Python-side output contract."""

from yuanheng.acceptance import check


def test_empty_contract_accepts_anything():
    ok, failures = check("随便什么", {})
    assert ok is True and failures == []


def test_contains_is_case_insensitive():
    ok, _ = check("Returned OK now", {"contains": ["ok"]})
    assert ok is True


def test_missing_keyword_fails():
    ok, failures = check("给了函数体", {"contains": ["0.33"]})
    assert ok is False and failures == ["missing:0.33"]


def test_numeric_tolerance():
    assert check("结果是 0.333", {"numeric": 0.33, "tolerance": 0.01})[0] is True
    assert check("结果是 0.31", {"numeric": 0.33, "tolerance": 0.01})[0] is False


def test_max_chars_rejects_long_output():
    ok, failures = check("x" * 50, {"max_chars": 20})
    assert ok is False and failures == ["too_long:50>20"]


def test_all_rules_must_pass():
    ok, failures = check("391", {"contains": ["39"], "numeric": 400, "max_chars": 5})
    assert ok is False and len(failures) == 1
