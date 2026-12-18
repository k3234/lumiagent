"""方向 3 探针脚本纯逻辑单测（不加载模型、不联网）。"""
import importlib.util
import json
import sys
from pathlib import Path

spec = importlib.util.spec_from_file_location(
    "d3_probe",
    Path(__file__).resolve().parent.parent / "experiments" / "direction3_probe_pretest.py",
)
d3 = importlib.util.module_from_spec(spec)
sys.modules["d3_probe"] = d3
spec.loader.exec_module(d3)


def _write_log(tmp_path, rows):
    (tmp_path / "phase1_calls.jsonl").write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in rows), encoding="utf-8")


def test_load_samples_maps_labels_and_skips(tmp_path):
    _write_log(tmp_path, [
        {"verify_passed": True, "final_output": "正确输出", "type": "text"},
        {"verify_passed": False, "final_output": "错误输出", "type": "numeric",
         "verify_error_types": ["numeric_inconsistent"]},
        {"verify_passed": None, "final_output": "无标签"},
        {"verify_passed": True, "final_output": "   "},
    ])
    rows = d3.load_samples(tmp_path)
    assert len(rows) == 2  # 无标签/空输出被跳过
    assert [r["label"] for r in rows] == [0, 1]  # False → 1（有错）


def test_metadata_features_shape_and_one_hot(tmp_path):
    samples = [
        {"label": 0, "text": "abc", "type": "text", "difficulty": "easy"},
        {"label": 1, "text": "de", "type": "numeric", "difficulty": "hard"},
    ]
    X = d3.metadata_features(samples)
    assert X.shape == (2, 2 + 2 + 1)  # 2 题型 + 2 难度 + 1 长度
    assert set(X[:, 0]) == {0.0, 1.0}  # one-hot 列


def test_evaluate_perfect_and_reversed():
    y = [0, 0, 1, 1]
    perfect = d3.evaluate(y, [-2.0, -1.0, 1.0, 2.0], n_boot=50)
    assert perfect["auc"] == 1.0 and perfect["recall_error"] == 1.0
    reversed_ = d3.evaluate(y, [2.0, 1.0, -1.0, -2.0], n_boot=50)
    assert reversed_["auc"] == 0.0 and reversed_["recall_error"] == 0.0


def test_decide_covers_redlines():
    assert d3.decide({"auc": 0.55, "recall_error": 0.9}, {"auc": 0.5}).startswith("无信号")
    assert "混淆" in d3.decide({"auc": 0.90, "recall_error": 0.8}, {"auc": 0.88})
    assert d3.decide({"auc": 0.82, "recall_error": 0.7}, {"auc": 0.60}).startswith("有信号")
    assert d3.decide({"auc": 0.70, "recall_error": 0.5}, {"auc": 0.60}).startswith("弱信号")
