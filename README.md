# 元恒（YuanHeng）

面向老旧设备的本地优先 AI 编程调度器：一个模型可换、策略可测的 Agent 内核，附带零信任网关、契约验收与全量证据账本。

## 这是什么

- **内核**：`yuanheng/` —— 路由（本地优先，超窗/失败升云）、承诺式自规划、多模型编排、契约验收、经验复用
- **网关**：`farquest/` —— 输入 / 生成前 / 工具前 / 输出四层拦截，判定链落 `data/f_events/*.jsonl`（写前脱敏）
- **Rust 侧**：`hermes_core/` —— 分配器、执行器、质量闸门、调优与对照追踪；CLI 见 `hermes_cli`
- **发行版**：`dist/LumiAgent-0.3.0-windows/`（`lumiagent.exe` 图形界面、`hermes_cli.exe` 命令行）
- **实验账本**：`experiments/model/*.csv`、`experiments/fusion/*.csv`；结论登记在 `TASKS.md`

## 快速开始

```bash
# 依赖
python -m pip install -r requirements.txt

# 起本地服务（默认 http://127.0.0.1:8765）
python -m yuanheng.server

# 命令行对话
python -m yuanheng.cli
```

模型列表在 `models.json`，只写占位符与环境变量名，禁止提交内网地址与凭据。

## 本地验证（2026-12-19 实测）

| 项 | 命令 | 结果 |
|:---|:---|:---|
| 全量闸门 | `python tools/full_check.py` | 90/90 PASS |
| Python 测试 | `python -m pytest -q` | 622 passed |
| Rust 测试 | `cargo test --quiet`（`hermes_core/`） | 74 passed, 0 failed |
| 服务健康 | `GET /api/status` | 200，返回当前模型与历史长度 |
| 发行版 CLI | `hermes_cli.exe allocate <tasks> <models>` | 退出码 0，输出任务分配 |

证据文件：`experiments/model/full_check.csv`、`experiments/model/hermes_*.csv`。

## 安全底线（优先级高于功能）

1. 数据分级：`secret` 任务云端一律出局，只走本地模型
2. 网关不可用时按策略降级（strict 拒绝 / balanced 只本地 / open 放行）
3. 事件流写入前脱敏，内网 IP、密钥、凭据不落盘、不外传
4. 注入评测集与召回指标见 `experiments/fusion/injection_probe.csv`（当前召回 6/10，纯语义注入仍是缺口）

## 规则与流程入口

- 启动协议：`AGENTS.md`
- 任务分工与实验账本：`TASKS.md`
- 目录归属：`WORKSPACE_MAP.md`、`INDEX.md`
- 细则：`rules/`
