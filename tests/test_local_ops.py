# tests/test_local_ops.py — 本地零模型动作：结果正确 + 路径白名单 fail-closed

import pytest

from yuanheng.local_ops import OPS, describe_ops, run_local


def test_count_text():
    assert run_local("count_text:hello 世界") == "字符 8｜英文词 1｜汉字 2"


def test_hash_text():
    value = run_local("hash_text:abc")
    assert len(value) == 64
    assert value == "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"


def test_json_check_both_branches():
    assert run_local('json_check:{"a": 1}') == "JSON 合法"
    assert run_local("json_check:{bad}").startswith("JSON 非法")


def test_file_stats_inside_repo():
    assert run_local("file_stats:yuanheng").startswith("文件 ")


def test_file_stats_rejects_escape():
    with pytest.raises(ValueError):
        run_local("file_stats:../")
    with pytest.raises(ValueError):
        run_local("file_stats:..\\..")


def test_unknown_op_fails_closed():
    with pytest.raises(ValueError):
        run_local("rm_rf:/")


def test_describe_lists_all_ops():
    text = describe_ops()
    for name in OPS:
        assert name in text
