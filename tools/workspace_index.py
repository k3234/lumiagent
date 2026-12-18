"""工作区索引生成器：扫描各项目的 PROJECT.md，输出 INDEX.md

用途：让长期运行的 Agent 与用户都能先查索引再动手，避免把文件放进错的目录。
规则：每个项目根放一份 PROJECT.md（字段见任一现有卡片）；本脚本只读卡片，不改任何项目文件。

用法：python tools/workspace_index.py
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CARD = "PROJECT.md"
SKIP_DIRS = {"node_modules", "target", ".venv", ".git", "design_libraries", "__pycache__"}
MAX_DEPTH = 2  # 卡片最多放在两级目录内，如 experiments/model/PROJECT.md


def _fonts_ok():
    """Windows 控制台默认 GBK，中文输出前切到 UTF-8，避免 UnicodeEncodeError"""
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")


def find_cards(root):
    """收集 root 下所有 PROJECT.md，跳过构建产物与依赖目录"""
    cards = []
    for path in root.rglob(CARD):
        rel = path.relative_to(root)
        if any(part in SKIP_DIRS for part in rel.parts):
            continue
        if len(rel.parts) > MAX_DEPTH + 1:
            continue
        cards.append(path)
    return sorted(cards)


def parse_card(path):
    """解析 `- 字段：值` 行；缺字段留空，不猜"""
    data = {"目录": path.parent.relative_to(ROOT).as_posix()}
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("- ") and "：" in line:
            key, value = line[2:].split("：", 1)
            data[key.strip()] = value.strip()
    return data


def render(rows):
    lines = [
        "| 目录 | 线 | 入口 | 关键词 | 可迁移 |",
        "|:---|:---|:---|:---|:---|",
    ]
    for row in rows:
        lines.append(
            "| `{目录}` | {线} | {入口} | {关键词} | {可迁移} |".format(
                **{
                    "目录": row.get("目录", "?"),
                    "线": row.get("线", "-"),
                    "入口": row.get("入口", "-"),
                    "关键词": row.get("关键词", "-"),
                    "可迁移": row.get("可迁移", "-"),
                }
            )
        )
    return "\n".join(lines)


def main():
    _fonts_ok()
    rows = [parse_card(p) for p in find_cards(ROOT)]
    rows.sort(key=lambda r: r.get("线", ""))

    body = "\n".join(
        [
            "# INDEX.md —— 工作区快速查找",
            "",
            "> 本文件由 `tools/workspace_index.py` 生成，**勿手改**；改了卡片重跑本脚本即可。",
            "> 用法：先按「关键词」或「线」定位目录，再到对应 `PROJECT.md` 看边界与依赖。",
            "> 归属与写权限以 [WORKSPACE_MAP.md](./WORKSPACE_MAP.md) 为准。",
            "",
            render(rows),
            "",
            f"共 {len(rows)} 个项目卡片。缺卡片的目录请在项目根新建 `PROJECT.md` 后重跑。",
            "",
        ]
    )
    (ROOT / "INDEX.md").write_text(body, encoding="utf-8")
    print(f"已生成 INDEX.md，收录 {len(rows)} 个项目卡片")


if __name__ == "__main__":
    main()
