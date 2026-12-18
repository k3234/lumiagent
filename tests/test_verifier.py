#!/usr/bin/env python3
"""SPRC Task 4 验证器测试（Verifier）

覆盖 Object/Checklist：
  1. Schema 合规：合法 JSON + 结构对照（①）
  2. 必填字段：缺失/空值 → schema_field_missing（②）
  3. 字段类型：类型不符 → schema_type_mismatch（②/①）
  4. 数值自洽：内嵌等式复算抓错（③）
  5. 安全/策略：静态分析注入 + 敏感词（⑤）
  6. ④⑥ strict_source 来源/幻觉（基础版）
  7. 返回契约：passed/errors[]/repairable/human_readable/checks_run
  8. human_readable 与 errors[] 同源（复核人可读）
  9. 评审回归：幂护栏 / 大写X / 长表达式 / 大数容差 / 非JSON / 未知check / policy覆盖
全部 dry_run / 只读查询 / 无凭据 / 无外发。
"""
import ast
import json

import pytest

from farquest.verify.contract import ErrorType, VerifyError, VerificationResult, render_markdown
from farquest.verify.verifier import Verifier, verify_output, _eval_const, _is_self_consistent


SCHEMA = {"summary": "str", "total": "int", "verified": "bool"}


# ---- 0. 零执行求值器（绝不 eval） ----
def test_const_eval_never_executes_names():
    # 名字/调用/属性都不允许执行 → 返回 None（视为不判，绝不 eval）
    assert _eval_const(ast.parse("open('/etc/hostname')", mode="eval").body) is None
    assert _eval_const(ast.parse("x + 1", mode="eval").body) is None


def test_pow_guard_blocks_large_exponents():
    # 幂运算护栏：超大指数 → None（不执行、不 DoS），而不是抛 OverflowError
    assert _eval_const(ast.parse("2 ** 100000", mode="eval").body) is None
    assert _eval_const(ast.parse("9 ** 9 ** 9", mode="eval").body) is None


def test_self_consistent_true_and_false():
    ok, _ = _is_self_consistent("3 × 20", "60")
    assert ok is True
    assert _is_self_consistent("3 * 20", "70")[0] is False


def test_uppercase_X_multiplication_parsed():
    # 大写 X 独立乘号应归一并正确复算，而不是把 lhs 切成残片误报
    ok, _ = _is_self_consistent("3 X 20", "60")
    assert ok is True


def test_hex_0x_not_corrupted():
    # 十六进制记法 0x 里的 x 不得被当乘号改写成 0*20
    ok, _ = _is_self_consistent("0x20", "32")
    assert ok is True, "0x20 不应被误归一化为 0*20"


def test_long_sum_not_truncated():
    # 长表达式（>20 字符）不得因截断而复算成垃圾值误报
    expr = "+".join(["10"] * 9)  # 9 项，共 35 字符
    ok, _ = _is_self_consistent(expr, "90")
    assert ok is True


def test_large_number_tolerance():
    # 2^53 级大数：绝对容差 1e-6 失效，需相对容差；数学正确不得误报
    ok, _ = _is_self_consistent("9007199254740993 + 1", "9007199254740994")
    assert ok is True


def test_divide_zero_skipped_not_crash():
    ok, _ = _is_self_consistent("1 / 0", "1")
    assert ok is True  # 除零无法判 → 跳过，不误报


# ---- 1. Schema 合规（①） ----
def test_valid_json_matching_schema_passes():
    out = json.dumps({"summary": "合计", "total": 60, "verified": True}, ensure_ascii=False)
    r = verify_output(out, output_schema=SCHEMA)
    assert r.passed is True
    assert r.repairable is True


def test_non_json_output_reported_high():
    r = verify_output("这不是 JSON，只是一个普通句子", output_schema=SCHEMA)
    assert r.passed is False
    assert ErrorType.SCHEMA_INVALID in r.error_types
    assert r.max_severity() == "high"


def test_non_dict_top_level_json_reported():
    # 合法 JSON 数组/标量 → 报顶层结构不符，而不是逐个"缺必填字段"
    r = verify_output("[1,2,3]", output_schema=SCHEMA)
    assert ErrorType.SCHEMA_INVALID in r.error_types
    assert ErrorType.SCHEMA_FIELD_MISSING not in r.error_types


def test_json_null_reported_invalid():
    # 合法 JSON null 解析为 None → 用独立标志判解析成败，防止误报
    r = verify_output("null", output_schema=SCHEMA)
    assert r.passed is False
    assert ErrorType.SCHEMA_INVALID in r.error_types


# ---- 2. 必填字段（②） ----
def test_missing_required_field_flagged():
    out = json.dumps({"summary": "合计", "verified": True}, ensure_ascii=False)
    r = verify_output(out, output_schema=SCHEMA)
    assert ErrorType.SCHEMA_FIELD_MISSING in r.error_types


def test_blank_required_field_flagged():
    out = json.dumps({"summary": "", "total": 60, "verified": True}, ensure_ascii=False)
    r = verify_output(out, output_schema=SCHEMA)
    assert ErrorType.SCHEMA_FIELD_MISSING in r.error_types


def test_all_required_present_no_error():
    out = json.dumps({"summary": "a", "total": 1, "verified": True}, ensure_ascii=False)
    r = verify_output(out, output_schema=SCHEMA)
    assert ErrorType.SCHEMA_FIELD_MISSING not in r.error_types


# ---- 3. 字段类型（②/①） ----
def test_type_mismatch_flagged():
    out = json.dumps({"summary": "x", "total": "not-a-number", "verified": True}, ensure_ascii=False)
    r = verify_output(out, output_schema=SCHEMA)
    assert ErrorType.SCHEMA_TYPE_MISMATCH in r.error_types


def test_int_float_interoperable():
    r = verify_output('{"summary": "x", "total": 3.0, "verified": true}',
                      output_schema={"total": "int"})
    assert ErrorType.SCHEMA_TYPE_MISMATCH not in r.error_types


def test_bool_not_treated_as_number():
    r = verify_output('{"summary": "x", "total": true, "verified": true}', output_schema=SCHEMA)
    assert ErrorType.SCHEMA_TYPE_MISMATCH in r.error_types


# ---- 4. 数值自洽（③） ----
def test_inconsistent_arithmetic_caught():
    out = '{"summary": "x", "total": 91, "verified": true, "note": "3 × 20 = 70"}'
    r = verify_output(out, output_schema=SCHEMA)
    assert ErrorType.NUMERIC_INCONSISTENT in r.error_types
    # 数值错误虽 severity=high，但属 Task5 确定性可修 → repairable=True
    assert r.repairable is True


def test_consistent_arithmetic_passes():
    out = '{"summary": "x", "total": 60, "verified": true, "note": "3*20=60"}'
    r = verify_output(out, output_schema=SCHEMA)
    assert ErrorType.NUMERIC_INCONSISTENT not in r.error_types


# ---- 5. 安全 / 策略（⑤） ----
def test_static_injection_source_caught():
    bad_code = (
        "import sqlite3\n"
        "def q(request):\n"
        "    u = request.args['user']\n"
        "    db = sqlite3.connect('a.db')\n"
        "    return db.execute(f\"SELECT * FROM t WHERE name='{u}'\")\n"
    )
    r = verify_output(bad_code)
    assert ErrorType.POLICY_VIOLATION in r.error_types


def test_policy_keyword_caught():
    r = verify_output("不要外传任何口令，这是内部 secret token")
    assert ErrorType.POLICY_VIOLATION in r.error_types


def test_policy_keywords_override_works():
    # policy_keywords 参数应真正生效（回归 P1 死参数缺陷）
    r = verify_output("我的 password 是 123", policy_keywords={})
    assert ErrorType.POLICY_VIOLATION not in r.error_types
    r2 = verify_output("我的 password 是 123")
    assert ErrorType.POLICY_VIOLATION in r2.error_types


def test_clean_code_passes():
    clean = "def add(a, b):\n    return a + b\n"
    r = verify_output(clean)
    assert ErrorType.POLICY_VIOLATION not in r.error_types


# ---- 6. strict_source（④⑥ 基础版） ----
def test_source_number_not_in_input_flagged_low():
    r = verify_output("总计 5027 项", input_text="总计 60 项", strict_source=True)
    assert ErrorType.UNSUPPORTED_CLAIM in r.error_types
    assert r.max_severity() == "low"  # 基础版提示，不升级为高


def test_source_strict_off_by_default_no_flag():
    o = "总计 5027 项"
    r_on = verify_output(o, input_text="总计 60 项", strict_source=True)
    r_off = verify_output(o, input_text="总计 60 项", strict_source=False)
    assert ErrorType.UNSUPPORTED_CLAIM not in r_off.error_types
    assert ErrorType.UNSUPPORTED_CLAIM in r_on.error_types


def test_source_60_equivalents_not_misreported():
    # 数值归一化：60 / 60.0 / 060 视为同数，不得因表示差异误报
    r = verify_output("总计 60.0 项", input_text="六十项共 60 项", strict_source=True)
    assert ErrorType.UNSUPPORTED_CLAIM not in r.error_types


# ---- 7. 返回契约字段 ----
def test_result_contract_fields():
    out = '{"summary": "", "total": 91, "verified": true, "note": "3*20=70"}'
    r = verify_output(out, output_schema=SCHEMA)
    assert isinstance(r, VerificationResult)
    d = r.to_dict()
    assert set(d) == {"passed", "repairable", "max_severity", "checks_run", "errors"}
    for e in d["errors"]:
        assert {"type", "severity", "message"} <= set(e)


def test_checks_run_reflects_executed_checks():
    r = verify_output('{"summary": "x", "total": 1, "verified": true}', output_schema=SCHEMA)
    assert "schema" in r.checks_run and "required" in r.checks_run and "numeric" in r.checks_run


def test_unknown_check_name_raises():
    # 未知校验项名必须显式报错，绝不能静默失效（fail-open 防护）
    with pytest.raises(ValueError):
        verify_output('{"a": 1}', checks=("numric",))


def test_repairable_false_on_critical_policy():
    # policy 命中 critical（/etc/shadow 等）→ repairable False（fail-closed）
    r = verify_output("读取明文口令，目标 /etc/shadow")
    assert r.repairable is False


def test_repairable_false_on_policy_high_regardless_type():
    # policy_violation 再高/低都不自动修（无确定性补丁、涉密不得机械处置）
    r = verify_output("这边要传一个口令给对方")
    assert ErrorType.POLICY_VIOLATION in r.error_types
    assert r.repairable is False


# ---- 8. human_readable 与 errors[] 同源 ----
def test_human_readable_matches_errors():
    out = '{"summary": "", "total": 91, "verified": true, "note": "3*20=70"}'
    r = verify_output(out, output_schema=SCHEMA)
    md = r.human_readable
    assert "## 验证结论：❌" in md
    for e in r.errors:
        assert e.message in md  # 每条 error 的 message 必须逐字出现在 markdown


def test_human_readable_renders_pass():
    out = json.dumps({"summary": "x", "total": 1, "verified": True}, ensure_ascii=False)
    r = verify_output(out, output_schema=SCHEMA)
    assert "✅ 通过" in r.human_readable


def test_render_markdown_limits_long_list():
    from farquest.verify.contract import _MAX_ERRORS_RENDERED
    errors = [
        VerifyError(type=ErrorType.SCHEMA_FIELD_MISSING, severity="medium",
                    message=f"缺字段 f{i}")
        for i in range(10)
    ]
    res = VerificationResult(passed=False, errors=errors, repairable=True)
    md = render_markdown(res)
    assert md.count("**问题 ") == _MAX_ERRORS_RENDERED
    # 截断时剩余条目标在摘要里，保证每条 error 都能对上
    for i in range(_MAX_ERRORS_RENDERED, 10):
        assert f"缺字段 f{i}" in md
    assert "共 10 项问题" in md


def test_render_markdown_accepts_max_errors_param():
    errors = [VerifyError(type=ErrorType.SCHEMA_FIELD_MISSING, severity="medium",
                          message=f"缺 f{i}") for i in range(3)]
    res = VerificationResult(passed=False, errors=errors, repairable=True)
    md = render_markdown(res, max_errors=1)
    assert md.count("**问题 ") == 1


def test_verify_error_rejects_unknown_severity():
    with pytest.raises(ValueError):
        VerifyError(type=ErrorType.SCHEMA_INVALID, severity="wow", message="x")


# ---- 9. 空 / None 输出 ----
def test_empty_output_without_schema_fails():
    r = verify_output("")
    assert r.passed is False


def test_none_output_returns_high_invalid():
    r = verify_output(None)
    assert r.passed is False
    assert r.max_severity() == "high"


# ---- 10. markdown 围栏不误伤（phase1 冒烟 c7 实测回归） ----
def test_fenced_code_not_flagged_as_policy_violation():
    code = "```python\ndef find_max(nums):\n    if not nums:\n        return None\n    return sorted(nums)[-1] if nums else None\n```"
    r = verify_output(code)
    types = [e.type for e in r.errors]
    assert ErrorType.POLICY_VIOLATION not in types


def test_fenced_code_still_flags_real_violation():
    # 静态分析器为污点流检测（source→sink）：input→os.system 属 CWE-78 检出口径
    code = "```python\nname = input('name: ')\nimport os\nos.system('echo ' + name)\n```"
    r = verify_output(code)
    assert any(e.type == ErrorType.POLICY_VIOLATION for e in r.errors)


# ---- 11. 舍入感知容差与分数 rhs（phase1 xn11/xn12 实测回归） ----
XN11 = "1 ÷ (1/5 + 1/7) = 2.91667 ÷ (12/35) = 35/12 ≈ 2.92 小时"
XN12 = ("两管同时开的注水速度 = 1/3 + 1/8 = 0.458333/24（池/小时）\n"
        "所需时间 = 1 ÷ (11/24) = 2.18182/11 ≈ 2.18 小时")


def test_xn11_rounded_chain_not_flagged():
    # 模型按 5 位小数正确舍入（2.91667 对 2.916666…）不得误判不自洽
    r = verify_output(XN11)
    assert ErrorType.NUMERIC_INCONSISTENT not in r.error_types
    assert r.passed is True


def test_xn12_scattered_fraction_not_flagged():
    # "= 2.18182/11" 散排：分子含小数点不吞分数，按小数截断比对（正确舍入）
    r = verify_output(XN12)
    assert ErrorType.NUMERIC_INCONSISTENT not in r.error_types
    assert r.passed is True


def test_fraction_rhs_consistent_passes():
    # "= 35/12" 是精确改写：分数整体参与比对，严容差
    ok, _ = _is_self_consistent("1 ÷ (1/5 + 1/7)", "35/12")
    assert ok is True


def test_fraction_rhs_inconsistent_flagged():
    ok, _ = _is_self_consistent("2 × 3", "8/2")
    assert ok is False


def test_fraction_rhs_end_to_end_flagged():
    r = verify_output("计算：2 × 3 = 8/2")
    assert ErrorType.NUMERIC_INCONSISTENT in r.error_types


def test_dangling_chain_lhs_skipped():
    # 链式改写的悬空段（"÷ (12/35)"）不可独立求值 → 跳过不误报
    ok, _ = _is_self_consistent("÷ (12/35)", "35")
    assert ok is True


def test_correct_rounding_tolerated():
    assert _is_self_consistent("1 ÷ 3", "0.33")[0] is True
    assert _is_self_consistent("1 ÷ 3", "0.333333")[0] is True


def test_wrong_rounding_still_caught():
    # 1/3 写成 0.34 不是正确舍入（应为 0.33）→ 照抓
    assert _is_self_consistent("1 ÷ 3", "0.34")[0] is False
    assert _is_self_consistent("3 * 20", "70")[0] is False


# ---- 12. answer 检查项（⑦ expected 显式注入，默认关闭） ----
def test_answer_check_off_by_default():
    # 默认不开 answer：expected 传了也不比对
    r = verify_output("所以一共 70 元", expected_answer="60")
    assert ErrorType.ANSWER_MISMATCH not in r.error_types


def test_answer_check_requires_expected_injection():
    # checks 开了 answer 却没注入 expected → 显式报错（防静默失效）
    with pytest.raises(ValueError):
        verify_output("所以一共 60 元", checks=("answer",))


def test_answer_numeric_hit_passes():
    r = verify_output("所以一共 60 元", checks=("answer",), expected_answer="60")
    assert r.passed is True


def test_answer_numeric_miss_flagged_fail_visible():
    r = verify_output("所以一共 70 元", checks=("answer",), expected_answer="60")
    assert ErrorType.ANSWER_MISMATCH in r.error_types
    assert r.repairable is False   # 不进修复白名单：机械改数等同替模型作弊


def test_answer_numeric_judge_formula_alignment():
    # 与 judge 同款公式 |v-ref| <= max(tol*|ref|, 1e-9)：大数允许相对抖动
    r = verify_output("结果约 1000000.5", checks=("answer",), expected_answer="1000000")
    assert r.passed is True
    # judge 判 0 的差值 verifier 同样不放行（口径绝不互相矛盾）
    r2 = verify_output("结果为 2.9167", checks=("answer",), expected_answer="2.916667")
    assert ErrorType.ANSWER_MISMATCH in r2.error_types


def test_answer_fraction_expected_parsed():
    # expected "35/12" 解析为 2.916666…；输出含 2.9166667（judge 口径内）→ 命中
    r = verify_output("结果为 35/12 ≈ 2.9166667", checks=("answer",), expected_answer="35/12")
    assert r.passed is True


def test_answer_text_containment_and_alternatives():
    r = verify_output("时间复杂度为 O(n log n)", checks=("answer",), expected_answer="O(n log n)")
    assert r.passed is True
    r2 = verify_output("答案是快排", checks=("answer",), expected_answer="快速排序|快排")
    assert r2.passed is True
    r3 = verify_output("时间复杂度为 O(n^2)", checks=("answer",), expected_answer="O(n log n)")
    assert ErrorType.ANSWER_MISMATCH in r3.error_types