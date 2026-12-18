"""Local file search: keyword scoring over code and docs, returns snippets with file:line."""

import argparse
import json
import pathlib
import re

SKIP_DIRS = {"target", "__pycache__", ".git", "output", "node_modules", ".venv"}
SUFFIXES = {".py", ".rs", ".md", ".json", ".toml", ".html", ".csv"}
MAX_FILE_BYTES = 400_000


def iter_files(root, patterns):
    for pattern in patterns:
        for path in root.glob(pattern):
            if path.is_file() and path.suffix in SUFFIXES and path.stat().st_size <= MAX_FILE_BYTES:
                yield path


def score_line(line, terms):
    lowered = line.lower()
    return sum(1 for term in terms if term in lowered)


def search(root, query, patterns, limit=5):
    terms = [term for term in re.split(r"[\s,，]+", query.lower()) if len(term) > 1]
    hits = []
    for path in iter_files(root, patterns):
        best = 0
        best_line = ""
        best_no = 0
        for number, line in enumerate(path.read_text(encoding="utf-8", errors="ignore").splitlines(), 1):
            current = score_line(line, terms)
            if current > best:
                best, best_line, best_no = current, line.strip(), number
        if best >= 2:
            hits.append(
                {
                    "ref": f"{path.as_posix()}:{best_no}",
                    "score": best,
                    "snippet": best_line[:160],
                }
            )
    hits.sort(key=lambda item: (-item["score"], item["ref"]))
    return hits[:limit]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("query")
    parser.add_argument("--limit", type=int, default=5)
    parser.add_argument("--glob", action="append", default=[])
    args = parser.parse_args()
    patterns = args.glob or ["yuanheng/*.py", "hermes_core/src/*.rs", "tools/*.py", "experiments/model/*.py", "*.md"]
    print(json.dumps({"query": args.query, "hits": search(pathlib.Path("."), args.query, patterns, args.limit)}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
