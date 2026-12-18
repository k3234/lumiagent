#!/usr/bin/env python3
"""key.py —— Task 7：缓存键生成（归一化 + 版本化哈希）

SPRC Task 7 规定键的组成：
    hash(normalized_input + task_type + prompt_version
         + model_policy_version + output_schema_version)

版本号混进键是"prompt 更新不误回放旧策略"这条验收的物理实现：
版本一变，所有旧键立即失配，旧结果天然不可达——不靠清理任务。

假阳防线（本文件只负责前半段，阈值防线在 store.py）：
  归一化必须确定性：同输入永远产出同键（验收1的前提）。
"""

import hashlib

# 版本常量：任何 prompt/策略/schema 变更时手动 +1（与测试断言联动）
PROMPT_VERSION = "1"
MODEL_POLICY_VERSION = "1"
OUTPUT_SCHEMA_VERSION = "1"


def current_versions() -> tuple:
    """当前三版本号快照：入库时存进条目，L2 扫描用它过滤跨版本条目。"""
    return (PROMPT_VERSION, MODEL_POLICY_VERSION, OUTPUT_SCHEMA_VERSION)


def normalize_input(text: str) -> str:
    """归一化：小写 + 压平空白（学 recorder.py 的 _similarity 前置处理）。"""
    return " ".join(text.lower().split())


def build_cache_key(normalized: str, task_type: str) -> str:
    """把五个键成分拼成一条字符串后取 SHA-256，hex 前 16 位够用且可读。

    五成分里三个版本号取模块常量——单一事实源，改版本只改这一处。
    """
    raw = "|".join([
        normalized,
        task_type,
        PROMPT_VERSION,
        MODEL_POLICY_VERSION,
        OUTPUT_SCHEMA_VERSION,
    ])
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]
