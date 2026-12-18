"""元衡 i18n 语言包加载器（yuanheng 包模块之一）

职责：
    1. 加载 locales/<语言代码>.json 语言包
    2. 按回退链取词：当前语言 → en_US → key 名（绝不返回空串）
    3. 支持运行时切换语言（/lang 命令）

约定（任务13.1 定版）：
    - 语言代码用下划线形式：zh_CN / zh_HK / en_US
    - key 用点分扁平结构（如 "cli.help.route"），不嵌套，方便缺 key 时定位
    - 缺 key 时返回 key 本身并记入 missing_keys，由调用方决定是否提示
    - 语言包只放界面字符串，不放内网 IP / 密钥 / 凭据
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

# 内置语言包目录：yuanheng/locales/
LOCALE_DIR = Path(__file__).resolve().parent / "locales"

# 第一批随安装包内置：zh_CN + en_US + zh_HK（2026-11-10 用户拍板，覆盖技术传播 / 高热度社区 / 粤港澳市场）
BUILTIN_LANGS = ("zh_CN", "en_US", "zh_HK")

# 设置里的展示顺序：zh_HK 排第一（港澳用户第一眼看到自己的语言），en_US 排最后
DISPLAY_ORDER = ("zh_HK", "zh_TW", "zh_CN", "en_GB", "en_US")

# 回退链底座：任何语言缺 key 一律退到 en_US，en_US 也缺才露出 key 名
FALLBACK_LANG = "en_US"

# 首次启动的默认语言：取 en_US，保证回退链与显示语言一致
DEFAULT_LANG = "en_US"

# 环境变量覆盖默认语言：YUANHENG_LANG=zh_HK python -m yuanheng.cli
ENV_KEY = "YUANHENG_LANG"

# 界面语言偏好文件：记住 /lang 的选择，下次启动沿用（不写进 models.json，职责不混）
PREF_FILE = Path(__file__).resolve().parent / "locale_pref.json"


class Translator:
    """语言包翻译器：一个实例持有一份当前语言，按回退链取词"""

    def __init__(self, lang: str | None = None, locale_dir: Path | None = None):
        self.locale_dir = Path(locale_dir) if locale_dir else LOCALE_DIR
        self._cache: dict[str, dict[str, str]] = {}  # 语言代码 → 词表（惰性加载）
        self.missing_keys: set[str] = set()  # 记录缺过的 key，供 /lang 与测试查看
        self.lang = self._resolve(lang)

    # ---------- 语言解析与加载 ----------

    def _locale_file(self, lang: str) -> Path:
        """返回某语言对应的语言包路径（不检查存在性）"""
        return self.locale_dir / f"{lang}.json"

    def _resolve(self, lang: str | None) -> str:
        """确定启动语言：显式参数 → 环境变量 → 偏好文件 → 默认；没有包就退回底座"""
        cand = (lang or os.environ.get(ENV_KEY) or self.load_preference() or DEFAULT_LANG).strip()
        if self._locale_file(cand).exists():
            return cand
        if cand != FALLBACK_LANG:
            print(f"[i18n] 语言包 {cand} 不存在，回退到 {FALLBACK_LANG}", file=sys.stderr)
        return FALLBACK_LANG

    def load_preference(self) -> str | None:
        """读上次 /lang 的选择；文件缺失或格式错误一律当"没选过"，不抛异常"""
        try:
            with PREF_FILE.open("r", encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, json.JSONDecodeError):
            return None
        lang = data.get("language") if isinstance(data, dict) else None
        return lang if isinstance(lang, str) else None

    def save_preference(self, lang: str) -> bool:
        """把 /lang 的选择落盘；写不进去只返回 False，不影响本次会话已生效"""
        try:
            PREF_FILE.write_text(
                json.dumps({"language": lang}, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            return True
        except OSError:
            return False

    def _load(self, lang: str) -> dict[str, str]:
        """读取并缓存语言包；文件缺失或格式错误时返回空表（交给回退链兜底）"""
        if lang in self._cache:
            return self._cache[lang]
        table: dict[str, str] = {}
        path = self._locale_file(lang)
        if path.exists():
            try:
                with path.open("r", encoding="utf-8") as f:
                    data = json.load(f)
                if isinstance(data, dict):
                    # 只保留字符串值，避免语言包里混入嵌套结构导致取词错乱
                    table = {k: v for k, v in data.items() if isinstance(v, str)}
                else:
                    print(f"[i18n] {path.name} 顶层不是对象，已忽略", file=sys.stderr)
            except (json.JSONDecodeError, OSError) as e:
                print(f"[i18n] {path.name} 读取失败：{e}", file=sys.stderr)
        self._cache[lang] = table
        return table

    # ---------- 对外接口 ----------

    def available(self) -> list[str]:
        """列出实际存在的语言包，按展示顺序排序（未登记的排最后）"""
        codes = [p.stem for p in self.locale_dir.glob("*.json")]
        known = [c for c in DISPLAY_ORDER if c in codes]
        extra = sorted(c for c in codes if c not in DISPLAY_ORDER)
        return known + extra

    def set_lang(self, lang: str) -> bool:
        """切换当前语言；语言包不存在返回 False，不改动当前语言。
        成功时顺带落盘，下次启动沿用（写不进去不影响本次会话）"""
        code = (lang or "").strip()
        if not code or not self._locale_file(code).exists():
            return False
        self.lang = code
        self.save_preference(code)
        return True

    def t(self, key: str, **kwargs) -> str:
        """取词：当前语言 → en_US → key 名；支持 {name} 占位符替换"""
        raw = self._load(self.lang).get(key)
        if raw is None:
            raw = self._load(FALLBACK_LANG).get(key)
        if raw is None:
            # 显式暴露 key：静默空串会让界面看起来"正常但缺内容"，更难排查
            if key not in self.missing_keys:
                self.missing_keys.add(key)
                print(f"[i18n] 缺 key：{key}（{self.lang} 与 {FALLBACK_LANG} 都没有）", file=sys.stderr)
            return key
        if not kwargs:
            return raw
        try:
            return raw.format(**kwargs)
        except (KeyError, IndexError, ValueError):
            # 占位符对不上时返回原文，不吞掉整条字符串
            return raw


# 全局单例：CLI 全流程共用一份，切换语言后立即生效
_INSTANCE: Translator | None = None


def get_translator() -> Translator:
    """取全局翻译器（首次调用时创建）"""
    global _INSTANCE
    if _INSTANCE is None:
        _INSTANCE = Translator()
    return _INSTANCE


def t(key: str, **kwargs) -> str:
    """便捷取词函数：t("cli.help.route")"""
    return get_translator().t(key, **kwargs)
