# hermes_core

Hermes 调度内核（Rust crate）：把任务按能力/成本/窗口分给模型，按在线学习调参，
按实测分布自调设定点。归属：内核线（模型层），写入需先登记 `TASKS.md`。

## 模块

| 模块 | 职责 |
|:---|:---|
| `src/model.rs` | 模型画像（层级、成本、隐私档、上下文、质量先验） |
| `src/task.rs` | 任务节点（内容、隐私档、最小质量、所需上下文） |
| `src/allocator.rs` | 分配：隐私/上下文/质量三重门槛，按 tier→cost→name 排序 |
| `src/executor.rs` | 执行：按任务下发 `num_ctx`，逐次校验 |
| `src/client.rs` | Ollama 客户端（`/api/generate`、`/api/tags`、`/api/show`、`/api/ps`） |
| `src/probe.rs` | 探测与画像合并（元数据 vs 实测） |
| `src/score.rs` | 四项综合评分：质量×成本×延迟×覆盖 |
| `src/bench.rs` | 基准跑批与 CSV 落盘 |
| `src/tuner.rs` | A 段：UCB1 在线选参数臂（`num_predict` × `temperature` × `think`） |
| `src/controller.rs` | B 段：从实测分布推设定点，按阶梯放宽，留出种子验收 |
| `src/quality_gate.rs` | 交付前质量闸门 |
| `src/review_log.rs` | 审查日志（JSONL） |

## CLI

```
hermes_cli allocate <tasks.json> <models.json>
hermes_cli run      <tasks.json> <models.json>
hermes_cli probe    <models.json>
hermes_cli score    <metrics.json> [config.json]
hermes_cli bench    <tasks.json> <models.json> <out.csv> [--runs N] [--num-predict N] [--temperature F]
hermes_cli tune     <bench_tasks.json> <models.json> <out.csv> [--model NAME] [--rounds N] [--num-predicts 16,32] [--temperatures 0.0,0.4] [--think on|off] [--seeds N]
hermes_cli control  <tune.csv> <out.csv> [--delta F] [--holdout-seed N]
```

端点只从环境变量读：`HERMES_OLLAMA_URL`（不写进任何文件）。

## 测试

```
cargo fmt --check
cargo clippy --all-targets -- -D warnings
cargo test -j 1                     # 56 passed, 1 ignored（真机冒烟按设计跳过）
```

## 产物去向

- 示例/模板：`examples/*.json`（`models.json`、`tasks.json`、`bench_tasks.json`、`metrics.json`、`score_config.json`）
- 本会话实测产物：`experiments/model/hermes_*.csv|json|png|md`（M 线目录，唯一事实源）
- 每次改动的审查记录：`data/model_reviews/2026-12.jsonl`

## 约定

- 代码注释只写一行英文功能说明；不写中文解释。
- 任何实验先写判据与失效对照，结果落 CSV；≥5 种子、单变量。
- 新结构冻结期内不再加；解冻条件见 `AGENTS.md §8`。
