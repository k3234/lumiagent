"""Archives redundant experiment files by family, keeping the newest in each family.

Dry run by default; pass --yes to move files into experiments/model/archive/.
"""

import collections
import pathlib
import shutil
import sys

ROOT = pathlib.Path("experiments/model")
ARCHIVE = ROOT / "archive"
KEEP_EXT = {".csv", ".py", ".jsonl", ".json", ".log", ".sh", ".md"}


def family(path):
    """Groups files by their leading name segment, e.g. hermes_control_* -> hermes_control."""
    parts = path.stem.split("_")
    return "_".join(parts[:2]) if len(parts) > 1 else path.stem


def plan_moves(keep=1):
    groups = collections.defaultdict(list)
    for path in sorted(ROOT.glob("*")):
        if path.is_file() and path.suffix.lower() in KEEP_EXT:
            groups[family(path)].append(path)
    moves = []
    for name, paths in groups.items():
        paths.sort(key=lambda item: item.stat().st_mtime, reverse=True)
        moves.extend(paths[keep:])
    return groups, moves


def main():
    apply = "--yes" in sys.argv
    keep = 2 if "--keep-2" in sys.argv else 1
    groups, moves = plan_moves(keep)
    print(f"families={len(groups)} files={sum(len(v) for v in groups.values())} to_archive={len(moves)}")
    if apply and moves:
        ARCHIVE.mkdir(exist_ok=True)
        for path in moves:
            shutil.move(str(path), str(ARCHIVE / path.name))
        print(f"archived={len(moves)}")
    else:
        for path in moves[:5]:
            print("would archive", path.name)


if __name__ == "__main__":
    main()
