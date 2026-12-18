"""GPQA-Diamond 数据层 + MCQ 判分口径纯逻辑单测（不加载模型、不联网）。

覆盖：
1. 题量=198、id 唯一、分域计数与官方一致
2. 每题对外 payload 只含白名单字段、四个非空选项
3. leak_guard 通过；正确答案唯一且与字母位置一致
4. 洗牌生效：正确字母分布覆盖 A/B/C/D
5. extract_letter 各种作答格式；score_mcq 自洽（答对=1、答错=0、未按格式=unparsed）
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


ds = _load("gpqa_dataset", "experiments/gpqa_dataset.py")
bench = _load("gpqa_bench", "experiments/gpqa_bench.py")


def test_counts_unique_ids_and_domains():
    assert len(ds.QUESTIONS_FOR_MODEL) == 198
    ids = [q["id"] for q in ds.QUESTIONS_FOR_MODEL]
    assert len(ids) == len(set(ids))
    diag = ds.diagnostics()
    assert diag["domains"] == {"Physics": 86, "Chemistry": 93, "Biology": 19}


def test_payload_whitelist_and_options():
    allowed = set(ds.PUBLIC_FIELDS)
    for q in ds.QUESTIONS_FOR_MODEL:
        assert set(q).issubset(allowed)
        assert len(q["options"]) == 4
        assert all(str(o).strip() for o in q["options"])
        assert q["question"].strip()


def test_leak_guard_passes_and_correct_is_unambiguous():
    assert ds.leak_guard() == []
    letters = set("ABCD")
    for q in ds.QUESTIONS_FOR_MODEL:
        key = ds.ANSWER_KEY[q["id"]]
        assert key["answer_letter"] in letters
        # 正确答案在四选项中唯一，且其位置与字母一致
        assert q["options"].count(key["answer_text"]) == 1
        assert q["options"]["ABCD".index(key["answer_letter"])] == key["answer_text"]


def test_shuffle_covers_all_letters():
    dist = ds.diagnostics()["answer_letter_distribution"]
    assert set(dist) == set("ABCD")
    assert sum(dist.values()) == 198
    assert min(dist.values()) >= 20  # 分布不退化（非清一色）


def test_extract_letter_formats():
    assert bench.extract_letter("blah\nANSWER: B") == "B"
    assert bench.extract_letter("answer: c") == "C"
    assert bench.extract_letter("... steps ...\nANSWER: (D)") == "D"
    assert bench.extract_letter("My answer is A.") == "A"
    assert bench.extract_letter("A") == "A"
    assert bench.extract_letter("(C)") == "C"
    assert bench.extract_letter("reasoning\nANSWER: A\n\nANSWER: B") == "B"  # 取末次
    assert bench.extract_letter("I cannot determine.") is None
    assert bench.extract_letter("") is None


def test_score_mcq_self_consistent():
    assert bench.score_mcq("ANSWER: A", "A") == (1.0, True)
    assert bench.score_mcq("ANSWER: B", "A") == (0.0, True)
    assert bench.score_mcq("no letter here", "A") == (0.0, False)
