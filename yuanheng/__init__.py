"""YuanHeng 元衡核心包

模块划分（2026-09-27 完整模块化，自 agent_core.py 拆分；2026-10-04 更名元衡）：
- config  : ModelConfig 模型配置管理（models.json 加载/切换/添加）
- router  : HermesRouter 智能路由引擎（意图/复杂度/匹配/回退）
- core    : YuanHengAgent 主类（组装配置+路由，处理输入/自检/休眠）
- planner : TaskPlanner 承诺式自规划（1 次规划产出 JSON 计划 → 每步恰好 1 次调用执行）
- model_probe : 模型连接测试与可达记录（第二功能准入）
- local_ops  : 本地零模型动作白名单（计划 local 步）
- orchestrator: 多模型编排（规划/执行/交叉验证/审议/用户闸门）
- cli     : CLI 交互入口（/help /models /route /switch /add /import /plan /orchestrate）

各模块独立版本记录见 VERSIONS.json
"""

from yuanheng.config import ModelConfig
from yuanheng.router import HermesRouter
from yuanheng.core import YuanHengAgent
from yuanheng.planner import TaskPlanner

__all__ = ["ModelConfig", "HermesRouter", "YuanHengAgent", "TaskPlanner"]
__version__ = "2.13.5"  # 包版本：承诺式自规划 + 多模型编排 + 本地动作 + 成本统计 + 等价审议 + 计划缓存 + 分级准入 + 语法/空块检查 + 解析/探测/复算加固
