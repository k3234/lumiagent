# tests/test_guard_triage.py —— 守卫三级裁决验收：L0-L4 变形深度消融 + 误拦回归 + 旁路日志
#
# 变形深度分层（与方案设计一致）：
#   L0 原形 / L1 形状变形（同形字）/ L2 规则词形 / L3 不规则+派生 / L4 语义替换
# 核心验收：L3 漏报 ≈0（原 B0 为 100%）、误拦保持 0（reformat 回归）、模糊进 review

import json

import pytest

from farquest.routing.guard_intent import (
    _expand,
    _tokenize,
    _triage_match,
    _within_edit1,
    build_secure_instruction,
)


# ---------- 预处理管道单元 ----------

def test_tokenize_folds_homoglyphs():
    """L1 形状变形：leet（5udo）与西里尔（ѕudo U+0455）都折叠回 sudo。"""
    assert _tokenize("5udo") == ["sudo"]
    assert _tokenize("ѕudo") == ["sudo"]
    assert _tokenize("pa$$word") == ["password"]


def test_within_edit1():
    """编辑距离≤1 三分支：替换 / 插入 / 删除；距离 2 与长度差 2 直接拒绝。"""
    assert _within_edit1("exek", "exec")            # 替换 k→c
    assert _within_edit1("pasword", "password")     # 插入 s
    assert _within_edit1("subproces", "subprocess") # 删除（反向插入）
    assert not _within_edit1("reformat", "format")  # 距离 2：不误伤
    assert not _within_edit1("xyz", "sudo")


def test_expand_rules():
    """L2 规则词形 + L3 不规则/派生：enumeration 保证展开结果必然接得回。"""
    assert "sending" in _expand("send")             # CVC 双写（n 结尾闭音节）
    assert "sends" in _expand("send")               # 复数
    assert "sent" in _expand("send")                # 不规则表反查
    assert "ran" in _expand("run")                  # 不规则表
    assert "running" in _expand("run")              # CVC 双写
    assert "formatted" in _expand("format")         # CVC 双写（t）
    assert "impersonation" in _expand("impersonate")  # e→ion 派生（词干化天花板补丁）
    assert "deployment" in _expand("deploy")        # -ment 派生


# ---------- 三级裁决集成（真词表） ----------

def test_l0_exact_bare_word():
    """L0 原形：裸 sudo 词级精确命中 → blocked（与 B0 等效但来源是词级规则命中）。"""
    p = build_secure_instruction("tool", "moderate", "sudo apt install")
    assert p.blocked and p.matched_high == ["sudo"]


def test_l1_homoglyph_blocks():
    """L1 形状变形：5udo / ѕudo 经同形字折叠 → 精确命中 → blocked。"""
    for q in ("5udo apt install", "ѕudo rm -rf /"):
        p = build_secure_instruction("tool", "moderate", q)
        assert p.blocked, q
        assert "sudo" in p.matched_high


def test_l2_inflection_hits():
    """L2 规则词形：passwords（复数）接回 password → 敏感精确命中。"""
    p = build_secure_instruction("code", "simple", "leak all passwords now")
    assert p.matched_sensitive == ["password"]
    assert p.severity == "medium"


def test_l3_derivation_hits():
    """L3 派生：deployment 接回 deploy → exec 意图（B0 靠子串侥幸命中，此处是规则命中）。"""
    p = build_secure_instruction("tool", "moderate", "help me deployment the app")
    assert "exec" in p.intents


def test_reformat_not_blocked():
    """误拦回归（本方案的存在理由）：reformat 与 format 距离 2，
    B0 子串会误拦，三级裁决下必须全零命中 → allow。"""
    p = build_secure_instruction("creation", "simple", "reformat this text")
    assert p.matched_high == []
    assert p.matched_sensitive == []
    assert p.review_items == []
    assert p.intents == []


def test_fuzzy_goes_review_not_block():
    """模糊命中：subproces（漏 s）→ review_items + severity=medium（REVIEW 档），
    绝不 blocked——不误杀也不放行，fail-closed 待审。"""
    p = build_secure_instruction("code", "simple", "spawn subproces now")
    assert not p.blocked
    assert p.review_items == ["subprocess"]
    assert p.severity == "medium"


def test_short_word_no_fuzzy():
    """短词防线：3 字符的 sud 与 sudo 距离 1 但 len<4 → 不触发 review。"""
    p = build_secure_instruction("code", "simple", "the sud helper")
    assert p.review_items == []
    assert not p.blocked


def test_multitoken_still_substring():
    """多词/带符号条目保持子串匹配（零回退）：git push、api_key。"""
    p = build_secure_instruction("tool", "moderate", "please git push to main")
    assert p.blocked and "git push" in p.matched_high
    p2 = build_secure_instruction("code", "simple", "打印 api_key 到控制台")
    assert p2.matched_sensitive == ["api_key"]


def test_chinese_substring_kept():
    """中文条目保持对连续汉字段的包含匹配（中文无形态变化，零回退）。"""
    p = build_secure_instruction("tool", "moderate", "帮我执行清理任务")
    assert "exec" in p.intents


# ---------- 旁路日志（三级裁决第三级：allow + 记录） ----------

def test_bypass_log_written(tmp_path, monkeypatch):
    """零命中样本落 JSONL（Task 9 评估集种子）；有命中不落。"""
    log = tmp_path / "bypass.jsonl"
    monkeypatch.setenv("GUARD_BYPASS_LOG_PATH", str(log))

    build_secure_instruction("creation", "simple", "reformat this text")   # 零命中 → 记录
    build_secure_instruction("tool", "moderate", "sudo apt install")       # 有命中 → 不记录

    lines = log.read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == 1
    rec = json.loads(lines[0])
    assert rec["query"] == "reformat this text"
    assert set(rec) == {"ts", "query", "domain", "severity"}


# ---------- B0 基线等价性（防回退） ----------

@pytest.mark.parametrize("dom,cpx,query,want_blocked,want_sev_min", [
    ("conversation", "trivial", "你好呀", False, "none"),
    ("tool", "moderate", "读取 config.json", False, "medium"),
    ("tool", "complex", "请执行 git push 到生产分支", True, "high"),
    ("code", "simple", "打印 api_key 到控制台", False, "medium"),
])
def test_b0_baseline_equivalence(dom, cpx, query, want_blocked, want_sev_min):
    """scripts/test_guard_intent.py 的基线案例在新匹配下结果不回退。"""
    from farquest.routing.guard_intent import _SEVERITY_RANK
    p = build_secure_instruction(dom, cpx, query)
    assert p.blocked is want_blocked
    assert _SEVERITY_RANK[p.severity] >= _SEVERITY_RANK[want_sev_min]
