"""Whole-project completion gate: hard gates first, then weighted coverage.

A local tweak can look green while the whole is unfinished. This checker scores the whole:
hard gates (Python + Rust suites) are multiplicative, soft checks are weighted sum.

Usage: python tools/full_check.py
Output: experiments/model/full_check.csv
"""

import csv
import pathlib
import shutil
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "experiments" / "model" / "full_check.csv"


def run(cmd, cwd, timeout=600):
    try:
        done = subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=timeout)
        return done.returncode == 0, (done.stdout or "") + (done.stderr or "")
    except (OSError, subprocess.TimeoutExpired) as exc:
        return False, str(exc)


def last_line(text):
    lines = [line.strip() for line in text.strip().splitlines() if line.strip()]
    return lines[-1] if lines else ""


def python_suite():
    ok, text = run([sys.executable, "-m", "pytest", "-q", "--no-header",
                    "-p", "no:cacheprovider"], ROOT)
    return ok, last_line(text)


def rust_suite():
    cargo = shutil.which("cargo")
    if not cargo:
        return None, "cargo not found"
    ok, text = run([cargo, "test", "--quiet"], ROOT / "hermes_core")
    passed = sum(int(line.split("ok.")[1].split("passed")[0])
                 for line in text.splitlines() if "test result: ok." in line)
    failed = sum(int(line.split(";")[1].split("failed")[0])
                 for line in text.splitlines() if "test result:" in line and "failed" in line)
    detail = f"{passed} passed, {failed} failed across binaries" if passed or failed else last_line(text)
    return ok, detail


def read(rel):
    path = ROOT / rel
    return path.read_text(encoding="utf-8") if path.exists() else ""


def surfaces():
    server = read("yuanheng/server.py")
    checks = {
        "evidence.chat": '"evidence": evidence' in server,
        "evidence.plan": '"evidence": evidence' in server,
        "evidence.stream": '"evidence": chat_evidence(' in server,
        "gate.wired": server.count("self.gate.slot()") >= 2,
    }
    return all(checks.values()), ",".join(k for k, v in checks.items() if not v) or "all wired"


def ledger():
    tasks = read("TASKS.md")
    return "2026-12-17 证据链贯穿响应" in tasks, "TASKS rows present" if "证据链贯穿响应" in tasks else "missing rows"


def plugin_manifests():
    path = ROOT / "experiments" / "model" / "plugin_intake.csv"
    if not path.exists():
        return False, "no plugin_intake.csv"
    with path.open(encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    if not rows:
        return False, "empty intake"
    ok = all(row.get("mapped_valid") == "True" for row in rows)
    kinds = {}
    for row in rows:
        kinds[row.get("kind", "")] = kinds.get(row.get("kind", ""), 0) + 1
    return ok, f"{len(rows)} mapped, kinds={kinds}"


def main():
    rows, hard_ok = [], True
    for name, weight, fn in (("python_suite", 40, python_suite),
                             ("rust_suite", 20, rust_suite)):
        ok, detail = fn()
        if ok is None:
            rows.append({"check": name, "weight": weight, "passed": "", "detail": detail})
            continue
        hard_ok = hard_ok and ok
        rows.append({"check": name, "weight": weight, "passed": ok, "detail": detail})
    for name, weight, fn in (("surfaces", 15, surfaces),
                             ("ledger", 10, ledger),
                             ("plugin_manifests", 5, plugin_manifests)):
        ok, detail = fn()
        rows.append({"check": name, "weight": weight, "passed": ok, "detail": detail})
    score = sum(row["weight"] for row in rows if row["passed"] is True)
    total = sum(row["weight"] for row in rows) or 1
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=["check", "weight", "passed", "detail"])
        writer.writeheader()
        writer.writerows(rows)
    verdict = hard_ok and score / total >= 0.9
    for row in rows:
        print(f"{row['check']:<18} w={row['weight']:<3} passed={row['passed']!s:<5} {row['detail'][:70]}")
    print(f"score={score}/{total} hard_ok={hard_ok} verdict={'PASS' if verdict else 'FAIL'}")
    return 0 if verdict else 1


if __name__ == "__main__":
    sys.exit(main())
