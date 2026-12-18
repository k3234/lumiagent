"""Integrity manifest: hash key files, then compare two runs to catch silent changes."""

import argparse
import hashlib
import json
import pathlib

DEFAULT_GLOBS = [
    "yuanheng/*.py",
    "hermes_core/src/*.rs",
    "hermes_core/src/bin/*.rs",
    "hermes_core/tests/*.rs",
    "locales/*.json",
    "lumiagent-web/index.html",
    "experiments/model/hermes_*.csv",
    "experiments/model/hermes_*.json",
]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build(root, patterns):
    items = {}
    for pattern in patterns:
        for path in sorted(root.glob(pattern)):
            if path.is_file():
                items[str(path.relative_to(root)).replace("\\", "/")] = {
                    "sha256": digest(path),
                    "bytes": path.stat().st_size,
                }
    return items


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", required=True)
    parser.add_argument("--compare", default="")
    parser.add_argument("--glob", action="append", default=[])
    args = parser.parse_args()

    root = pathlib.Path(".").resolve()
    items = build(root, args.glob or DEFAULT_GLOBS)
    out = pathlib.Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(items, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"files={len(items)} manifest={out}")

    if args.compare and pathlib.Path(args.compare).exists():
        old = json.loads(pathlib.Path(args.compare).read_text(encoding="utf-8"))
        added = sorted(set(items) - set(old))
        removed = sorted(set(old) - set(items))
        changed = sorted(k for k in set(items) & set(old) if items[k]["sha256"] != old[k]["sha256"])
        print(f"added={len(added)} removed={len(removed)} changed={len(changed)}")
        for name in changed[:10]:
            print("changed:", name)


if __name__ == "__main__":
    main()
