"""yuanheng/local_ops.py — 本地零模型动作（白名单）

目的：计划里能由确定性代码完成的步骤，不调用任何模型。
安全边界：
  - 只允许白名单操作，未知操作直接报错（fail-closed，不猜）
  - 文件类操作只读，只接受仓库内相对路径，拒绝绝对路径与 ..
  - 不执行 shell、不写文件、不发网络请求

输入格式：`操作名:参数`（参数可空）。
"""

from __future__ import annotations

import hashlib
import json
import re
import time
from pathlib import Path

__version__ = "0.1.0"  # 2026-12-04：本地执行白名单，供计划里的 local 步骤使用

REPO_ROOT = Path(__file__).resolve().parents[1]


def _count_text(arg):
    text = arg or ""
    chars = len(text)
    words = len(re.findall(r"[A-Za-z0-9_]+", text))
    cjk = len(re.findall(r"[\u4e00-\u9fff]", text))
    return f"字符 {chars}｜英文词 {words}｜汉字 {cjk}"


def _hash_text(arg):
    return hashlib.sha256((arg or "").encode("utf-8")).hexdigest()


def _json_check(arg):
    try:
        json.loads(arg)
        return "JSON 合法"
    except Exception as exc:
        return f"JSON 非法：{exc}"


def _now(_arg):
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime())


def _file_stats(arg):
    rel = (arg or ".").strip().strip('"')
    if rel.startswith(("/", "\\")) or ":" in rel:
        raise ValueError("只允许仓库内相对路径")
    target = (REPO_ROOT / rel).resolve()
    if target != REPO_ROOT and REPO_ROOT not in target.parents:
        raise ValueError("路径越出仓库")
    if not target.exists():
        raise ValueError(f"路径不存在：{rel}")
    files = [p for p in target.rglob("*") if p.is_file()] if target.is_dir() else [target]
    size = sum(p.stat().st_size for p in files)
    return f"文件 {len(files)} 个｜合计 {size} 字节"


OPS = {
    "count_text": ("统计字符/英文词/汉字数；参数=待统计文本", _count_text),
    "hash_text": ("计算 utf-8 文本的 sha256；参数=文本", _hash_text),
    "json_check": ("校验 JSON 是否合法；参数=JSON 文本", _json_check),
    "now": ("当前本地时间；参数留空", _now),
    "file_stats": ("统计仓库内某路径的文件数与字节；参数=相对路径", _file_stats),
}


def describe_ops():
    """给规划器的本地动作清单（只写名字与用途，不写实现）"""
    return "\n".join(f"- {name}：{desc}" for name, (desc, _fn) in OPS.items())


def run_local(step_input):
    """执行 `操作名:参数`；未知操作直接抛 ValueError（fail-closed）"""
    name, _, arg = (step_input or "").partition(":")
    name = name.strip()
    if name not in OPS:
        raise ValueError(f"未知本地操作：{name or '(空)'}")
    return OPS[name][1](arg.strip())
