"""自建测试集 + 判分口径纯逻辑单测（不加载模型、不联网）。

覆盖：
1. 题量与分类齐整、id 唯一
2. 每题都有答案键，且按题型字段完备
3. 对外 payload 无答案字段泄漏（结构 + leak_guard 双检）
4. 用答案键自回填合成"满分作答"，判分器必须给 1.0（验证答案键与判分口径自洽）
"""
import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _load(mod_name: str, rel_path: str):
    spec = importlib.util.spec_from_file_location(mod_name, ROOT / rel_path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[mod_name] = mod
    spec.loader.exec_module(mod)
    return mod


ds = _load("selfbuilt_dataset", "experiments/selfbuilt_dataset.py")
bench = _load("selfbuilt_bench", "experiments/selfbuilt_bench.py")
judge = bench.judge


def test_counts_unique_ids_and_categories():
    assert len(ds.QUESTIONS_FOR_MODEL) == 30
    ids = [q["id"] for q in ds.QUESTIONS_FOR_MODEL]
    assert len(ids) == len(set(ids))  # id 唯一
    for cat in ("numeric", "text", "code"):
        assert sum(1 for q in ds.QUESTIONS_FOR_MODEL if q["type"] == cat) == 10


def test_every_question_has_complete_answer_key():
    for q in ds.QUESTIONS_FOR_MODEL:
        key = ds.ANSWER_KEY[q["id"]]
        assert key["type"] == q["type"]
        if q["type"] == "numeric":
            assert "ref" in key
        elif q["type"] == "text":
            assert key["kw_groups"] and "pass_at" in key
        else:
            assert key["req_all"] and key["req_any"] and "forbidden" in key


def test_no_answer_fields_leak_into_prompt():
    allowed = set(ds.PUBLIC_FIELDS)
    for q in ds.QUESTIONS_FOR_MODEL:
        assert set(q).issubset(allowed)          # 结构：只含白名单字段
    assert ds.leak_guard() == []                  # 运行前自检：逐题答案 token 不在题干


def _synthetic_full_credit(key):
    """用答案键合成一份"必然满分"的作答文本（数值/文本/代码各按其答案键构造）。"""
    if key["type"] == "numeric":
        return repr(key["ref"])
    if key["type"] == "text":
        return " ".join(grp[0] for grp in key["kw_groups"])
    name = key["req_all"][1]
    toks = list(key["req_all"]) + [t for g in key["req_any"] for t in g]
    return "```python\ndef {n}(x):\n    # {t}\n    return 0\n```".format(n=name, t=" ".join(toks))


def test_answer_key_selfjudge_scores_full():
    for q in ds.QUESTIONS_FOR_MODEL:
        key = ds.ANSWER_KEY[q["id"]]
        rec = {"error": None, "content": _synthetic_full_credit(key)}
        score = judge(rec, key)
        assert score == 1.0, f"{q['id']} 自回填判分应得 1.0，实得 {score}"
