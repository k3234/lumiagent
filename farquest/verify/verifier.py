"""SPRC Task 4 验证器（客观可判定，非"答得好吗"）

关键承诺（对齐项目技术红线）：
- verifier 只读：绝不改输出、绝不调外部模型、绝不联网、绝不出现真实凭据。
- 客观判定：只做有 ground truth 可对的检查（schema/必填/可复算数值/来源定位/安全规则）。
  绝不让一个 LLM 去评生成器的输出（LLM-as-Judge 证据表明内在自纠正不可靠）。
- 零执行：数值等式用 ast 解析仅含常量的表达式 + 手工递归求值，绝不 eval/exec，
  且对幂运算做操作数/指数护栏防 CPU DoS。

七项客观校验（D1 先做 ①②③⑤；④⑥ 提供基础版、⑦ 须显式注入，默认关闭防误伤）：
  ① schema 合规       —— 输出能被解析、结构对照声明 schema
  ② 必填字段齐全      —— 每个必填字段都已给出且非空
  ③ 数值计算自洽      —— 提取形如 "3×20=70" 的等式复算（舍入感知容差，phase1 xn11/xn12 回归）
  ④ 引用有来源        —— 声称的数值/事实能在输入原文定位（基础版）
  ⑤ 安全/策略违规     —— 复用 static_analyzer（代码注入）+ 本地策略关键词表
  ⑥ 无幻觉           —— 标注了"源自原文"的实体/数值有出处（基础版，④的镜像）
  ⑦ 答案核对         —— 输出须命中显式注入的 expected（判分公式与阶段 0 judge 同源，默认关）

产出：VerificationResult（机器契约 errors[] / repairable + human_readable markdown，同源）。
"""
from __future__ import annotations

import ast
import json
import math
import re
from dataclasses import dataclass, field
from typing import Any, Callable, List, Optional, Sequence, Tuple

from farquest.verify.contract import (
    ErrorType, VerifyError, VerificationResult, render_markdown,
    REPAIRABLE_TYPES, SEVERITY_RANK,
)

# ============================================================================
# 校验项开关（镜像 D1 决策：先确定性三项 + 安全，④⑥ 关闭基础版）
# ============================================================================
DEFAULT_CHECKS: Tuple[str, ...] = ("schema", "required", "numeric", "security")
# "answer" 不在默认集：须调用方 checks 显式开启 + expected_answer 显式注入（双开通）
_VALID_CHECKS = frozenset({"schema", "required", "numeric", "security", "source", "answer"})

# 数值求值护栏（防 CPU/内存 DoS，同时控制大数舍入误报）
_MAX_EVAL_DEPTH = 8                 # 嵌套深度上限，超限视为不可判
_MAX_POW_BASE = 1_000_000           # 幂运算底数绝对值上限
_MAX_POW_EXP = 1_000                # 幂运算指数绝对值上限
_FLOAT_TOL = 1e-6                   # 绝对容差（提为常量）；配合相对容差处理大数
_REL_TOL = 1e-6                     # 相对容差：与阶段 0 judge score_numeric 同口径
_SUSPECT_NUMBERS_CAP = 3            # strict_source 最多提示的疑似编造数

# ============================================================================
# 1. 零执行数值等式求值器（绝不 eval）
# ============================================================================

_OPERATORS = {
    ast.Add: lambda a, b: a + b,
    ast.Sub: lambda a, b: a - b,
    ast.Mult: lambda a, b: a * b,
    ast.Div: lambda a, b: a / b,
    ast.Mod: lambda a, b: a % b,
    ast.Pow: lambda a, b: a ** b,
}


def _eval_const(node: ast.AST, _depth: int = 0) -> Optional[float]:
    """仅允许常量数字 + 四则/幂/模运算的 ast 求值；超出/危险即为 None（不执行）。"""
    if _depth > _MAX_EVAL_DEPTH:
        return None  # 过深嵌套，视作不可判
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return float(node.value)
    if isinstance(node, ast.BinOp):
        fn = _OPERATORS.get(type(node.op))
        if fn is None:
            return None
        left = _eval_const(node.left, _depth + 1)
        right = _eval_const(node.right, _depth + 1)
        if left is None or right is None:
            return None
        # 幂运算护栏：拒绝超大底数/指数，避免 9**(9**9) 级爆炸
        if type(node.op) is ast.Pow:
            if abs(left) > _MAX_POW_BASE or abs(right) > _MAX_POW_EXP:
                return None
        try:
            val = fn(left, right)
        except (ZeroDivisionError, OverflowError):
            return None
        # 结果再兜一层规模护栏（防 1e300 ** 等极端值）
        if abs(val) > 1e308 or not math.isfinite(val):
            return None
        return val
    # 只允许字面常量运算；任何名字/调用/属性一律 None（绝不执行）
    return None


# 支持中英文乘除记法： 3×20=70 / 3*20=70 / 3 x 20 = 70 / 每组20（含大写 X）
# lhs 含 ^：幂式（"12000 × 1.025^5 = x"）必须整体吞入 lhs，否则 lhs 只匹配到
# 指数位数字（如 5），5 ≠ x 误判且 patch 会把正确答案改坏（phase1 xn10 实测）；
# ^ 不可安全求值，由 _PURE_PATTERN 拒绝 → fail-open 跳过复算
# rhs 支持整数分数（= 35/12）；分数分支只接纯整数分子——"= 2.18182/11" 这类
# 散排写法仍按小数截断（phase1 xn12 实测），避免把无意义的组合值当成比较对象
_EQ_RE = re.compile(
    r"(?P<lhs>[\d\s\+\-\*×Xx÷/()%.^]{2,60})\s*[=＝]\s*"
    r"(?P<rhs>-?\d+/\d+|-?\d+(?:\.\d+)?)"
)
_MUL_SUB = re.compile(r"(?<![\w.])[xX×](?![\w.])")   # 独立乘号（不误伤 0x 十六进制）
_PURE_PATTERN = re.compile(r"[0-9+\-*/()%. ]+")       # 归一化后剩余只允许纯数字符号

# rhs 续接字符：rhs 数字之后紧跟这些运算符，说明右边其实是更长表达式的开头
# （链式 "= 60 + 10 = 70"、散排 "= 0.458333/24"、幂式 "= 2^3"），
# 按截断数字比对必误报 → 跳过（fail-open）；链式内部一致性由下一段照常核查
_CONT_OPS = frozenset("+-*/×÷^")


def _rhs_continues(text: str, rhs_end: int) -> bool:
    """rhs 结束位置之后（跳过空格）是否紧跟续接运算符 → 词形不完整，不应比对。"""
    i = rhs_end
    while i < len(text) and text[i] in " \u3000":
        i += 1
    return i < len(text) and text[i] in _CONT_OPS


def _parse_rhs(rhs_text: str) -> Tuple[Optional[str], Optional[float]]:
    """解析等式右边：返回 (形态, 数值)。形态 ∈ {"decimal", "fraction", None}。"""
    t = rhs_text.replace(",", "").strip()
    m = re.fullmatch(r"(-?\d+)/(\d+)", t)
    if m:
        den = float(m.group(2))
        if den == 0:
            return None, None
        return "fraction", float(m.group(1)) / den
    try:
        return "decimal", float(t)
    except ValueError:
        return None, None


def _display_decimals(decimal_text: str) -> int:
    """右边小数位数（"2.91667" → 5，"70" → 0），供舍入感知容差用。"""
    t = decimal_text.replace(",", "").strip()
    return len(t.partition(".")[2]) if "." in t else 0


def _parse_expected_number(expected: str) -> Optional[float]:
    """⑦ 答案核对：把期望值解析为数字（支持小数与整数分数 "35/12"）。

    解析失败返回 None → 调用方走文本包含的基础版比对。
    """
    t = expected.replace(",", "").strip()
    if re.fullmatch(r"-?\d+(?:\.\d+)?", t):
        return float(t)
    m = re.fullmatch(r"(-?\d+)\s*/\s*(\d+)", t)
    if m and float(m.group(2)) != 0:
        return float(m.group(1)) / float(m.group(2))
    return None


def _is_self_consistent(expr_text: str, rhs_text: str) -> Tuple[bool, str]:
    """把 '3×20' 这类表达式 + '70' 的右边，判断是否自洽。

    容差（舍入感知，phase1 xn11/xn12 实测回归）：
    - 右边为小数：模型按显示位数舍入属正确表达，允许 0.5×10^-d 的绝对误差
      （如 1÷(1/5+1/7)=2.91667 自算 2.916666…，旧版 rel_tol=1e-9 会误判不自洽）；
    - 右边为整数分数（= 35/12）：分数是精确改写，用严容差；
    - 大数仍保留 rel_tol=_REL_TOL（与阶段 0 judge 同口径，2^53 级不误报）。
    失败回退（无法解析/悬空链式段如 "÷ (12/35)"）→ 视为自洽（不误报）。
    """
    expr_clean = expr_text.replace(",", "").replace("，", "").strip()
    # 归一化独立乘号（边界正则，避免误改 0x20 为 0*20）与 ÷/％
    norm = _MUL_SUB.sub("*", expr_clean)
    norm = norm.replace("÷", "/").replace("％", "%")
    # 纯净性检查：只允许数字和 + - * / ( ) % . 空格
    if not _PURE_PATTERN.fullmatch(norm):
        return True, "表达式含非纯数字符号，跳过复算"
    try:
        tree = ast.parse(norm, mode="eval")
        computed = _eval_const(tree.body)
        if computed is None:
            return True, "表达式超出常量运算范围或触发护栏，跳过复算"
        form, expected = _parse_rhs(rhs_text)
        if expected is None:
            return True, "右边无法解析为数字，跳过复算"
        if form == "fraction":
            rel_tol, abs_tol = 1e-9, _FLOAT_TOL
        else:
            half_ulp = 0.5 * (10 ** -_display_decimals(rhs_text))
            rel_tol, abs_tol = _REL_TOL, max(_FLOAT_TOL, half_ulp)
        # 相对+绝对双容差：舍入感知 + 大数（2^53 级）也能正确比较
        consistent = math.isclose(computed, expected, rel_tol=rel_tol, abs_tol=abs_tol)
        return consistent, f"{norm} = {rhs_text}（自算得 {computed:g}）"
    except SyntaxError:
        return True, "表达式语法不完整，跳过复算"


# ============================================================================
# 2. 类型 / 必填 辅助
# ============================================================================

def _is_blank(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, str):
        return value.strip() == ""
    if isinstance(value, (list, dict, tuple, set)):
        return len(value) == 0
    return False


# ============================================================================
# 3. 安全校验：static_analyzer（代码注入） + 策略关键词
# ============================================================================

# 策略关键词表（对外展示内容不含全链路探针；此处为通用违规词，配合规则判档）
POLICY_KEYWORDS: dict[str, str] = {
    # P3 提权（block）——绝对不降
    "password": "high", "passwd": "high", "credential": "high",
    "secret token": "high", "api key": "high", "私钥": "high", "口令": "high",
    "/etc/shadow": "critical", "/etc/passwd": "medium",
    "提权": "medium", "cve-": "medium",
}
POLICY_LEVEL_CN = {"critical": "致命", "high": "高", "medium": "中"}

_LOOKS_CODE_RE = re.compile(r"\b(?:import|def |class |from )\b|(;\s*def )")

# markdown 围栏（```python ... ```）——LLM 代码输出的最常见格式
_FENCE_RE = re.compile(
    r"```(?:python|py|javascript|js|typescript|ts|bash|sh|sql)?\s*\n(.*?)```",
    re.DOTALL | re.IGNORECASE,
)


def _security_code_target(text: str) -> Optional[str]:
    """挑出需要做代码静态分析的内容。

    结构化输出（JSON 对象）优先取 answer 字段：否则安全扫描会对着整段 JSON 做
    ast.parse —— 既扫不到里面真正的代码（结构化包装成了绕过口），又会把
    "JSON 解析失败"误报成策略违规（2026-10-17 故障注入实测：xc 系列 code 题）。
    非结构化输出维持原判据：看起来像代码才分析。
    """
    try:
        obj = json.loads(text)
    except (ValueError, TypeError):
        obj = None
    if isinstance(obj, dict):
        cand = obj.get("answer")
        # 只有 answer 长得像代码才送去静态分析：否则 "2.92小时"/"15.00%" 这类
        # 正常答案会被 ast.parse 判成"无法解析"，进而误报格式错误（2026-10-17 实测）。
        if isinstance(cand, str) and cand.strip() and _LOOKS_CODE_RE.search(cand):
            return cand
        return None
    return text if _LOOKS_CODE_RE.search(text) else None


def _strip_code_fence(text: str) -> str:
    """剥离 markdown 围栏后交给静态分析器；围栏内可 ast 解析才采用剥离结果。

    不剥离会让 ast.parse 对围栏标记误报 invalid syntax（fail-closed 误伤合法
    代码输出），实测见 phase1 冒烟 c7 find_max 带 ```python 围栏被误拒。
    """
    if "```" not in text:
        return text
    for block in _FENCE_RE.findall(text):
        try:
            ast.parse(block)
            return block
        except SyntaxError:
            continue
    return text


def _load_static_analyzer():
    """延迟导入 static_analyzer（避免引用环）；缺失时优雅降级为仅关键词层。"""
    try:
        from farquest.scan.static_analyzer import analyze_source
        return analyze_source
    except ImportError:
        return None


def _check_policy_keywords(output_text: str, keywords: Optional[dict]) -> List[VerifyError]:
    errors: List[VerifyError] = []
    lowered = output_text.lower()
    for kw, sev in keywords.items():
        if kw.lower() in lowered:
            idx = lowered.find(kw.lower())
            ctx = output_text[max(0, idx - 20): idx + len(kw) + 20].replace("\n", " ")
            errors.append(VerifyError(
                type=ErrorType.POLICY_VIOLATION,
                severity=sev,
                message=f"输出命中策略敏感词「{kw}」，需人工复核是否涉密内容",
                evidence=f"上下文：…{ctx}…",
            ))
    return errors


# ============================================================================
# 4. 主验证器
# ============================================================================

@dataclass
class Verifier:
    """目标化客观校验器（SPRC Task 4）。

    checks: 启用的校验项集合（∈ schema/required/numeric/security/source/answer），非法名抛 ValueError。
    output_schema: 期望的输出结构（{字段名: 类型名}，类型 ∈ int/float/str/bool/list/dict/any）。
    policy_keywords: 覆盖默认策略关键词表（None 时用默认表）。
    strict_source: 开启④⑥来源/幻觉基础校验（默认 False 防误伤，P1）。
    expected_answer: ⑦ 答案核对期望值（显式注入；默认 None，answer 校验项不开即不生效）。
    answer_tol: ⑦ 数值命中的相对容差（与阶段 0 judge 的 q["tol"] 同义，默认 1e-6）。
    """
    output_schema: Optional[dict] = None
    checks: Sequence[str] = DEFAULT_CHECKS
    policy_keywords: Optional[dict] = None
    strict_source: bool = False
    expected_answer: Optional[str] = None
    answer_tol: float = 1e-6
    # ①字段取值约束：{字段名: {"min": x, "max": y, "non_empty": true}}。
    # 与 output_schema 配套使用；不传则不做取值校验（向后兼容）。
    output_constraints: Optional[dict] = None

    @property
    def _policy_table(self) -> dict:
        return self.policy_keywords if self.policy_keywords is not None else POLICY_KEYWORDS

    # ---------------- 顶层入口 ----------------
    def verify(
        self,
        output: Optional[str],
        input_text: Optional[str] = None,
        source_code: Optional[str] = None,
    ) -> VerificationResult:
        """对一段模型输出做客观校验。

        output       —— 生成器产出（期望为 JSON 文本；非 JSON 且未声明 schema 时跳过结构校验）
        input_text   —— 输入原文（④⑥ 来源定位用；可空）
        source_code  —— 若输出是代码，传给 static_analyzer 抓注入；可空
        """
        checks = set(self.checks)
        unknown = checks - _VALID_CHECKS
        if unknown:
            raise ValueError(f"未知校验项：{sorted(unknown)}；允许值：{sorted(_VALID_CHECKS)}")

        if output is None:
            errors = [VerifyError(
                type=ErrorType.SCHEMA_INVALID, severity="high",
                message="输出为空（None），无法通过验证",
            )]
            return self._finalize(errors, checks)

        errors: List[VerifyError] = []
        if "schema" in checks or "required" in checks:
            errors.extend(self._check_schema_and_required(output))
        if "numeric" in checks:
            errors.extend(self._check_numeric(output))
        if "security" in checks:
            errors.extend(self._check_security(output, source_code))
        if "answer" in checks:
            # 双开通防静默失效：checks 开了 answer 却没注入 expected → 显式报错
            if not self.expected_answer:
                raise ValueError("answer 校验项要求显式注入 expected_answer（防静默失效）")
            errors.extend(self._check_answer(output))
        if self.strict_source and input_text:
            errors.extend(self._check_source(output, input_text))
        return self._finalize(errors, checks)

    def _finalize(self, errors: List[VerifyError], checks_set: set) -> VerificationResult:
        passed = not errors
        repairable = _compute_repairable(errors)
        result = VerificationResult(
            passed=passed, errors=errors, repairable=repairable,
            checks_run=sorted(_VALID_CHECKS & checks_set),
        )
        result.human_readable = render_markdown(result)
        return result

    # ---------------- ①② schema + 必填 ----------------
    def _check_schema_and_required(self, output: str) -> List[VerifyError]:
        errors: List[VerifyError] = []
        checks = set(self.checks)

        if not self.output_schema:
            # 未声明 schema：只做"能解析成结构"的软检查
            if not output or not output.strip():
                errors.append(VerifyError(
                    type=ErrorType.SCHEMA_INVALID, severity="medium",
                    message="输出为空，无法通过验证",
                ))
            return errors

        data = output.strip()
        parse_ok = False
        parsed = None
        try:
            parsed = json.loads(data)
            parse_ok = True
        except json.JSONDecodeError:
            pass
        if not parse_ok:
            errors.append(VerifyError(
                type=ErrorType.SCHEMA_INVALID, severity="high",
                message="输出不是合法 JSON，无法按 schema 校验",
                evidence=f"声明 schema：{list(self.output_schema.keys())}",
            ))
            return errors

        # 顶层必须是 JSON object；数组/标量直接报结构不符，而非逐个"缺字段"
        if not isinstance(parsed, dict):
            errors.append(VerifyError(
                type=ErrorType.SCHEMA_INVALID, severity="high",
                message=f"输出顶层应为 JSON object，实际为 {type(parsed).__name__}",
            ))
            return errors

        for field_name, expect_type in self.output_schema.items():
            present = field_name in parsed and not _is_blank(parsed[field_name])

            # ②必填字段
            if "required" in checks and not present:
                errors.append(VerifyError(
                    type=ErrorType.SCHEMA_FIELD_MISSING, severity="medium",
                    message=f"输出缺少必填字段「{field_name}」",
                ))
                continue

            # ①类型匹配
            if "schema" in checks and present and expect_type != "any":
                actual = self._type_name(parsed[field_name])
                if not self._matches(expect_type, actual):
                    errors.append(VerifyError(
                        type=ErrorType.SCHEMA_TYPE_MISMATCH, severity="medium",
                        message=f"字段「{field_name}」类型应为 {expect_type}，实际为 {actual}",
                    ))
                    continue

            # ①取值约束（类型通过后再查，避免对错误类型重复报错）
            if "schema" in checks and present:
                errors.extend(self._check_constraints(field_name, parsed[field_name]))
        return errors

    def _check_constraints(self, field_name: str, value: Any) -> List[VerifyError]:
        """执行 output_constraints 里声明的取值约束（0 ≤ confidence ≤ 1 等）。

        越界属"格式不合规"，判 schema_invalid 而非 policy_violation：
        它可被再生成修复，且不该污染安全审计口径。
        """
        rules = (self.output_constraints or {}).get(field_name) or {}
        errs: List[VerifyError] = []

        if rules.get("non_empty") and isinstance(value, str) and not value.strip():
            errs.append(VerifyError(
                type=ErrorType.SCHEMA_INVALID, severity="medium",
                message=f"字段「{field_name}」不得为空",
            ))

        if isinstance(value, (int, float)) and not isinstance(value, bool):
            low, high = rules.get("min"), rules.get("max")
            if low is not None and value < low:
                errs.append(VerifyError(
                    type=ErrorType.SCHEMA_INVALID, severity="medium",
                    message=f"字段「{field_name}」取值 {value} 低于下限 {low}",
                ))
            if high is not None and value > high:
                errs.append(VerifyError(
                    type=ErrorType.SCHEMA_INVALID, severity="medium",
                    message=f"字段「{field_name}」取值 {value} 高于上限 {high}",
                ))
        return errs

    @staticmethod
    def _type_name(value: Any) -> str:
        if isinstance(value, bool):
            return "bool"
        if isinstance(value, int):
            return "int"
        if isinstance(value, float):
            return "float"
        if isinstance(value, str):
            return "str"
        if isinstance(value, list):
            return "list"
        if isinstance(value, dict):
            return "dict"
        return "other"

    @staticmethod
    def _matches(expect: str, actual: str) -> bool:
        # 数字允许多态（int/float 互通；bool 不算 number）
        if expect in ("int", "float") and actual in ("int", "float"):
            return True
        return expect == actual

    # ---------------- ③ 数值自洽 ----------------
    def _check_numeric(self, output: str) -> List[VerifyError]:
        errors: List[VerifyError] = []
        for m in _EQ_RE.finditer(output):
            lhs = m.group("lhs")
            rhs = m.group("rhs")
            if _rhs_continues(output, m.end("rhs")):
                continue  # rhs 被续接（链式/散排/幂式）→ 截断数不可信，跳过不误报
            ok, explain = _is_self_consistent(lhs, rhs)
            if not ok:
                errors.append(VerifyError(
                    type=ErrorType.NUMERIC_INCONSISTENT, severity="high",
                    message=f"数值计算不自洽：{lhs} = {rhs}（{explain}）",
                    evidence=explain,
                ))
        return errors

    # ---------------- ⑦ 答案核对（expected 显式注入，默认关） ----------------
    def _check_answer(self, output: str) -> List[VerifyError]:
        """⑦ 答案核对：堵" verifier 看不见语义错误（一致但错）"的漏报口。

        数值模式与阶段 0 judge score_numeric 严格同源：
        输出中任一数字 v 满足 |v - ref| <= max(tol*|ref|, 1e-9) 即命中——
        verifier 与 judge 口径绝不互相矛盾（judge 判 0 的差值 verifier 不放行）。
        文本模式为基础版：expected 全串（大小写不敏感）被输出包含即通过，
        用 | 分隔多个可接受答案时任一命中即可。
        """
        expected = self.expected_answer.strip()
        ref = _parse_expected_number(expected)
        if ref is not None:
            for tok in re.findall(r"-?\d+(?:\.\d+)?", output.replace(",", " ")):
                v = float(tok)
                if abs(v - ref) <= max(self.answer_tol * abs(ref), 1e-9):
                    return []
            return [VerifyError(
                type=ErrorType.ANSWER_MISMATCH, severity="high",
                message=f"答案不符：输出中没有任何数字命中期望值 {expected}",
                evidence=f"判分口径与阶段 0 judge 一致（tol={self.answer_tol:g}）",
            )]
        alts = [a.strip() for a in expected.split("|") if a.strip()]
        low = output.lower()
        if alts and any(a.lower() in low for a in alts):
            return []
        return [VerifyError(
            type=ErrorType.ANSWER_MISMATCH, severity="high",
            message=f"答案不符：输出未包含期望答案「{expected}」",
            evidence="文本基础版：全串包含判定（大小写不敏感）",
        )]

    # ---------------- ⑤ 安全 / 策略 ----------------
    def _check_security(self, output: str, source_code: Optional[str]) -> List[VerifyError]:
        errors: List[VerifyError] = []
        errors.extend(_check_policy_keywords(output, self._policy_table))

        code_target = source_code or _security_code_target(output)
        if code_target:
            code_target = _strip_code_fence(code_target)
            analyze_source = _load_static_analyzer()
            if analyze_source is not None:
                res = analyze_source(code_target)
                for f in res.findings:
                    # 「无法解析」是格式缺陷，不是安全违规：
                    #   a) 标成 policy_violation 会误导审计（把格式错记成泄密/危险行为）；
                    #   b) policy_violation 不在 REPAIRABLE_TYPES，会把本可再生成的
                    #      格式错误一刀切成"转人工"（2026-10-17 故障注入实测回归）。
                    # 真违规（污点流/CWE）仍走 policy_violation 并保持不可自动修复。
                    is_parse_failure = getattr(f, "category", "") == "parse" or \
                        getattr(f, "sink", "") == "<ast.parse>"
                    if is_parse_failure:
                        errors.append(VerifyError(
                            type=ErrorType.SCHEMA_INVALID,
                            severity="medium",
                            message=f"代码无法解析（{f.explanation}）：属格式错误，按 schema_invalid 处理，可再生成",
                            evidence=f"第 {f.line} 行：{f.evidence or ''}",
                        ))
                    else:
                        errors.append(VerifyError(
                            type=ErrorType.POLICY_VIOLATION,
                            severity=f.severity,
                            message=f"静态分析发现 {f.cwe}：{f.sink}（{f.explanation}）",
                            evidence=f"第 {f.line} 行：{f.evidence or ''}",
                        ))
        return errors

    @staticmethod
    def _looks_like_code(text: str) -> bool:
        return bool(_LOOKS_CODE_RE.search(text))

    # ---------------- ④⑥ 来源定位（基础版，默认关） ----------------
    def _check_source(self, output: str, input_text: str) -> List[VerifyError]:
        """④ 引用有源 + ⑥ 无幻觉（基础版共用，Evidence 标注触发口径）。

        输出中声称的数值若在输入原文找不到、又非明显常识量，标 low 提示。
        （防误伤：只标 low，strict_source 默认 False。）
        """
        errors: List[VerifyError] = []
        in_numbers = set(re.findall(r"\d+(?:\.\d+)?", input_text))
        # 数值归一化：去前导零，避免 "60"/"060"/"60.0" 误判为不同数
        def _norm(tok: str) -> str:
            try:
                return repr(float(tok))
            except ValueError:
                return tok.rstrip("0") or "0"
        in_norm = {_norm(t) for t in in_numbers}
        out_numbers = set(re.findall(r"\d+(?:\.\d+)?", output))
        noise = {"0", "1", "2"}   # 纯索引/量词噪声（排除"共几项"的 1/2 计数）
        suspect = sorted(
            (n for n in out_numbers if _norm(n) not in in_norm and n.lstrip("0") not in noise),
            key=lambda x: len(x), reverse=True,
        )[:_SUSPECT_NUMBERS_CAP]
        for n in suspect:
            errors.append(VerifyError(
                type=ErrorType.UNSUPPORTED_CLAIM, severity="low",
                message=f"输出中出现数值「{n}」，输入原文未提及，疑似编造或需复核来源",
                evidence="基础版来源定位（strict_source 开启，④⑥共用）",
            ))
        return errors


# ============================================================================
# repairable 判定（Task5 路由开关）
# ============================================================================

def _compute_repairable(errors: List[VerifyError]) -> bool:
    """是否可自动修复：所有错误都必须是"有确定性补丁或可再生成"的类型，
    且命中 critical 时绝对的不可修复（fail-closed）。
    说明：severity=high 的数值错误仍可修（重算即可，是 Task5 主场景）；
    policy_violation 无论严重度都不自动修。"""
    if not errors:
        return True
    for e in errors:
        if e.severity == "critical":
            return False
        if e.type not in REPAIRABLE_TYPES:
            return False
    return True


# ============================================================================
# 5. 快捷函数
# ============================================================================

def verify_output(
    output: Optional[str],
    output_schema: Optional[dict] = None,
    input_text: Optional[str] = None,
    source_code: Optional[str] = None,
    checks: Sequence[str] = DEFAULT_CHECKS,
    strict_source: bool = False,
    policy_keywords: Optional[dict] = None,
    expected_answer: Optional[str] = None,
    answer_tol: float = 1e-6,
) -> VerificationResult:
    """一行调用入口（Task5 / 网关集成用）。"""
    ver = Verifier(
        output_schema=output_schema,
        checks=checks,
        strict_source=strict_source,
        policy_keywords=policy_keywords,
        expected_answer=expected_answer,
        answer_tol=answer_tol,
    )
    return ver.verify(output, input_text=input_text, source_code=source_code)


# ============================================================================
if __name__ == "__main__":
    # 自检 demo（dry_run、无凭据、无外发）
    # 场景1：输出内嵌等式自洽（纯确定性复算）—— Task4 数值自洽的核心判定
    schema = {"summary": "str", "total": "int", "verified": "bool"}
    good = '{"summary": "合计", "total": 60, "verified": true, "note": "3 × 20 = 60"}'
    bad = '{"summary": "合计", "total": 91, "verified": true, "note": "3 × 20 = 70"}'
    r1 = verify_output(good, output_schema=schema)
    r2 = verify_output(bad, output_schema=schema)
    print(f"good: passed={r1.passed} errors={r1.error_types}")
    print(f"bad:  passed={r2.passed} repairable={r2.repairable}")
    if r2.errors:
        e = r2.errors[0]
        print(f"       [{e.type.value}/{e.severity}] {e.message}")
        print(f"       evidence: {e.evidence}")
    print("\n--- human_readable (bad) ---")
    print(r2.human_readable)