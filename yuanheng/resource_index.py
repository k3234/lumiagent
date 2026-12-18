"""yuanheng/resource_index.py — 项目资源索引（技能 / 插件 / 文件）

只读扫描本地目录，按名称、描述、路径建索引；检索不联网、不加载模型。
描述来源：.py 取模块 docstring 首行，.md 取首个标题，其余用文件名。
"""

from __future__ import annotations

import ast
import json
import re
from pathlib import Path

__version__ = "0.1.1"  # 2026-12-05：SKILL.md frontmatter 描述；外部点目录根可扫描

SKIP_DIRS = {".git", "__pycache__", "node_modules", ".venv", "venv", "dist", "build"}
KIND_BY_SUFFIX = {
    ".md": "doc", ".txt": "doc",
    ".py": "code",
    ".json": "config", ".yaml": "config", ".yml": "config",
    ".csv": "data", ".jsonl": "data",
}


def _first_line(text, limit=120):
    for line in (text or "").splitlines():
        line = line.strip().lstrip("#").strip()
        if line:
            return line[:limit]
    return ""


def _frontmatter_description(text):
    """技能/插件 SKILL.md 的 description 写在 YAML 头里，优先取它"""
    if not text.startswith("---"):
        return ""
    end = text.find("\n---", 3)
    if end == -1:
        return ""
    for line in text[3:end].splitlines():
        key, sep, value = line.partition(":")
        if sep and key.strip().lower() == "description":
            return value.strip()[:200]
    return ""


def _describe(path):
    """取一段可检索的人话描述；解析失败就退回文件名"""
    try:
        if path.suffix == ".py":
            doc = ast.get_docstring(ast.parse(path.read_text(encoding="utf-8", errors="ignore")))
            return _first_line(doc) or path.stem.replace("_", " ")
        if path.suffix in (".md", ".txt"):
            text = path.read_text(encoding="utf-8", errors="ignore")
            # 外部技能包用 frontmatter 描述；直接取首行只会拿到 "---"
            return (_frontmatter_description(text)
                    or _first_line(text) or path.stem)
    except Exception:
        pass
    return path.stem.replace("_", " ")


def _kind(path):
    lower = str(path).lower()
    if "skill" in lower or "plugin" in lower:
        return "skill"
    return KIND_BY_SUFFIX.get(path.suffix.lower(), "file")


class ResourceIndex:
    """扫描若干根目录，产出可检索的条目列表"""

    def __init__(self, roots, max_files=2000):
        self.roots = [Path(root) for root in roots]
        self.max_files = max(1, int(max_files))

    def scan(self):
        entries = []
        for root in self.roots:
            if not root.exists():
                continue
            for path in root.rglob("*"):
                if len(entries) >= self.max_files:
                    return entries
                if not path.is_file():
                    continue
                # 只看"根目录之下"的部分：外部根自身可能就在 .trae-cn 这类点目录里
                try:
                    rel_parts = path.relative_to(root).parts[:-1]
                except ValueError:
                    rel_parts = path.parts[:-1]
                if set(rel_parts) & SKIP_DIRS or any(part.startswith(".") for part in rel_parts):
                    continue
                try:
                    stat = path.stat()
                except OSError:
                    continue
                entries.append({
                    "id": f"{_kind(path)}:{path.as_posix()}",
                    "kind": _kind(path),
                    "name": path.name,
                    "description": _describe(path),
                    "path": path.as_posix(),
                    "mtime": int(stat.st_mtime),
                    "size": int(stat.st_size),
                })
        return entries

    @staticmethod
    def search(entries, query, kind=None, limit=5):
        """按词打分：名称命中 3 分、描述 2 分、路径 1 分；同分按新到旧"""
        terms = [t for t in re.split(r"[\s,，、]+", (query or "").lower()) if t]
        scored = []
        for entry in entries:
            if kind and entry["kind"] != kind:
                continue
            names = entry["name"].lower()
            desc = entry["description"].lower()
            path = entry["path"].lower()
            score = 0
            for term in terms:
                score += 3 * (term in names) + 2 * (term in desc) + (term in path)
            if terms and score == 0:
                continue
            scored.append((score, entry))
        scored.sort(key=lambda pair: (-pair[0], -pair[1]["mtime"]))
        return [entry for _, entry in scored[:max(1, int(limit))]]

    def save(self, entries, path):
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(entries, ensure_ascii=False, indent=1), encoding="utf-8")
        return target

    @staticmethod
    def load(path):
        source = Path(path)
        if not source.exists():
            return []
        try:
            return json.loads(source.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return []
