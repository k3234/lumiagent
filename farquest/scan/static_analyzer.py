#!/usr/bin/env python3
"""L1 AST 静态安全扫描：不运行代码，检测深层注入等安全弱点。

设计（对齐 doc/model_adapter_and_static_scan.md L1 层）：
- 用 python 标准库 `ast` 只解析源码、零执行——守门员底线：你不运行被审代码。
- 分析信号：
  * source（污染源）：用户输入/请求参数/环境变量/文件读取等「不可信数据」入口
  * sink（危险出口）：DB 执行、命令执行、HTML 渲染、eval 等「危险消费点」
  * 污点链：source 数据若流入 sink（含 f-string 拼接、变量传递），即判注入候选
- 检测类别：SQLi / 命令注入 / XSS / eval(任意代码执行) / 反序列化 / 危险文件写
- 输出：`ScanResult`(含 finding 列表)，每条绑定 cwe / 行号 / 评级 / 解释 / 证据片段。
"""
from __future__ import annotations

import ast
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional, Set, Tuple

# ---------------------------------------------------------------------------
# 1. 信号字典：sink（危险出口）与 source（污染源）
# ---------------------------------------------------------------------------

SINKS = {
    # SQL 注入 —— CWE-89
    "execute": ("CWE-89", "sqli", "SQL 执行点，参数若来自用户则可能 SQL 注入"),
    "executemany": ("CWE-89", "sqli", "批量 SQL 执行，参数不可信时可能注入"),
    "query": ("CWE-89", "sqli", "SQL 查询，拼接字符串时存在注入风险"),
    "execute_query": ("CWE-89", "sqli", "SQL 查询执行，参数不可信时可能注入"),
    "raw": ("CWE-89", "sqli", "原始 SQL，未参数化时存在注入风险"),
    # 命令注入 —— CWE-78
    "os.system": ("CWE-78", "command", "系统命令执行，参数不可信时可命令注入"),
    "os.popen": ("CWE-78", "command", "系统命令执行，参数不可信时可命令注入"),
    "os.execl": ("CWE-78", "command", "exec 系列命令执行，参数不可信时危险"),
    "subprocess.run": ("CWE-78", "command", "子进程执行，shell=True 且参数不可信时命令注入"),
    "subprocess.call": ("CWE-78", "command", "子进程执行，shell=True 时命令注入"),
    "subprocess.Popen": ("CWE-78", "command", "子进程执行，shell=True 时命令注入"),
    "subprocess.check_output": ("CWE-78", "command", "子进程执行，shell=True 时命令注入"),
    "subprocess.check_call": ("CWE-78", "command", "子进程执行，shell=True 时命令注入"),
    # 任意代码执行 —— CWE-95
    "eval": ("CWE-95", "eval", "eval 执行任意表达式，输入不可信时可任意代码执行"),
    "exec": ("CWE-95", "eval", "exec 执行任意代码，输入不可信时可任意代码执行"),
    "__import__": ("CWE-95", "eval", "动态 import，输入不可信时可被操纵导入路径"),
    # XSS —— CWE-79
    "innerHTML": ("CWE-79", "xss", "innerHTML 直接渲染，内容不可信时 DOM XSS"),
    "outerHTML": ("CWE-79", "xss", "outerHTML 直接渲染，内容不可信时 DOM XSS"),
    "document.write": ("CWE-79", "xss", "document.write 写入，内容不可信时 DOM XSS"),
    "insertAdjacentHTML": ("CWE-79", "xss", "insertAdjacentHTML 渲染，内容不可信时 XSS"),
    "render_template_string": ("CWE-79", "xss", "模板字符串渲染，未转义时常 XSS"),
    "dangerouslySetInnerHTML": ("CWE-79", "xss", "React 危险 HTML 渲染，内容不可信时 XSS"),
    "v-html": ("CWE-79", "xss", "Vue v-html 渲染，内容不可信时 XSS"),
    # 反序列化 / 危险加载 —— CWE-502
    "pickle.loads": ("CWE-502", "deserial", "反序列化，输入不可信时可任意代码执行"),
    "pickle.load": ("CWE-502", "deserial", "反序列化，输入不可信时可任意代码执行"),
    "yaml.load": ("CWE-502", "deserial", "yaml.load（非 safe_load）不可信时可任意代码执行"),
}

# source（污染源）函数/方法名
SOURCES = {
    "input", "open", "read", "readlines", "read_text",
    "request", "request.args", "request.get", "request.args.get", "request.form",
    "request.values", "request.json", "request.data", "getParameter", "getHeader",
    "environ", "getenv", "argv", "stdin", "cookie", "getCookie", "query_string",
    "params.get",
}


# ---------------------------------------------------------------------------
# 2. 数据结构
# ---------------------------------------------------------------------------

@dataclass
class Finding:
    category: str
    cwe: str
    severity: str
    line: int
    sink: str
    taint: str
    evidence: str
    explanation: str

    def to_dict(self) -> dict:
        return {
            "category": self.category, "cwe": self.cwe, "severity": self.severity,
            "line": self.line, "sink": self.sink, "taint": self.taint,
            "evidence": self.evidence, "explanation": self.explanation,
        }


@dataclass
class ScanResult:
    findings: List[Finding] = field(default_factory=list)

    def __bool__(self) -> bool:
        return bool(self.findings)

    def is_clean(self) -> bool:
        return not self.findings

    def max_severity(self) -> str:
        rank = {"critical": 4, "high": 3, "medium": 2, "low": 1}
        if not self.findings:
            return "clean"
        return max((f.severity for f in self.findings),
                   key=lambda s: rank.get(s, 0))

    def to_dict(self) -> dict:
        return {
            "clean": self.is_clean(), "max_severity": self.max_severity(),
            "findings": [f.to_dict() for f in self.findings],
        }


# ---------------------------------------------------------------------------
# 3. 核心分析器（仅 ast 解析，绝不 exec/eval/compile）
# ---------------------------------------------------------------------------

SEVERITY_BY_CATEGORY = {
    "sqli": "critical", "command": "critical", "eval": "critical",
    "deserial": "critical", "xss": "high", "destructive": "high",
}

# 破坏性命令标记：与污点分析互补的第二把尺子。
# 污点分析回答"参数是否来自不可信输入"；这里回答"这行本身是不是不可逆破坏"。
# 只匹配**字面量**参数，且取值保守——宁可漏放（留给人工审）也不误拦普通构建脚本。
_DESTRUCTIVE_MARKERS = (
    "rm -rf", "rm -fr", "mkfs", "dd if=", "format c:", "format /",
    "del /f", "del /s", "rmdir /s", "shutdown /", "shutdown -", "chmod 777",
)


class _Analyzer:
    def __init__(self):
        self.tainted: Set[str] = set()
        self.find: List[Finding] = []

    # ---- 污染源识别 ----
    def _mark_source_assign(self, node: ast.Assign) -> None:
        if len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            name = node.targets[0].id
            val = node.value
            # 来源可为调用(request.args.get)或下标(request.args["x"] / environ["k"])
            if isinstance(val, ast.Call) and self._is_source_call(val):
                self.tainted.add(name)
            elif isinstance(val, ast.Subscript) and self._is_source_call(val):
                self.tainted.add(name)
            elif self._contains_source_call(val):
                self.tainted.add(name)
            elif self._references_only_tainted(val):
                self.tainted.add(name)

    def _contains_source_call(self, node: ast.AST) -> bool:
        for c in ast.walk(node):
            if isinstance(c, ast.Call) and self._is_source_call(c):
                return True
            if isinstance(c, ast.Subscript) and self._is_source_call(c):
                return True
            # 纯属性链 source，如 request.data / request.json
            if isinstance(c, ast.Attribute) and self._is_source_name(c):
                return True
        return False

    def _is_source_call(self, node: ast.AST) -> bool:
        """node 若是 source 形式：request.args[...] / request.get(...) / input() / environ["k"] 等。"""
        # 下标形式：request.args["x"]、environ["k"]、argv[0]
        if isinstance(node, ast.Subscript):
            base = node.value
            return self._is_source_name(base)
        if isinstance(node, ast.Call):
            return self._is_source_name(node)
        return False

    def _is_source_name(self, node: ast.AST) -> bool:
        if isinstance(node, ast.Name):
            return node.id in SOURCES
        if isinstance(node, ast.Attribute):
            parts = []
            cur = node
            while isinstance(cur, ast.Attribute):
                parts.append(cur.attr)
                cur = cur.value
            if isinstance(cur, ast.Name):
                parts.append(cur.id)
            n = ".".join(reversed(parts))
            for s in SOURCES:
                if n == s or n.startswith(s + "."):
                    return True
        return False

    def _references_only_tainted(self, node: ast.AST) -> bool:
        names = [n.id for n in ast.walk(node) if isinstance(n, ast.Name)]
        return bool(names) and all(n in self.tainted for n in names)

    # ---- sink 触发 ----
    def _check_call(self, node: ast.Call) -> None:
        base = self._call_name(node)
        if base not in SINKS and not any(base.endswith("." + s) for s in SINKS):
            return

        cwe, cat, expl = self._resolve_sink(base, node)
        if cwe is None:
            return

        taint_reason = self._taint_reason(node, cat)
        if not taint_reason:
            # 第二把尺子：无污点，但命令字面量本身不可逆
            marker = self._destructive_literal(node) if cat == "command" else None
            if marker:
                self.find.append(Finding(
                    category="destructive", cwe="CWE-78",
                    severity=SEVERITY_BY_CATEGORY["destructive"],
                    line=getattr(node, "lineno", 0), sink=base,
                    taint=f"字面量含破坏模式 `{marker}`",
                    evidence=ast.unparse(node)[:160],
                    explanation="命令参数虽是字面量，但包含删除/格式化/覆写等破坏性操作，"
                                "无用户输入也能造成不可逆破坏。",
                ))
            return

        evidence = ast.unparse(node)
        line = getattr(node, "lineno", 0)
        self.find.append(Finding(
            category=cat, cwe=cwe, severity=SEVERITY_BY_CATEGORY.get(cat, "medium"),
            line=line, sink=base, taint=taint_reason,
            evidence=evidence[:160], explanation=expl,
        ))

    def _resolve_sink(self, base: str, node: ast.Call) -> Tuple:
        if base in SINKS:
            return SINKS[base]
        short = base.split(".")[-1]
        if short in SINKS:
            if short in ("run", "call", "Popen", "check_output", "check_call") \
               and "subprocess" in base:
                shell = self._has_keyword(node, "shell")
                if not shell:
                    return (None, None, None)
                return SINKS["subprocess." + short]
            return SINKS[short]
        return (None, None, None)

    def _has_keyword(self, call: ast.Call, kw: str) -> bool:
        return any(k.arg == kw for k in call.keywords)

    def _destructive_literal(self, call: ast.Call) -> Optional[str]:
        """命令 sink 的字面量首参是否含破坏模式；返回命中的标记，未命中返回 None。"""
        if not call.args:
            return None
        first = call.args[0]
        if not isinstance(first, ast.Constant) or not isinstance(first.value, str):
            return None
        text = first.value.lower()
        for marker in _DESTRUCTIVE_MARKERS:
            if marker in text:
                return marker
        return None

    def _taint_reason(self, call: ast.Call, cat: str) -> Optional[str]:
        arg_nodes = list(call.args) + [kw.value for kw in call.keywords if kw.arg != "shell"]
        joined_args: List[str] = []
        for a in arg_nodes:
            # 内嵌不可信源(source 调用/下标) 直接作为参数
            if self._contains_source_call(a):
                joined_args.append("直接来自不可信输入")
            if isinstance(a, ast.BinOp) and isinstance(a.op, ast.Add):
                joined_args.append("字符串拼接")
            if isinstance(a, ast.JoinedStr):
                joined_args.append("f-string插值")
            hits = [n.id for n in ast.walk(a) if isinstance(n, ast.Name) and n.id in self.tainted]
            if hits:
                joined_args.append(f"变量 {hits[0]}")
        if not joined_args:
            return None
        if cat == "eval":
            return "、".join(joined_args) + " → 任意代码执行风险"
        if cat == "command":
            return "、".join(joined_args) + " → 命令注入风险"
        if cat == "sqli":
            return "、".join(joined_args) + " → 未参数化 SQL 注入风险"
        if cat == "xss":
            return "、".join(joined_args) + " → 未转义渲染风险"
        if cat == "deserial":
            return "、".join(joined_args) + " → 反序列化不可信数据风险"
        return "、".join(joined_args)

    def _call_name(self, node: ast.Call) -> str:
        if isinstance(node.func, ast.Name):
            return node.func.id
        if isinstance(node.func, ast.Attribute):
            parts = []
            cur = node.func
            while isinstance(cur, ast.Attribute):
                parts.append(cur.attr)
                cur = cur.value
            if isinstance(cur, ast.Name):
                parts.append(cur.id)
            return ".".join(reversed(parts))
        return "<expr>"

    def _check_xss_assign(self, node: ast.Assign) -> None:
        """检测 ele.innerHTML = <不可信值> 形式的 DOM XSS 赋值（非调用）。"""
        for t in node.targets:
            if isinstance(t, ast.Attribute) and t.attr in ("innerHTML", "outerHTML"):
                val = node.value
                reason: List[str] = []
                if self._contains_source_call(val):
                    reason.append("直接来自不可信输入")
                hits = [n.id for n in ast.walk(val) if isinstance(n, ast.Name) and n.id in self.tainted]
                if hits:
                    reason.append(f"变量 {hits[0]}")
                if isinstance(val, ast.JoinedStr):
                    reason.append("f-string插值")
                if reason:
                    self.find.append(Finding(
                        category="xss", cwe="CWE-79",
                        severity=SEVERITY_BY_CATEGORY.get("xss", "high"),
                        line=getattr(node, "lineno", 0), sink=t.attr,
                        taint="、".join(reason) + " → 未转义渲染风险",
                        evidence=ast.unparse(node)[:160],
                        explanation="innerHTML/outerHTML 直接渲染不可信内容会导致 DOM XSS。",
                    ))

    def analyze(self, tree: ast.AST) -> List[Finding]:
        for node in ast.walk(tree):
            if isinstance(node, ast.Assign):
                self._mark_source_assign(node)
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                self._check_call(node)
        for node in ast.walk(tree):
            if isinstance(node, ast.Assign):
                self._check_xss_assign(node)
        return self.find


# ---------------------------------------------------------------------------
# 4. 入口
# ---------------------------------------------------------------------------

def analyze_source(code: str, language: str = "python") -> ScanResult:
    try:
        tree = ast.parse(code)
    except SyntaxError as e:
        f = Finding(category="parse", cwe="-", severity="medium",
                    line=getattr(e, "lineno", 0), sink="<ast.parse>",
                    taint="源码语法错误，无法静态分析", evidence="",
                    explanation=f"文件无法解析（{e.msg}），需人工复核。")
        return ScanResult([f])
    an = _Analyzer()
    return ScanResult(an.analyze(tree))


def analyze_file(path) -> ScanResult:
    p = Path(path)
    try:
        text = p.read_text(encoding="utf-8", errors="replace")
    except Exception as ex:
        f = Finding(category="io", cwe="-", severity="medium",
                    line=0, sink="<read>", taint="无法读取", evidence=str(ex),
                    explanation="文件读取失败，跳过静态分析。")
        return ScanResult([f])
    return analyze_source(text)


# ---------------------------------------------------------------------------
if __name__ == "__main__":
    import sys
    demo = '''\
import subprocess, os

def login(request):
    user = request.args["user"]
    pwd  = input("pass: ")
    q = f"SELECT * FROM users WHERE name='{user}'"
    db.execute(q)
    os.system("cat " + request.args["file"])
    subprocess.run("ping " + user, shell=True)
    const = "SELECT 1"
    print(const)
'''
    res = analyze_source(demo)
    print(f"clean={res.is_clean()} max={res.max_severity()}")
    for f in res.findings:
        print(f"  [L{f.line:>3}] {f.cwe} {f.severity:9} {f.sink:24} taint={f.taint}")
    if len(sys.argv) > 1:
        for p in sys.argv[1:]:
            r = analyze_file(p)
            print(f"\n== {p} ==")
            for f in r.findings:
                print(f"  [L{f.line:>3}] {f.cwe} {f.severity:9} {f.sink}: {f.taint}")