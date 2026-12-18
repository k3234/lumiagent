#!/usr/bin/env python3
"""扫描服务：经模型注册表提供「自动调用」的静态安全扫描入口。

对接 doc/model_adapter_and_static_scan.md L1，并把结果包成守门层报告形态：
  - 经 Registry 查到与扫描配合的守门模型（mark-guard 本地优先），
    以及数据可外审性（privacy_class：决定发现能否上 L3 云端复查）。
  - 用 static_analyzer（零执行）对文件/目录/源码做 AST 注入检测。
  - 输出 scan_report：含 findings（CWE/行号/证据）、max_severity、建议模型。
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Iterator, List, Optional, Union

from farquest.models.registry import Registry
from farquest.scan import static_analyzer as SA

# 默认扫描范围（跳过第三方/构建产物，避免噪声）
SKIP_PATTERNS = ("__pycache__", ".venv", "node_modules", ".git",
                 "output", "models", "*.egg-info", ".pytest_cache")


def _skip(path: Path) -> bool:
    return any(p in str(path) for p in SKIP_PATTERNS)


def scan_python_file(path: Union[str, Path], registry: Optional[Registry] = None) -> dict:
    """单文件扫描，经注册表标注建议配合模型与数据外审档。"""
    reg = registry or Registry()
    guard = reg.get("mark-guard") or {}
    review = reg.get("scan-review") or {}
    res = SA.analyze_file(str(path))
    return {
        "file": str(path),
        "clean": res.is_clean(),
        "max_severity": res.max_severity(),
        "findings": [f.to_dict() for f in res.findings],
        "review_hint": {
            "privacy_class": review.get("privacy_class", "local"),
            # 超出本地可精判阈值才建议 L3（默认可复现本地处理，不出域）
            "needs_cloud_review": res.max_severity() == "critical" and review.get("privacy_class") == "cloud_high",
            "guard_model": guard.get("name", "Mark-Guard"),
        },
    }


def scan_source(code: str, language: str = "python",
                registry: Optional[Registry] = None) -> dict:
    reg = registry or Registry()
    guard = reg.get("mark-guard") or {}
    review = reg.get("scan-review") or {}
    res = SA.analyze_source(code, language)
    return {
        "source_scan": True,
        "clean": res.is_clean(),
        "max_severity": res.max_severity(),
        "findings": [f.to_dict() for f in res.findings],
        "review_hint": {
            "privacy_class": review.get("privacy_class", "local"),
            "needs_cloud_review": res.max_severity() == "critical" and review.get("privacy_class") == "cloud_high",
            "guard_model": guard.get("name", "Mark-Guard"),
        },
    }


def scan_tree(root: str, registry: Optional[Registry] = None,
              max_files: int = 500) -> dict:
    """目录递归扫描（仅 .py，跳过构建产物），聚合所有发现。"""
    base = Path(root)
    files: List[Path] = []
    if base.is_file() and base.suffix == ".py":
        files = [base]
    else:
        for p in base.rglob("*.py"):
            if _skip(p):
                continue
            files.append(p)
            if len(files) >= max_files:
                break

    all_findings: List[dict] = []
    per_file = []
    bad_sev = {"critical": 0, "high": 0, "medium": 0}
    for f in files:
        r = scan_python_file(f, registry)
        fs = r["findings"]
        all_findings += fs
        for fnd in fs:
            s = fnd.get("severity", "medium")
            if s in bad_sev:
                bad_sev[s] += 1
        per_file.append({"file": r["file"], "findings": len(fs),
                         "max": r["max_severity"]})

    total_findings = len(all_findings)
    return {
        "tree": str(base), "files_scanned": len(files),
        "total_findings": total_findings,
        "severity_count": bad_sev,
        "clean": total_findings == 0,
        "max_severity": max(bad_sev.keys(), key=lambda k: {"critical": 4, "high": 3, "medium": 2}.get(k, 1)) if bad_sev and total_findings else "clean",
        "per_file": per_file,
        "findings": all_findings,
    }


def save_report(report: dict, out: Union[str, Path] = "scan_report.json") -> str:
    p = Path(out)
    p.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return str(p)


if __name__ == "__main__":
    import sys
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(0)
    root = sys.argv[1]
    rep = scan_tree(root) if Path(root).is_dir() else scan_source(root)
    print(json.dumps({k: v for k, v in rep.items() if k != "findings"},
                     ensure_ascii=False, indent=2))
    path = save_report(rep)
    print(f"\n报告已保存: {path}")