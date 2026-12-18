# Farquest（探远）— AI 模型智能调度器

__version__ = "0.1.0"

# 核心模块
from .dispatcher.core import TaskDispatcher, create_dispatcher, quick_dispatch

# 路由模块
from .routing.gateway_router import GatewayRouter

# 导出公共 API
__all__ = [
    "TaskDispatcher",
    "create_dispatcher",
    "quick_dispatch",
    "GatewayRouter",
]
