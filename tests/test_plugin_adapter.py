"""Tests for the manifest-driven plugin adapter."""

import pytest

from yuanheng.plugin_adapter import from_manifest, infer_kind, validate_manifest

BASE = {
    "id": "xlsx",
    "version": "0.1.0",
    "triggers": ["表格", "合并"],
    "inputs": {"file": "path"},
    "outputs": {"report": "path"},
    "timeout_s": 60,
}


def test_valid_manifest_builds_spec():
    spec = from_manifest(BASE)
    assert spec.id == "xlsx" and spec.kind == "typeset" and spec.timeout_s == 60


def test_missing_trigger_is_rejected():
    bad = {**BASE, "triggers": []}
    ok, missing = validate_manifest(bad)
    assert ok is False and "triggers" in missing


def test_timeout_out_of_range_is_rejected():
    bad = {**BASE, "timeout_s": 9999}
    ok, missing = validate_manifest(bad)
    assert ok is False and "timeout_s_out_of_range" in missing


def test_from_manifest_raises_with_reason():
    with pytest.raises(ValueError, match="version"):
        from_manifest({**BASE, "version": ""})


def test_kind_inference_covers_four_kinds():
    assert infer_kind(["数据可视化"]) == "generic"
    assert infer_kind(["写函数"]) == "code"
    assert infer_kind(["排步骤"]) == "plan"
    assert infer_kind(["表格对齐"]) == "typeset"
