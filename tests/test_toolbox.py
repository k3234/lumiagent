"""Tests for the sandboxed tool channel."""

from yuanheng.toolbox import check_command, run

PY = r".venv\Scripts\python.exe"


def test_unknown_binary_rejected():
    ok, reason = check_command(["rm", "-rf", "/"])
    assert ok is False and "not allowed" in reason


def test_metacharacter_rejected():
    ok, reason = check_command(["git", "status; whoami"])
    assert ok is False and "metacharacter" in reason


def test_allowed_command_runs():
    result = run([PY, "-c", "print(2+3)"])
    assert result["ok"] is True and result["output"].strip() == "5"


def test_timeout_is_reported():
    result = run([PY, "-c", "__import__('time').sleep(3)"], timeout=0.5)
    assert result["ok"] is False and result["error"] == "timeout"


def test_output_is_capped():
    result = run([PY, "-c", "print('x'*9000)"])
    assert len(result["output"]) <= 4000
