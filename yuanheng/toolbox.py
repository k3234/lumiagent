"""Sandboxed tool channel: whitelisted binaries only, no shell, hard timeout and output cap."""

import pathlib
import subprocess

ALLOWED = {"python", "python.exe", "python3", "git", "git.exe"}
MAX_OUTPUT = 4000
DEFAULT_TIMEOUT = 5


def check_command(argv):
    """Returns (ok, reason) for one argv list; metacharacters and unknown binaries are refused."""
    if not isinstance(argv, (list, tuple)) or not argv:
        return False, "argv must be a non-empty list"
    binary = str(argv[0])
    base = pathlib.Path(binary).name.lower()
    if base not in ALLOWED:
        return False, f"binary not allowed: {binary}"
    for arg in argv[1:]:
        text = str(arg)
        if any(char in text for char in ";&|`$><\n"):
            return False, "shell metacharacter not allowed"
    return True, "ok"


def run(argv, timeout=DEFAULT_TIMEOUT, cwd=None):
    """Executes a whitelisted command without a shell; returns dict with code and output."""
    ok, reason = check_command(argv)
    if not ok:
        return {"ok": False, "code": None, "output": "", "error": reason}
    try:
        done = subprocess.run(
            [str(item) for item in argv],
            capture_output=True,
            text=True,
            timeout=timeout,
            cwd=cwd,
            shell=False,
        )
    except subprocess.TimeoutExpired:
        return {"ok": False, "code": None, "output": "", "error": "timeout"}
    output = (done.stdout or "")[:MAX_OUTPUT]
    return {"ok": done.returncode == 0, "code": done.returncode, "output": output, "error": (done.stderr or "")[:500]}
