"""Trae plugin.json -> our manifest: keywords become triggers, io fields get declared defaults."""

import pytest

from yuanheng.plugin_adapter import MAX_TIMEOUT_S, from_trae_plugin, validate_manifest

RAW = {
    "name": "brand-guardian",
    "version": "0.1.1",
    "keywords": ["brand", "positioning"],
    "interface": {"capabilities": ["Read", "Write"]},
}


def test_maps_keywords_to_triggers():
    mapped = from_trae_plugin(RAW)
    assert mapped["id"] == "brand-guardian"
    assert mapped["triggers"] == ["brand", "positioning"]
    assert validate_manifest(mapped)[0] is True


def test_missing_version_rejected():
    with pytest.raises(ValueError, match="name and version"):
        from_trae_plugin({"name": "x"})


def test_timeout_is_clamped():
    mapped = from_trae_plugin(RAW, timeout_s=9999)
    assert mapped["timeout_s"] == MAX_TIMEOUT_S


def test_no_keywords_falls_back_to_name():
    mapped = from_trae_plugin({"name": "lone", "version": "1.0.0"})
    assert mapped["triggers"] == ["lone"]
