"""Scan local capability sources into one registry JSON for lookup and citation."""

import argparse
import json
import pathlib
import re

ROOTS = {
    "yuanheng": "yuanheng/*.py",
    "hermes": "hermes_core/src/*.rs",
    "tools": "tools/*.py",
    "skills": None,
}
PATTERNS = {
    "yuanheng": re.compile(r"^(?:class|def)\s+([A-Za-z_]\w*)", re.M),
    "hermes": re.compile(r"^pub fn\s+([a-z_]\w*)", re.M),
    "tools": re.compile(r"^(?:def)\s+([a-z_]\w*)", re.M),
}


def describe(path):
    text = path.read_text(encoding="utf-8", errors="ignore")
    head = (text.lstrip().splitlines() or [""])[0]
    match = PATTERNS.get(path.parent.name if path.parent.name in PATTERNS else "")
    if match is None and path.parent.name == "yuanheng":
        match = PATTERNS["yuanheng"]
    names = sorted(set(match.findall(text)))[:12] if match else []
    return head[:120], names, len(text)


def scan(root, pattern):
    items = []
    for path in sorted(root.glob(pattern)):
        if not path.is_file() or path.name.startswith("_"):
            continue
        head, names, size = describe(path)
        items.append(
            {
                "id": str(path.as_posix()),
                "kind": "module",
                "summary": head,
                "symbols": names,
                "bytes": size,
            }
        )
    return items


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default="experiments/model/capabilities.json")
    parser.add_argument("--plugins", default="")
    args = parser.parse_args()

    root = pathlib.Path(".").resolve()
    registry = {
        "modules": scan(root, "yuanheng/*.py") + scan(root, "hermes_core/src/*.rs"),
        "tools": scan(root, "tools/*.py"),
        "plugins": [],
    }
    if args.plugins:
        base = pathlib.Path(args.plugins)
        if base.exists():
            registry["plugins"] = [
                {"id": child.name, "kind": "plugin"} for child in sorted(base.iterdir()) if child.is_dir()
            ]
    out = pathlib.Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(registry, indent=1, ensure_ascii=False), encoding="utf-8")
    print(
        f"modules={len(registry['modules'])} tools={len(registry['tools'])} "
        f"plugins={len(registry['plugins'])} -> {out}"
    )


if __name__ == "__main__":
    main()
