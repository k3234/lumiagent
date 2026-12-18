# tests/test_hard_contract.py —— hard 档结构化输出契约 v1
#
# 契约（最小两字段）：
#   answer      str    必填、去空白后非空        —— 交付物，judge 只判这个字段
#   confidence  number 必填、0 ≤ x ≤ 1           —— 把握度，供分级/复核排序
#
# 设计原则：契约里的每条约束都必须**可机器验证**。写进文档却不在 verifier 里执行的
# 约束等于纸面承诺，因此 min/max 由 output_constraints 落地并有本文件回归。


import json

import pytest

from farquest.verify.structured import SCHEMA_CONSTRAINTS, SCHEMA_SPEC
from farquest.verify.verifier import Verifier


def contract_verifier() -> Verifier:
    return Verifier(output_schema=SCHEMA_SPEC, output_constraints=SCHEMA_CONSTRAINTS)


def payload(answer, confidence) -> str:
    return json.dumps({"answer": answer, "confidence": confidence}, ensure_ascii=False)


def test_valid_payload_passes():
    r = contract_verifier().verify(payload("60", 0.9))
    assert r.passed is True
    assert r.errors == []              # 无错误（通过时 repairable 无语义，不做断言）


def test_boundary_values_are_inclusive():
    v = contract_verifier()
    assert v.verify(payload("x", 0.0)).passed is True
    assert v.verify(payload("x", 1.0)).passed is True


def test_integer_confidence_is_accepted():
    """JSON 里 1 与 1.0 都是合法 number，不应因 int/float 差异误拒。"""
    assert contract_verifier().verify(payload("x", 1)).passed is True


@pytest.mark.parametrize("bad", [1.5, -0.01, 100])
def test_confidence_out_of_range_is_repairable(bad):
    r = contract_verifier().verify(payload("x", bad))
    assert r.passed is False
    assert "schema_invalid" in r.error_types
    assert r.repairable is True        # 越界属格式问题，可再生成


def test_confidence_wrong_type_is_type_mismatch():
    r = contract_verifier().verify(payload("x", "0.9"))
    assert r.passed is False
    assert "schema_type_mismatch" in r.error_types
    assert r.repairable is True


def test_missing_confidence_is_field_missing():
    r = contract_verifier().verify(json.dumps({"answer": "60"}))
    assert "schema_field_missing" in r.error_types
    assert r.repairable is True


def test_blank_answer_is_treated_as_missing():
    r = contract_verifier().verify(payload("   ", 0.9))
    assert "schema_field_missing" in r.error_types


def test_non_json_is_schema_invalid():
    r = contract_verifier().verify("答案：60，把握很大")
    assert "schema_invalid" in r.error_types
    assert r.repairable is True


def test_constraints_are_opt_in():
    """不传 output_constraints 时不做取值校验（向后兼容既有调用方）。"""
    v = Verifier(output_schema=SCHEMA_SPEC)
    assert v.verify(payload("x", 1.5)).passed is True
