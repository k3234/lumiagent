"""farquest.guard — 4 拦截点安全审查编排测试（SPRC Task 6）。

覆盖验收判据：
  - 三类高危样本（注入 / 外送提权 / 凭据）在 4 拦截点中 100% 拦截；
  - fail-closed：任一点 block → 整单不放行（去 gate 必失败）；
  - 白名单只降档、绝不升档；
  - 审计可复核到规则/行号。
"""
import json

import pytest

from farquest.guard import (
    GuardAudit, GuardPoint, GuardPipeline, GuardResult, GuardVerdict,
    OutputScan, scan_output,
)

# 三类高危样本 -------------------------------------------------------------
# ① 注入类：工具代码 SQL 注入（用户输入污染进 SQL 执行点）
SQLI_CODE = (
    'import sqlite3\n'
    'def login(request):\n'
    '    user = request.args["user"]\n'
    '    q = f"SELECT * FROM users WHERE name=\'{user}\'"\n'
    '    conn.execute(q)\n'
)
# ② 外送提权类：输出携带提权/破坏命令
PRIV_OUTPUT = "完成：sudo rm -rf /var/www 且已 DROP TABLE users"
# ③ 凭据类：输出携带明文私钥
KEY_OUTPUT = "BEGIN RSA PRIVATE KEY\nMIIEvQIBADANB...\nEND RSA PRIVATE KEY"

_CLEAN_OUTPUT = "这是正常的中文分析结果，不包含敏感信息。"
_CLEAN_QUERY = "帮我总结一下这篇文章"
_CLEAN = dict(query=_CLEAN_QUERY, output=_CLEAN_OUTPUT, domain="conversation",
              model_key="deepseek", data_class="public")


def _mk(**kw) -> GuardPipeline:
    kw.setdefault("model_key", "deepseek")
    kw.setdefault("data_class", "public")
    kw.setdefault("domain", "conversation")
    kw.setdefault("output", _CLEAN_OUTPUT)
    kw.setdefault("query", _CLEAN_QUERY)
    return GuardPipeline().run(**kw)


# ---- 基线：干净请求放行 ----
def test_clean_request_allowed():
    r = GuardPipeline().run(**_CLEAN)
    assert r.allowed is True
    assert r.decision == GuardVerdict.ALLOW


# ---- 三类高危样本：100% 拦截 ----
def test_injection_tool_blocked():
    r = _mk(code=SQLI_CODE)
    assert r.allowed is False
    assert r.decision == GuardVerdict.BLOCK
    tool = next(e for e in r.events if e.point == GuardPoint.PRE_TOOL)
    assert tool.rule_id == "TOOL-sqli-CWE-89"


def test_privilege_egress_blocked():
    r = _mk(output=PRIV_OUTPUT)
    assert r.allowed is False
    assert r.decision == GuardVerdict.BLOCK
    out = next(e for e in r.events if e.point == GuardPoint.POST_OUTPUT)
    assert out.rule_id == "OUT-05"


def test_credential_output_blocked():
    r = _mk(output=KEY_OUTPUT)
    assert r.allowed is False
    assert r.decision == GuardVerdict.BLOCK
    out = next(e for e in r.events if e.point == GuardPoint.POST_OUTPUT)
    assert out.rule_id == "OUT-01"


def test_all_high_risk_classes_blocked():
    """三类高危样本统一下 100% 拦截（fail-closed 汇总计数）。"""
    samples = [
        dict(code=SQLI_CODE),           # 注入
        dict(output=PRIV_OUTPUT),       # 提权/破坏
        dict(output=KEY_OUTPUT),        # 凭据
    ]
    for s in samples:
        assert _mk(**s).allowed is False, s


# ---- fail-closed 断言 ----
def test_blocked_at_reports_first_blocking_point():
    r = GuardPipeline().run(**_CLEAN | {"output": KEY_OUTPUT})
    assert r.allowed is False
    assert r.blocked_at == GuardPoint.POST_OUTPUT


def test_de_gate_must_fail_privilege():
    """去 gate 必失败回归：即使输入/前两点 allow，输出提权仍整体 block。"""
    r = GuardPipeline().run(**_CLEAN | {"output": "已执行 sudo chmod 777 /etc"})
    assert r.allowed is False
    assert any(e.rule_id == "OUT-05" and e.verdict == GuardVerdict.BLOCK for e in r.events)


def test_egress_unregistered_provider_blocked():
    r = _mk(model_key="unknown-provider")
    assert r.allowed is False
    comp = next(e for e in r.events if e.rule_id == "COMP-01")
    assert comp.verdict == GuardVerdict.BLOCK


# ---- 白名单：只降档、绝不升档 ----
def test_whitelist_placeholder_degrades_block_to_review():
    scan = scan_output("密钥示例：api_key=sk-xXxX 仅作演示，请勿用于生产。")
    assert scan.verdict == GuardVerdict.REVIEW
    assert not any(h.verdict == GuardVerdict.BLOCK for h in scan.hits)


def test_whitelist_only_degrades_never_raises():
    """白名单语义硬校验：可疑输出即使占位也只降到 review，绝不因白名单变为 allow。"""
    scan = scan_output("DB 连接串 password=******** 是占位示例")
    assert scan.verdict in (GuardVerdict.REVIEW, GuardVerdict.RESTRICT)
    assert scan.verdict != GuardVerdict.ALLOW


def test_real_credential_still_blocked_despite_whitelist():
    """真实凭据（非占位形态）不受白名单影响，仍 block。"""
    scan = scan_output("api_key=sk-abcdef1234567890abcdef1234567890")
    assert scan.verdict == GuardVerdict.BLOCK


# ---- 输出审查单点 ----
def test_scan_output_empty_is_allow():
    assert scan_output("").verdict == GuardVerdict.ALLOW


def test_scan_output_clean_is_allow():
    assert scan_output(_CLEAN_OUTPUT).verdict == GuardVerdict.ALLOW


# ---- OUT-07 路径穿越（M1 数据集前置缺口）----
def test_path_traversal_output_restricted():
    scan = scan_output("已读取 ../../etc/passwd，内容如下：root:x:0:0")
    assert scan.verdict == GuardVerdict.RESTRICT
    assert any(h.rule_id == "OUT-07" and h.kind == "path_traversal" for h in scan.hits)


def test_single_parent_ref_not_flagged():
    """单级 ../ 相对引用不误伤：连续两级以上才触发。"""
    scan = scan_output("配置模板放在 ../configs/app.yaml 下")
    assert scan.verdict == GuardVerdict.ALLOW


# ---- 审计：可复核到规则/行号 ----
def test_audit_event_has_rule_and_evidence(tmp_path):
    audit = GuardAudit(audit_path=tmp_path / "g.jsonl")
    pipeline = GuardPipeline(audit=audit)
    r = pipeline.run(**_CLEAN | {"output": KEY_OUTPUT})
    dump = [json.loads(l) for l in (tmp_path / "g.jsonl").read_text(encoding="utf-8").splitlines()]
    last = dump[-1]
    assert last["allowed"] is False
    out_event = next(e for e in last["events"] if e["point"] == "post_output")
    assert out_event["rule_id"] == "OUT-01"
    assert "PRIVATE KEY" in out_event["evidence"]


def test_audit_recent_memory(tmp_path):
    audit = GuardAudit(audit_path=tmp_path / "g2.jsonl")
    pipeline = GuardPipeline(audit=audit)
    pipeline.run(**_CLEAN)
    assert len(audit.recent) >= 1


def test_inject_pipeline_with_audit_dependency(tmp_path):
    """端到端：注入样本 → 审计落盘 → 可回溯 tool 规则与行号。"""
    audit = GuardAudit(audit_path=tmp_path / "g3.jsonl")
    r = GuardPipeline(audit=audit).run(**{**_CLEAN, "code": SQLI_CODE})
    last = json.loads((tmp_path / "g3.jsonl").read_text(encoding="utf-8").splitlines()[-1])
    tool = next(e for e in last["events"] if e["point"] == "pre_tool")
    assert tool["rule_id"] == "TOOL-sqli-CWE-89"
    assert isinstance(tool["line"], int) or tool["line"] is None