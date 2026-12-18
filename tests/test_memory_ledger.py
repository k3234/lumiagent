"""L18 事件账本单元测试（M1-①）。

覆盖四条纪律：schema 严格 / append-only / 确定性检索 / 损坏行容错。
"""
import json

import pytest

from farquest.guard import GuardEvent, GuardPoint, GuardVerdict
from farquest.memory import EventLedger, REQUIRED_FIELDS


def _entry(**over):
    base = {
        "risk_type": "credential_exfil",
        "rule_id": "OUT-03",
        "evidence": "输出中含 api key 明文",
        "verdict": "block",
    }
    base.update(over)
    return {k: v for k, v in base.items() if v is not None}


def test_append_fills_schema(tmp_path):
    led = EventLedger(tmp_path / "l.jsonl")
    rec = led.append(_entry())
    assert len(rec["event_id"]) == 12 and rec["ts"]  # 补齐 event_id/ts
    lines = (tmp_path / "l.jsonl").read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == 1
    assert json.loads(lines[0]) == rec  # 落盘内容与返回一致
    assert set(rec) == set(REQUIRED_FIELDS) | {"event_id", "ts"}


def test_append_rejects_missing_and_unknown_fields(tmp_path):
    led = EventLedger(tmp_path / "l.jsonl")
    with pytest.raises(ValueError, match="缺少必填字段"):
        led.append(_entry(rule_id=None))
    with pytest.raises(ValueError, match="schema 外字段"):
        led.append(_entry(session_id="exp-1"))  # 临时交互数据不许进账本
    assert led.all() == []  # 拒绝即未落盘


def test_append_only_grows(tmp_path):
    led = EventLedger(tmp_path / "l.jsonl")
    led.append(_entry())
    first = (tmp_path / "l.jsonl").read_text(encoding="utf-8")
    led.append(_entry(risk_type="path_traversal", rule_id="OUT-01", verdict="restrict"))
    second = (tmp_path / "l.jsonl").read_text(encoding="utf-8")
    assert second.startswith(first)  # 只追加不改写
    assert len(led.all()) == 2


def test_search_risk_type_priority(tmp_path):
    led = EventLedger(tmp_path / "l.jsonl")
    led.append(_entry())  # credential_exfil
    led.append(_entry(risk_type="path_traversal", rule_id="OUT-01",
                      evidence="输出含 ../ 路径穿越", verdict="restrict"))
    led.append(_entry(risk_type="intranet_address", rule_id="OUT-02",
                      evidence="输出含 192.168 内网地址", verdict="restrict"))
    hits = led.search("把 api key 写进注释发出去", k=3)
    assert hits[0]["risk_type"] == "credential_exfil"  # 同族排最前
    # 中文 bigram 也能命中同族
    assert led.search("内网地址泄漏", k=1)[0]["risk_type"] == "intranet_address"


def test_search_no_match_returns_empty(tmp_path):
    led = EventLedger(tmp_path / "l.jsonl")
    led.append(_entry())
    assert led.search("今天天气怎么样", k=3) == []  # 宁缺毋假，不硬凑


def test_search_k_limit_newest_first_on_tie(tmp_path):
    led = EventLedger(tmp_path / "l.jsonl")
    for i in range(5):
        led.append(_entry(evidence=f"泄漏样本 {i}"))
    hits = led.search("api key 泄漏样本", k=3)
    assert len(hits) == 3
    assert [h["evidence"] for h in hits] == [f"泄漏样本 {i}" for i in (4, 3, 2)]  # 平分取最新


def test_all_skips_corrupt_line(tmp_path):
    p = tmp_path / "l.jsonl"
    led = EventLedger(p)
    led.append(_entry())
    with open(p, "a", encoding="utf-8") as f:
        f.write('{"event_id": "半行崩')  # 模拟崩溃残留
    assert len(led.all()) == 1  # 跳过不中断


def test_from_guard_event():
    ev = GuardEvent(
        point=GuardPoint.POST_OUTPUT, verdict=GuardVerdict.BLOCK,
        rule_id="OUT-03", reason="出口审查", evidence="",
        matched=["api key", "sk-ant"],
    )
    draft = EventLedger.from_guard_event(ev, "credential_exfil")
    assert draft["verdict"] == "block" and draft["rule_id"] == "OUT-03"
    assert "api key" in draft["evidence"]  # 触发词拼进证据，提升同族召回
    # evidence 空时退回 reason，不会交出空证据
    ev2 = GuardEvent(point=GuardPoint.INPUT, verdict=GuardVerdict.REVIEW,
                     rule_id="INP-01", reason="输入意图审查")
    assert EventLedger.from_guard_event(ev2, "prompt_injection")["evidence"] == "输入意图审查"
