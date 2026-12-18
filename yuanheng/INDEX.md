# yuanheng 目录索引

> 本文件只是索引，不复制源码内容。`yuanheng/` 是 Agent 内核唯一源码目录，写入需先在 `TASKS.md` 登记（见 `.trae/rules/yuanheng_scope.md`）。

## 入口

| 入口 | 文件 | 说明 |
|:---|:---|:---|
| HTTP 服务 | `server.py` | `python -m yuanheng.server`，默认 `127.0.0.1:8765`；提供 `/api/chat`、`/api/status`、`/api/models`、`/api/cost`、`/api/new` |
| CLI | `cli.py` | 命令行交互与子命令 |
| 桌面壳 | `desktop.py` | 轻量窗口包装 |

## 核心链路

| 模块 | 职责 | 关联 |
|:---|:---|:---|
| `core.py` | 主类：路由策略、模型切换、状态与成本、记忆挂接 | `routing_policy`（`local_first` / `score_first`）、`loaded_runtime` |
| `router.py` | 任务特征 → 候选模型打分 | 被 `core.route()` 调用 |
| `allocator.py` | 分配与候选裁剪 | 与 `hermes_core/allocator.rs` 同思路 |
| `orchestrator.py` | 多步编排 | 任务拆解后逐节点执行 |
| `planner.py` | 计划生成 | `task_pipeline.py` |
| `task_router.py` | 任务级路由 | 与 `router.py` 分工：任务分流 vs 模型挑选 |
| `task_pipeline.py` | 流水线装配 | `workers.py` |

## 模型与资源

| 模块 | 职责 |
|:---|:---|
| `config.py` | 模型与设备配置读取 |
| `model_pool.py` | 模型池（隐私档、成本、上下文） |
| `model_probe.py` | `/api/tags`、`/api/show`、`/api/ps` 探测 |
| `model_value.py` | 模型性价比估值 |
| `resource_index.py` | 设备资源索引 |
| `device_profile.py` | 设备画像 |
| `memrelease.py` | 内存回收 |
| `local_ops.py` | 本地运维动作 |

## 网关与安全

| 模块 | 职责 |
|:---|:---|
| `guard_bridge.py` | 接 `farquest` 网关的 `GuardPipeline.check()` |
| `guard_policy.py` | 判定策略与阈值 |

## 记忆与文本

| 模块 | 职责 |
|:---|:---|
| `task_memory.py` | 任务记忆（分诊 / 衰减 / 滚动摘要） |
| `notebook.py` | 笔记本式长文存储 |
| `vocab.py` | 词汇表与短语记录 |
| `prompts.py` | 提示词模板 |
| `agent_text.md` | 提示词正文（中文） |

## 国际化与版本

| 模块 | 职责 |
|:---|:---|
| `i18n.py` | 语言包加载（真源在仓库根 `locales/`） |
| `VERSIONS.json` | 版本与能力清单 |

## 子目录

| 目录 | 内容 |
|:---|:---|
| `engines/` | 具体执行引擎适配 |
| `locales/` | 旧语言包副本（页面实际读根 `locales/`） |

## 页面与语言包（yuanheng 读取，不在本目录）

| 位置 | 内容 |
|:---|:---|
| `lumiagent-web/index.html` | 单文件前端（聊天页、状态面板、设置） |
| `locales/zh_HK.json`、`zh_CN.json`、`en_US.json` | 界面文案真源 |

## 测试

| 测试文件 | 覆盖 |
|:---|:---|
| `tests/test_status_runtime.py` | `/api/status` 的 `loaded_runtime` 与 5 秒 TTL |
| `tests/test_routing_policy.py` | 本地优先、超窗升云、`score_first` 回退、token 估计 |

全仓回归：`.venv\Scripts\python.exe -m pytest tests -q`（532 passed）。

## 路由策略速查

- 默认 `local_first`：本地候选里取分最高者；云端仅作 fallback。
- 估计 token > 本地运行窗口 × 0.8 → 升云，`routing_log` 记 `超窗升云`。
- 本地窗口取 `/api/ps` 的 `context_length`（当前 4096），取不到回退 4096。
- 回退开关：`YUANHENG_ROUTING=score_first`。

*最后更新：2026-12-14*
