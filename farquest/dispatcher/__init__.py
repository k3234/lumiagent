"""
Farquest TaskDispatcher 模块

调度小模型核心模块，负责任务解析、拆解、领域标记、专家分配。
"""

from .core import (
    TaskDispatcher,
    DispatchResult,
    DispatchStats,
    SubTask,
    Domain,
    TaskComplexity,
    ExecutionTarget,
    create_dispatcher,
    quick_dispatch,
)

__all__ = [
    "TaskDispatcher",
    "DispatchResult",
    "DispatchStats",
    "SubTask",
    "Domain",
    "TaskComplexity",
    "ExecutionTarget",
    "create_dispatcher",
    "quick_dispatch",
]

__version__ = "1.0.0"
