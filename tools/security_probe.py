"""Security probe: bind scope, secret patterns, private IPs, and download guard denies."""

import pathlib
import re
import subprocess
import sys

ROOTS = ["yuanheng", "tools", "lumiagent-web", "experiments/model"]
SUFFIXES = {".py", ".rs", ".js", ".html", ".json", ".toml", ".md"}
SECRET = re.compile(r"(sk-[A-Za-z0-9]{12,}|AKIA[0-9A-Z]{12,}|password\s*=\s*['\"][^'\"]+|api[_-]?key\s*=\s*['\"][^'\"]{8,})", re.I)
PRIVATE_IP = re.compile(r"\b(10\.\d{1,3}\.\d{1,3}\.\d{1,3}|192\.168\.\d{1,3}\.\d{1,3}|172\.(1[6-9]|2\d|3[01])\.\d{1,3}\.\d{1,3})\b")
ALLOWED_IP_FILES = {"probe.py", "models.json", "hermes_route_probe.py", "DEBUG.md", "debug_experience.md"}


def scan_files(root):
    hits = []
    base = pathlib.Path(root)
    for path in base.rglob("*"):
        if not path.is_file() or path.suffix not in SUFFIXES:
            continue
        if any(part in {"target", "__pycache__", ".git", ".venv"} for part in path.parts):
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        for match in SECRET.finditer(text):
            hits.append(("secret", path.as_posix(), match.group(0)[:12]))
        if path.name not in ALLOWED_IP_FILES:
            for match in PRIVATE_IP.finditer(text):
                hits.append(("private_ip", path.as_posix(), match.group(0)))
    return hits


def check_bind():
    text = pathlib.Path("yuanheng/server.py").read_text(encoding="utf-8", errors="ignore")
    ok = '("127.0.0.1"' in text or "('127.0.0.1'" in text
    return ok, "server binds to localhost only" if ok else "server may bind to a public interface"


def check_guard():
    cmd = [sys.executable, "tools/fetch_guard.py", "--url", "http://example.com/a.md", "--out", "x.md"]
    result = subprocess.run(cmd, capture_output=True, text=True)
    denied = result.returncode != 0 and "deny" in (result.stderr + result.stdout).lower()
    return denied, "http scheme denied" if denied else "guard did not deny plain http"


def main():
    failures = 0
    for root in ROOTS:
        if pathlib.Path(root).exists():
            for kind, path, sample in scan_files(root):
                failures += 1
                print(f"FAIL {kind} {path} :: {sample}")
    ok, message = check_bind()
    print(("PASS " if ok else "FAIL ") + message)
    failures += 0 if ok else 1
    ok, message = check_guard()
    print(("PASS " if ok else "FAIL ") + message)
    failures += 0 if ok else 1
    print(f"security_failures={failures}")
    sys.exit(0 if failures == 0 else 1)


if __name__ == "__main__":
    main()
