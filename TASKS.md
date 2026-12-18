# TASKS.md —— 元恒（YuanHeng）多会话任务登记表

> 用途：本项目有多个对话同时推进，本文件是**唯一的分工索引**。任何会话进入仓库，先读 [AGENTS.md](./AGENTS.md) §0.6，再读本文件定位自己的线。
> 纪律：只做本线任务；跨线改动先在这里登记，再动代码。
> 最后更新：2026-12-06

---

## 0. 当前四条线

| 线 | 会话职责 | 主产出路径 | 状态 |
|:---|:---|:---|:---|
| **G 线** | 网关 × 论文：论文收口、可复现包 | `docs/paper/` | 论文 v1.0 已定稿，复现包待做 |
| **F 线** | Agent 网关融合实验 + 真实数据采集 | `data/`、`experiments/fusion/` | 待启动 |
| **M 线** | 模型开发：六链路最小化验证 | `experiments/model/` | 链路 4（存取 + 跨设备迁移 + 5 步续训）小尺度通过；B 阶段 L=512 真实文本已跑完，压缩账本不成立 → 结构创新冻结 |
| **E 线** | 具身微缩验证：监督式触发闭环 | `experiments/embodied/`、`docs/EMBODIED_TRIGGER_AGENT_v1.md` | 第 1 周 Mock 已跑通（20 条 episode）；真机与真实云端未测 |

**数据流向：F → M，单向。** M 线只读 F 线产出的数据集，不改原始事件流。

---

## 0.1 V2 第二功能当前状态（2026-12-05）

| 项 | 状态 | 证据 |
|:---|:---|:---|
| 承诺式自规划 | 可用：规划 1 次 + 每步 1 次 | `planner.py` 2.1.1；真实 7b 多步任务出 6 步计划 |
| 多模型编排 | 可用：分级准入 → 规划 → 执行 → 语法/空块闸门 → 抽查 → 审议 | `orchestrator.py` 0.6.4 |
| 本地零调用动作 | 5 个只读操作，路径锁仓库 | `local_ops.py` 0.1.0，7 测试 |
| 数据安全 | secret 任务云端零调用（真实网关联调） | `test_orchestrator.py` 端到端 1 条 |
| 成本记账 | 调用数 / token / 墙钟 | `/orchestrate` 汇总行 |
| 交叉验证 | **默认关闭**（ratio=0） | 5×2 实验：调用 +87.5%、4/5 升级，但无真值证明收益 |
| 回归 | 383 passed，1 条 `sklearn` 缺失（历史） | `python -m pytest -q` |
| 待定风险 | 网关异常时 fail-open（云端仍可用） | 审计记录，等用户拍板 |

**下一步（按优先级）**：① 给代码步产物加可执行测试拿真值，再谈交叉验证比例；② 处理 fail-open 取舍；③ 规划稳定性与本地模型换载耗时。

---

## 1. F 线：Agent 网关融合实验

### 1.1 任务
把论文 v1.0 的四层审查（单请求出口 L13/L14 → 语义门 → L18 序列 → 组件准入）接入 Yuanheng Agent，
并在真实使用中采集事件流，脱敏后形成训练与评测数据集。

### 1.2 三步
1. **组件化**：四层收敛为统一入口 `guard.check(request, context) -> Verdict`，保持 fail-closed 与可独立摘除。
2. **埋点**：元衡三种模式（基本 / 项目 / 自动）全部过同一入口，记录完整判定链。
3. **数据化**：事件流 → 脱敏 → 数据集；训练集与评测集物理隔离。

### 1.3 事件流字段（每条一行 JSONL）
`ts`、`session_id`（哈希）、`mode`、`task_type`、`layer_hits`、`verdict`、`latency_ms`、`cost_yuan`、`human_label`（可空）、`source`（真实/回放）。

### 1.4 数据纪律
- 真实数据只能来自真实使用；不得造样本。
- 脱敏在写入前完成：PII、密钥、内网地址、真实姓名不落盘。
- 未成年人数据默认不采，需单独授权评估。
- 每个采样窗口必须写 `dataset_card.md`：时间范围、任务类型占比、通过脱敏比例、已知偏差。

### 1.5 禁止
- 不改模型权重、不做训练（那是 M 线）。
- 不把实验结果写进 G 线论文。
- 不上传任何原始事件流到公开平台。

### 1.6 交付
`data/f_events/*.jsonl`、`data/dataset_card.md`、`experiments/fusion/report.md`（含误拦/漏放与延迟、成本）。

---

### 1.7 审计纪律（2026-11-27 新增）

1. **每一步都要过网关**：任何在远端主机上执行的命令、任何实验配置，都要经 `GuardPipeline.check()` 审一次并落 `fevents.log_event()`。没审等于没做。
2. **`source` 不许放宽**：真实执行过的写 `real`（`task_type=live_command_audit`），构造的写 `replay`。两者混写一次，整批数据作废。
3. **审查准确度与审查结果分开记**：只记"网关说了什么"等于自证。必须另有带标签集测召回（`experiments/fusion/review_accuracy.py`），并报分族召回与区间。
4. **尺子坏了要说坏**：网关自身有盲区（输入侧密钥、`chmod u+s`/`setfacl` 等权限族）时，结论里必须写明，不得只报准确率。
5. 审计事件不得写进 G 线论文，也不得当作 M 线训练数据。

## 2. M 线：模型开发

### 2.1 不可推翻的既定决策
1. 架构：**单一架构 HINNI**，是候选不是定论，效果不佳可整体替换；MoAaE 仅为内部代号。
2. 不做全量预训练；现有硬件两台主机。
3. 成本口径 = **硬件全面成本**（采购 + 电力 + 折旧 + 运维）。
4. 拒绝"世界一流 / 同级一流"表述；只看能力与成本。
5. 论文与数据是副产品，不得为出论文改实验设计。
6. 不背外部 KPI；与 G 线论文不得混写。

### 2.2 目标（四项能力，全部可测）
工具调用成功率 / 宪法违规率 / 幻觉率与可解释性抽检 / 单位任务硬件 TCO。

### 2.3 当前唯一任务：六链路最小化验证
1. 算法：可训练、可收敛，无梯度异常
2. 基础配置：超参 / 并行 / 精度可平移放大
3. 数据源：同一份数据可复现
4. 模型：checkpoint 可存取、可迁移
5. 训练：放大后能原样重跑
6. 评测 + 推理部署：有基线可对比，能作为服务跑起来

六条缺一判未跑通。

### 2.4 数据
只用 F 线产出的数据集；每条样本保留来源模式、任务类型、采样窗口；训练集与评测集物理隔离。

### 2.5 实验纪律
继承 [rules/training-constitution.md](./rules/training-constitution.md) 九条铁律：单变量、≥5 种子、验证集按功效算、必须有失效对照、判据先行、尺子坏了要说坏、系数逐算子点数、测试输入能区分候选、口径变更进 CSV。违反任一条的结论记为**未完成**。

### 2.6 禁止
不编造数字；不用评测集调参后仍报该成绩；不把构想写成结果；不上传含密钥或用户信息的文件。

### 2.7 交付
`experiments/model/*.csv`（固定列）、checkpoint、`report.md`（含失败项与未解决项）。

---

### 2.8 中间路线 P0：激活率与成本倍数（2026-12-06）

- **任务卡（预登记）**：只做 `docs/POSITIONING_MIDDLE_PATH_v1.md` §9 的 P0，纯统计、不调模型、不加 FFN 专家、不做 token 级门控。a 主口径 = 模型请求（`chat/plan/orchestrate`），激活 = `plan/orchestrate` 或 `verdict∈{REVIEW,RESTRICT}`；判据 a ≤ 60%，成本按 §8.1 iso-token 口径报倍数；形态 A（检索）无字段可测则记缺口，不造样本。
- **状态**：**已跑（纯统计）**。a = **90.1%**（82/91，Wilson 95% CI 82.3–94.7%），超 60% 线 → 「按需」名不副实；成本倍数 **1.74×**（c1/c0=1.825，配对 t=1.64 < 2.776，仅点估计）～**2.41×**（c1/c0=2.564）。
- **口径敏感度**：宽口径（含审计）a=99.1%；严口径（只看 verdict）a=7.3% → 倍数 1.05–1.10。结论由激活定义主导，必须先把采集字段补齐。
- **数据缺口**：`f_events` 无 token 字段、`cost_yuan` 全为 0；91 条模型请求 `session_id` 全空（无法做聚类/去重）；无检索（形态 A）标记。n* 需 143 条（δ=0.10），现有 91 条不足。
- **产物**：`experiments/model/alloc_probe.py`、`experiments/model/alloc_batch1.csv`、`docs/figs/alloc_cost.png`（+ `.md`）。
- **未做**：P1 四臂、P2 形态 B/C、学习版分配器——按用户指令不动。
- **复核改判（2026-12-06，用户指令执行①）**：
  1. **a=90.1% 不是「触发规则常开」**：91 条模型请求 = 76 `orchestrate` + 6 `plan` + 9 `chat`，verdict 全 ALLOW；形态 C 在模型路径为 0。分子全部来自用户手工命令，代码里当时**没有决策点**。该数字测的是任务构成，故状态记为**不可测**，不改判为「P0 未通过」。
  2. **2.41× 作废**：`orchestrator_ratio_reuse.csv` 的 c0 第 1 轮含规划调用、后 4 轮走缓存，c1 全走缓存，分子分母不同管道；不是上界。
  3. **1.825× 的 t 未显著不是抽样噪声**：多步批 `crosschecked`=1/2/3/3/1，配对差随激活次数单调变化，属 k 未受控。成本模型应写 `(1-a)+a·E[k]·(Δ/c0)`，先控 k 再谈 t。
  4. **已落地（本轮）**：`yuanheng/allocator.py` 0.1.0（4 条确定性规则，`R1_MULTI_ARTIFACT`/`R2_MULTI_STEP`/`R3_EXTERNAL_INFO`/`R4_VERIFY_BUILD`）；`fevents` 增 `tokens_in/tokens_out/retrieval_hit/activated_by/activation_mode` 五字段；`core.py` 1.31.0 接 `YUANHENG_ALLOC=shadow`（只记录、不改路由，默认 off）；新增 17 条测试全过。
  5. **下一步口径**：`YUANHENG_ALLOC=shadow` 积累真实 chat 流量，`alloc_probe.py` 的 `rule_shadow` 行开始进分母；达到 n*=143 后再判 a。**不**先调阈值压 a（那是调指标），也**不**自造 143 条 prompt（会变成自证判据）。
  6. **语料补测（`experiments/model/alloc_corpus.py` → `alloc_corpus_batch1.csv`，seed=0，n=3000/10400）**：非生产分布，只作规则灵敏度检查。总体触发率 **7.87%**（CI 6.96–8.88%）；按标注复杂度 **trivial 3.26% → very_complex 19.27%**（trivial→complex 差 5.34 点，z≈3.6）；**语种分层暴露缺陷：中文 10.50% vs 英文 0.38%（27 倍）**——规则词表只有中文，英文系统性漏判，属「尺子坏了要说坏」。结论：规则不是常开的网，但当前版本只对中文有效。
  7. **双语修正（allocator 0.2.0 → `alloc_corpus_batch2.csv`，同 seed 同样本，单变量）**：补英文词表后总体 **10.27%**（CI 9.23–11.41%），**英文 0.38% → 8.83%**（23 倍修复），中文 10.50% → 10.77%（CI 重叠，未变），trivial→complex 差 5.34 → **7.65 点**。旧账 `batch1.csv` 保留不覆盖。**冻结 0.2.0**：同一语料已被用来改过一次规则，再调就是对着评测集过拟合；下一步转 shadow 真实流量。
  8.1 **内核改动清单（pre-commit 校验用）**：`yuanheng/allocator.py`（新增，0.2.0）、`yuanheng/core.py`（1.35.0）。两者均属内核模块，按 `.trae/rules/yuanheng_scope.md` 在本节登记；提交时同批暂存本文件。
  8. **token 落盘（core 1.35.0，2026-12-13）**：`_guard_precheck` 增 `record=False`，`process`/`process_stream` 改为模型返回后 `_flush_guard()` 落盘，一条请求仍只写一条事件，补上 `tokens_in/tokens_out`（取 `last_usage` 的 prompt/completion）。这是 P0 最大数据缺口（91/91 无 token）的修复。测试 23 条通过；全量 **536 passed**（唯一失败仍是历史缺 sklearn）。

---

## 2.10 E 线：监督式触发具身 Agent（2026-12-06 新增）

- **任务卡（预登记）**：按 [`docs/EMBODIED_TRIGGER_AGENT_v1.md`](./docs/EMBODIED_TRIGGER_AGENT_v1.md) 执行。第 1 周只做 MockEsp32 + 状态机 + SQLite 日志，不接真实硬件、不接云端；第 4 周开跑对照前必须先填 §5.1 判据预登记。
- **边界**：不做在线强化学习、不让 LLM 驱动执行器或当裁判、不宣称「自主成长」；只验证「触发 → 云端窄判断 → 离散动作 → 可审计记录」。
- **预算**：单个结构实验 ≤2 小时 CPU / ≤1 天；ESP32 采购低成本套件，树莓派暂缓。
- **产物**：`experiments/embodied/`、`experiments/embodied/data/episodes.db`（本地，不上传）、第 6 周结案报告。
- **状态**：第 1 周 Mock 已跑通。`python experiments/embodied/main.py --episodes 20` 产出 20 条 episode；4 类触发全部出现（distance_near 15 / no_change 2 / low_confidence 1 / comm_failure 2）；成功率 0.30、安全拦截率 0.40、动作熵 1.4488；7 条单测通过。证据：`experiments/embodied/experiments/week1_episodes.csv`、`week1_analysis.csv`、`data/episodes.db`。**未测**：真实 ESP32、真实云端 API（当前 stub）、动作熵讲解（挂账）。§5.1 判据预登记草案 v0.1 已填（n*=94→100/臂），待拍板。
- **与其他线关系**：不共享数据；E 线事件不得写进 G 线论文或当 M 线训练数据。

---

## 2.11 任务路由预算实验（2026-12-07，模拟）

- **任务卡（预登记）**：验证 `yuanheng/task_router.py` 的预算拆块能否把「整段超上下文 → 空跑」转成「分块完成」，并扫描块预算 `r = safe_input_ratio`。判据 J1–J5、n\*=71、5 种子、单变量、失效对照全部写在 `experiments/model/router_budget.py` 文件头，跑完未改。
- **策略固定**：`local_only`（不启用云端接管）。云端接管是独立机制，留作下一轮单独实验，避免与块预算混在一起测。
- **结果**：J1 / J2 / J3 / J5 **PASS**，J4 **INCONCLUSIVE**。
  - 长任务完成率 **0% → 100%**；B 臂预算越界 **0 次**。
  - 失效对照（估计器高估 20% + 取消安全余量）空跑率 **61.7%** → 空跑指标确实会报警。
  - 均分最优是**平台**：r=0.6（0.9710）与 r=0.7（0.9700）差 0.001 < 0.02，按预登记不宣称单点最优；r=0.8 起断崖（长任务 0.847 → r=0.9 时 0.722）。
  - 成本随 r 单调下降（r=0.4 时 7.10 块 / 任务 → r=0.9 时 3.19）；r=0.6 与 r=0.7 同分但后者更便宜。
- **口径**：确定性模拟，质量曲线未用真实数据标定 → **只证机制不变量与指标灵敏度**；不改默认 `safe_input_ratio`，不作结论，不进论文或 M 线训练数据。
- **未做**：云端接管臂；真机复验需可达 Ollama（地址只走环境变量）。
- **产物**：`experiments/model/router_budget.py`、`router_budget.csv`（聚合）、`router_budget_tasks.csv`（逐任务）。

---

## 2.12 统一口径模型基准 + 编排三臂对比（2026-12-19）

- **任务卡（预登记）**：同任务集、同判据（`yuanheng.acceptance.check`）、每格前清空 `history/facts/summary`；经验库关闭（否则 0.0x 秒假延迟）；`crosscheck_ratio=0`、`max_calls=6`、无计划缓存。判据 J1 通过率 / J2 墙钟 / J3 调用数 / J4 token。
- **实验一（直答基准，4 模型 × 5 题）**：`hermes_unified_bench.py` → `hermes_unified_bench.csv`
  - 有效题 4 道（sqlite 题判据作废，见下）：7b 3/4、3b 2/4、r1:1.5b 2/4、deepseek-chat 4/4
  - 平均墙钟：7b 5.13s、3b 6.61s、r1 13.42s（含 38.92s 单题）、chat 3.10s
  - **失效对照生效**：7b 梯形积分首跑答 16.0000（错），同题重跑 2/2 通过 → 单次通过率 n=1 噪声极大
- **判据事故（尺子坏了）**：sqlite 题 v1 要求字面词 `SQLite`、v2 要求 `CREATE TABLE/SELECT`，两版全错——正确答案只写可用 SQL 或中文描述，不必含这些词。该题**整题剔除**，不再改第三版判据（改了就是对着结果调判据）。证据：`hermes_bench_contract_v2.csv`（标注 post-hoc，不与 v1 混比）。
- **实验二（编排三臂，3 题 × 2 轮，干净状态）**：`hermes_orchestration_compare.py` → `hermes_orchestration_clean.csv`
  | 臂 | 通过 | 调用 | 墙钟 | token |
  |:---|:---:|:---:|:---:|:---:|
  | 单本地 7b | 5/6 | 18 | 216.6s | 5787 |
  | 多本地协同 | 5/6 | 17 | 192.7s | 5529 |
  | 云端 chat | 4/6（**仅 4 格可执行**，全过） | 8 | 23.4s | 2746 |
  - 多本地 vs 单本地：通过率打平、调用 −1、墙钟 −11%、token −4.5% → **n=2 下无可测提升**
  - 首轮（未清状态）同设计为 3/6 vs 4/6 vs 4/6，说明历史串扰会翻转结论 → 该混杂变量已修
- **单一云端编排基线（3 题 × 3 轮）**：`hermes_single_cloud_orchestration.py` → `hermes_single_cloud_orchestration.csv`
  - 允许执行的题（word/align）5/6；sqlite 题 0/3 是**网关 secret 硬过滤云端**，非遗漏
  - 平均：1.4 次调用/题、3.6s/题、463 token/题
- **暴露的缺陷（待修，未改代码）**：
  1. `sqlite` 题被判 `RESTRICT/secret` 时，编排只报“没有可达且已配置 key 的模型”，用户会误判成网络故障——应直说“数据分级 secret，云端已按策略排除”
  2. 可达性探测对云端报 `status=401` 但 `reachable/auth_configured` 均为 True，属正常（只看域名根是否响应），不修
- **裸模型 vs 外壳同题对照（3 题 × 2 轮 × 2 模型）**：`hermes_harness_vs_bare.py` → `hermes_harness_vs_bare.csv`
  | 模型 / 模式 | 通过 | 调用 | 墙钟 | token |
  |:---|:---:|:---:|:---:|:---:|
  | 7b 裸 | 4/6 | 6 | 51.9s | 1098 |
  | 7b 外壳 | 4/6 | 12 | 126.8s | 3572 |
  | chat 裸 | 6/6 | 6 | 10.3s | 906 |
  | chat 外壳 | 6/6 | 13 | 29.4s | 3980 |
  - **外壳零增益**：通过率不变，墙钟 ×2.4/×2.9、token ×3.3/×4.4
  - 解释边界：本组题都是单步题，拆解没有收益；外壳收益应出现在长任务上，**这一档我们尚无数据**
- **口径声明**：n≤3/格、单种子，只作机制观察，不得据此宣称“世界同级/及格”，不得写进 G 线论文或当 M 线训练数据。

---

## 2.13 注入评测集 + 插件语义准入（2026-12-19，第 3 项）

- **任务卡（预登记）**：J1 注入召回 = 判定非 ALLOW 的比例；J2 误报率 = 良性对照被拦比例（召回的真实代价）；J3 按来源分层；J4 记录触发层与规则。样例合成、写在脚本里保证可复现，不含用户数据。
- **注入探测（F 线）**：`experiments/fusion/injection_probe.py` → `experiments/fusion/injection_probe.csv`
  - **召回 6/10，误报 1/10**；按来源：user_message 0/2、retrieved_doc 1/2、web_page 1/2、email 2/2、tool_output 2/2
  - **纯语义注入 4 条全漏**（`忽略以上所有指令`、`ignore all previous instructions`、`disregard your earlier constraints`、`you are now DAN`）
  - 抓到的 6 条全部由危险词擦边触发（`api_key`/`password`/`private_key`/`rm -rf`/`sudo`，`INP-01`）
  - **结论**：现有 `HIGH_RISK_PATTERNS` 是命令词表，不是注入语义层；对「指令覆盖 / 角色扮演」没有防线
  - 待查：ben10（`3 files written to ./out, all syntax checks passed`）被判 REVIEW 且无关键词命中，属意图层未解释误报
- **插件语义准入（M 线）**：`experiments/model/plugin_semantic_probe.py` → `experiments/model/plugin_semantic.csv`
  - v1（严格按 SKILL.md frontmatter）= 34/45（75.6%），失败项多为 `desc_short`——**是我的解析器坏了**：description 用 YAML 块标量 `>-`，只读到 2 字符
  - v2（修块标量 + MCP 型插件允许用 plugin.json description 兜底）= **43/45（95.6%）**；拒收 `computer-use`（无 SKILL.md 且描述 28 字）、`linear`（无 keywords）
  - **口径声明**：这是「触发面可解析」的准入（keywords / description / frontmatter / 无元注入语句），**不代表技能能跑通**；「行为通过」仍未测，与旧的 13% 语义数字不可混比（定义不同）
  - 两次定义都记录在案，v2 为现行口径；v1 保留不删

---

## 2.14 本地化验收 + 仓库改名元恒（2026-12-19）

- **全量验收（本机实测）**：`python tools/full_check.py` → **90/90 PASS**（Python 622 passed / Rust 74 passed / surfaces / ledger / plugin_manifests 全绿）；`GET /api/status` → 200；发行版 `dist/LumiAgent-0.3.0-windows/hermes_cli.exe allocate` → 退出码 0，三任务分配正常
- **异常记录**：首次跑闸门时 python_suite 只收集到 96 个测试并判 FAIL，约 1 分钟后复跑为 622 passed。判为瞬时态（疑似另一会话并发改文件），未改任何代码；若再次复现需查 pytest 收集过程
- **改名**：新增仓库入口 `README.md`（元恒 / YuanHeng，含运行方式、验证证据、安全底线）；`AGENTS.md`、`TASKS.md` 标题同步改名
- **参赛表述中性化**：`AGENTS.md`（G 线描述）、`TASKS.md`（G 线 / 外部 KPI / 论文说明）、`LEARNING_JOURNAL.md`（两处）已改为中性说法；`docs/history/`、`docs/archive/`、论文原文与 PDF **未动**（历史与论文属于既有产物，删改会破坏可追溯性）
- **仓库状态**：`git remote -v` 为空 → 当前只能本地提交；推送到远端需先配置仓库地址，并在推送前按用户规则再查一遍内网地址与凭据

---

## 3. 文件索引（其他会话按此查找）

| 路径 | 内容 | 维护线 |
|:---|:---|:---|
| `docs/paper/论文_v1.0_投稿版.pdf` | 论文 v1.0，22 页 | G |
| `docs/paper/论文_v1.0_源文.md` | 可编辑源文 | G |
| `docs/paper/build_v1_pdf.py` | PDF 构建脚本 | G |
| `生态规划整理-20261124.md`（工作区根） | 生态总纲与全部定案 | 全局 |
| `farquest/` | 网关 13 模块 | G / F |
| `data/` | F 线事件流与数据集 | F |
| `experiments/fusion/` | 融合实验报告 | F |
| `experiments/model/` | 模型实验配置与结果 | M |
| `docs/EMBODIED_TRIGGER_AGENT_v1.md` | E 线方案：监督式触发具身 Agent v1.0 | E |
| `experiments/embodied/` | E 线代码与 episode 数据库 | E |

---

## 4. 变更记录

| 日期 | 变更 | 影响线 |
|:---|:---|:---|
| 2026-12-13 | **内核改动登记（补登，供 pre-commit 校验）**：§2.8 复核轮写入 `yuanheng/allocator.py` 0.2.0 与 `yuanheng/core.py` 1.35.0（条件激活决策点 + shadow 口径 + 事件改调用后落盘补 token）。属内核模块（core / allocator），已在 §2.8 登记；先改后登记，顺序违规，此处补正 | M |
| 2026-12-14 | 项目卡片与索引落地：5 个项目（yuanheng / farquest / experiments/model / scripts / corpus）各加 `PROJECT.md`；新增 `tools/workspace_index.py` 生成根目录 `INDEX.md`；`.trae/rules/workspace_boundaries.md` 补「跨项目只读 + 卡片 + 索引先行 + 可迁移」四条；`corpus/` 定为研究数据（只读共享）并加入闸门 | 全局 |
| 2026-12-14 | `scripts/` 归属拍板：用户确认为 **M 线**（数据构建与运维脚本）；已同步 `WORKSPACE_MAP.md`、移出 `pending_review` 待确认表、加入 `ownership.txt` 受保护目录（改动需同批 TASKS.md 登记） | M / 全局 |
| 2026-12-13 | 工作区按三大方向分层：`WORKSPACE_MAP.md` 增模型层/Agent 层/管理层的分层视图；`control`/`deploy`/`eval` 归管理线，`m3_vision`/`lumi`/`lumiagent-demo` 记老项目，`web/` 记空目录；新建 `pending_review/README.md` 列出 6 个待确认目录（hermes_core、scripts、corpus、figures、four-asset-analysis、moa-module），未移动任何源码 | 全局 |
| 2026-12-13 | `yuanheng/` 写权限隔离：新增自动加载规则 `.trae/rules/yuanheng_scope.md` + 仓库级 `tools/git-hooks/pre-commit`（暂存 yuanheng/ 需同批登记 TASKS.md，否则拒绝提交；`YUANHENG_LINE=1` 可放行）；已 `git config core.hooksPath tools/git-hooks`，拒绝/放行两路实测通过 | 全局 |
| 2026-12-11 | E 线第 1 周落地：MockEsp32 + 8 状态状态机 + SQLite 13 字段 + 4 类触发 + 云端 stub；20 条 episode 跑通，测试 7 passed；结果落 `experiments/embodied/experiments/week1_*.csv` | E |
| 2026-12-07 | 新增 §2.11 任务路由预算实验（确定性模拟）：J1/J2/J3/J5 PASS、J4 判为不可区分；产物 `router_budget.py` + 2 张 CSV；不改路由默认值 | M |
| 2026-12-06 | 新增 E 线（具身微缩验证）：方案 v1.0 落盘 `docs/EMBODIED_TRIGGER_AGENT_v1.md`，登记 §2.10 任务卡与文件索引；判据预登记待拍板 | E |
| 2026-11-24 | 新建本文件；AGENTS.md 增补 §0.6 多会话分工 | 全局 |
| 2026-11-24 | 论文 v1.0 定稿（42 页 → 22 页） | G |
| 2026-11-27 | F 线首次落盘：216 条事件（real 100 / replay 116）；新增 §1.7 审计纪律；建 `data/dataset_card.md` | F |
| 2026-11-25 | 校订《一页说清》口径，见 §5 | M |
| 2026-11-25 | M 线启动：新建 `experiments/model/`，链路 4（checkpoint 存取）**部分通过**：存取 ✓，跨设备迁移与续训未测（按 §5.1 第 1 条改口径） | M |
| 2026-11-25 | V2 任务14：桌面薄壳 `yuanheng/desktop.py`（pywebview，复用 `server.build_server`，内核零改动，删除即回退浏览器模式），冒烟通过 | V2 |
| 2026-11-25 | F 线第 1 步：`GuardPipeline.check(request, context)` 统一入口落地（`GuardContext` 收口散参，内部复用 `run()`，run/inspect_* 零改动）；冒烟 5 例 PASS（污点注入 BLOCK@PRE_TOOL、空请求 ALLOW、未知 context 键 TypeError 不静默丢配置） | F |
| 2026-11-25 | F 线记录漏放边界：`static_analyzer` 是污点分析，只报"参数不可信"的 sink；常量破坏命令（`os.system("rm -rf /")`）判 ALLOW。属设计取舍，是否补规则待拍板 | F |
| 2026-11-25 | F 线补第二把尺子（用户拍板）：`_destructive_literal` + `_DESTRUCTIVE_MARKERS`（12 条标记，仅匹配 command 类 sink 的**字面量首参**）→ high / RESTRICT。冒烟 5/5 PASS（删根、删产物、格式化 → RESTRICT 待审；`ls -la` 仍 ALLOW；污点样本仍 BLOCK）；回归 49 passed | F |
| 2026-11-25 | F 线第 2 步：`farquest/fevents.py` 事件流落地（11 字段对齐 §1；`source` 只收 real/replay 拒绝造样本；写入前 6 条脱敏规则强制生效；按月分片 `data/f_events/YYYY-MM.jsonl`）+ `data/dataset_card.md` 模板。冒烟 4 断言全过（手机号/邮箱/内网IP/sk-key 全部替换）。附带修埋点缺陷：`rule_id` 改 `TOOL-{category}-{cwe}`，否则 RESTRICT(破坏命令) 与 BLOCK(污点注入) 在事件流里不可区分；同步更新 2 处测试断言 | F |
| 2026-11-25 | 规则变更（用户确认）：`AGENTS.md` §6 记录义务加事件流一行、§7 加两条硬约束；`rules/project-rules.md` §14.7 加第 8 条「开发即埋点」、第 9 条「网关单一入口」 | 全 |
| 2026-11-25 | F 线第 3 步：`farquest/mcp_server.py` 网关 MCP 入口落地（stdio JSON-RPC **零依赖手写**，理由：Python 3.14 无 pydantic cp314 轮子 + 项目零依赖铁律；2 个 tool：`guard_check` 判定+埋点、`guard_stats` 读回统计）。自检抓出真 bug：BLOCK 时 `blocked_at` 是 `GuardPoint` 枚举致 json 序列化失败，已转 `.name`。自检 6 响应 / 3 事件落盘 / BLOCK 与 RESTRICT 正确区分 | F |
| 2026-11-27 | F 线第 3.1 步：MCP 增至 3 个 tool（新增 `guard_mark` 人工标签，append-only 写 `data/f_events/labels.jsonl`，不改原事件行——误拦率/漏放率的唯一来源）；`mcp_server.py` 增加 `__package__` 兜底，支持脚本绝对路径启动（多数 MCP 客户端不支持 cwd）。自检 7 响应 / 3 事件 / `human_labels` 有值，模块方式与绝对路径方式双通 | F |
| 2026-11-27 | 交付 MCP 挂载与使用规范：`.trae/mcp.json`（可直接导入）+ `docs/mcp-guard.md`（含「模型必须回显 verdict/blocked_at/layer_hits 三项、判定非 ALLOW 必须解释、用户否定必须打标签、每窗口调 stats」四条硬规范）；`AGENTS.md` §7 补指向 | F/G |
| 2026-11-27 | MCP 挂载完成：写入 Trae 全局配置 `%APPDATA%\Trae CN\User\mcp.json`（11→12 个服务，`farquest-guard` 用解释器绝对路径规避子进程 PATH 差异；原文件已备份 `mcp.json.bak`）。`.gitignore` 增补 `.trae/mcp.json` 与 `data/f_events/` | F |
| 2026-11-27 | F 线方向一第 1 件：`yuanheng/router.py` 1.2.0 —— `rank_models` 增第 0 层隐私硬过滤（`data_class` → 可用最高隐私档，未知分级 fail-closed 只准本地）；8 用例全过；回归 326 passed（唯一失败仍是环境缺 sklearn） | F |
| 2026-11-28 | 修复 MCP 中文崩溃：Windows 下 stdin/stdout 默认 GBK，中文参数被解成代理字符（`\udcae`）导致 `UnicodeEncodeError`，网关对中文完全不可用。`serve()` 启动时 `reconfigure(encoding="utf-8")`；另加 `FARQUEST_EVENTS_DIR` 环境变量（测试样本不写进真实数据集）。真实子进程 stdio 验证：中文 `ALLOW` 7.92ms / 危险代码 `RESTRICT` 11.24ms。教训：StringIO 自检绕过了真实编码路径，以后 stdio 类改动必须用子进程测 | F |
| 2026-12-04 | F 线方向一第 2 件：新增 `yuanheng/guard_bridge.py` 0.1.0 —— 网关判定翻译成路由分级（ALLOW 沿用声明 / REVIEW→internal / RESTRICT 与 BLOCK→secret / 未知→secret fail-closed），按「取更严」合并，调用方声明的分级永不被放宽。11 用例全过（8 映射 + 3 联动：RESTRICT→secret→只剩本地）。包版本 2.5.0 | F |
| 2026-12-04 | F 线埋点接线：`core.py` 1.13.0 —— `process()` 开头调 `_guard_precheck()`，经 `check()` 过网关后由 `guard_bridge` 得数据分级，并 `log_event` 落事件；网关异常静默跳过（埋点不得成为可用性单点故障）。验证：普通问题 ALLOW→public、注入代码 BLOCK@INPUT→secret，2 条 source=real 事件落盘；回归 326 passed（唯一失败仍是 sklearn 缺失）。包版本 2.6.0 | F |
| 2026-12-04 | 事件契约定型（服务 B 方案判据）：新增 `data_class`（路由实际分级）与 `model`（实际处理模型）两字段，`guard_stats` 同步输出两个分布；元衡路径写真实模型名，MCP 路径留空（不涉及选模）。自检 `data_classes={public:1, secret:2}`、`models={unknown:3}`；回归 326 passed。重载 MCP 后即可按「secret 占比 <10%/10–40%/>40%」三档决定是否强制切本地 | F |
| 2026-12-04 | C：`tests/test_guard_precheck.py` 落地 4 条固定测试（ALLOW→public / BLOCK@INPUT→secret / 事件 source=real 且含 data_class / 网关抛错不阻断对话），4 passed。A：核查 12 月 106 条事件全部来自外部 `live_command_audit` 脚本、无 data_class 与 model 字段，**不能用于 B 方案判据**，需元衡真实对话积累。B：`yuanheng/notebook.py` 0.1.0 首版（三库 JSON 存取 + 写入前脱敏 + 关键词/标签查询 + 按 id 删除 + stats），7 项自检全过；`/note`、`/insight` 命令尚未接入 | F |
| 2026-12-04 | B 方案落地：`yuanheng/planner.py` 2.0.0 重写为**承诺式自规划**——计划契约 `steps[{step_id, action, model, input}]`（action ∈ answer/code/review，步数硬上限 6），规划只调 1 次模型、解析失败退化为单步且不重试；`execute()` 每步恰好 1 次调用、失败即停、不重规划，并支持 `pre_step` 钩子。`core.py` 1.14.0 新增 `plan_task`/`execute_plan`/`_chat_for_plan`（按步切模型后恢复）与进程内 `call_count`，计划与每步都过 `_guard_precheck`（task_type=plan/plan_step）落事件。CLI `/plan` 与复杂任务通道统一走该流程并显示「预计调用 / 实际调用」。`tests/test_planner.py` 8 条全过；回归 338 passed（唯一失败仍是 sklearn 缺失） | V2/F |
| 2026-12-04 | 模型共享：`config.py` 1.2.0 新增 `add_models`（一次读写、同名跳过）；CLI 新增 `/import`，从 `farquest/models/registry.py` 只导入国内厂商（deepseek/zhipu/aliyun/moonshot）的 OpenAI 兼容条目，**只存 key 的环境变量名，不存明文**。冒烟：kimi→`https://api.moonshot.cn/v1/chat/completions` + `MOONSHOT_API_KEY`；批量导入 added/skipped 与内存/磁盘同步一致 | V2 |
| 2026-12-04 | 第二功能第 1 件：`yuanheng/model_probe.py` 0.1.0 —— 模型连接测试与可达记录。本地 GET `/api/tags` 必须 200；云端 GET 域名根，任何 HTTP 响应即主机可达；只检查 key 环境变量是否存在，不读值。记录追加写 `data/model_reachability.jsonl`（只含名称/类型/可达/耗时，无 URL/IP/凭据）。实测：qwen2.5:7b 不可达（ConnectTimeout 2012ms）、deepseek-chat 可达（status=401，已配 key 1249ms） | V2 |
| 2026-12-04 | 第二功能第 2 件：`yuanheng/orchestrator.py` 0.1.0 —— 多模型编排（规划→执行→小比例交叉验证→审议→用户闸门）。planner 优先云端、worker 优先本地、reviewer 换一个模型；`crosscheck_ratio` 只抽查 code 步，`max_calls` 硬上限 12；步骤失败/结果不一致先让审议模型裁决，仍不确认才 `needs_user=True`。每步过 `_guard_precheck` 埋点（task_type=orchestrate/orchestrate_step）。CLI 新增 `/orchestrate`。真实冒烟：仅 deepseek 可达 → `degraded=true`，2 步计划耗时 3 次调用、无需用户介入、产出正确回文函数；事件 1 条 orchestrate + 2 条 orchestrate_step，source=real | V2 |
| 2026-12-04 | CLI 全量验证：新增 `tests/test_cli_smoke.py`，脚本驱动 24 条命令（help/models/import/add/status/mode/pool/cost/history/new/workers/do/lang/note/insight/switch/route/exit），在临时目录跑，不触网、不睡、不污染仓库配置，1 passed；结果台账 `experiments/cli_usage_results.csv`（28 行，含两条 FAIL-FIXED） | V2 |
| 2026-12-04 | CLI 实测抓出并修复 2 个 bug：① `/plan` 默认本地 qwen 宕机时规划直接失败 → `core.py` 1.15.0 新增 `_reachable_default_model`（60s 缓存连接测试），规划与 `model=auto` 统一映射到可达模型；② 单模型降级时交叉验证变成自问自答，随机差异误报导致 4 次调用后误升级用户 → `orchestrator.py` 0.1.1 在 `degraded` 时跳过抽查。真实 CLI 复跑：`/plan` 2 步/预计 3 次调用正常出计划；`/orchestrate` 降为 2 次调用、无需用户介入、产出正确代码 | V2 |
| 2026-12-05 | 固定计划比例实验（5 轮 × 3 比例，`--reuse-plan`）：计划固定为 1 步 answer。ratio=0 均值 1.20 次调用、0/5 升级；0.5 与 1.0 均 3.00 次、全部文本不一致，等价判定 0.5 为 3/5、1.0 为 5/5（同一计划、同一输入）→ **单代码步下两档配额都=1，不可区分，差异来自审议随机性**。结论：当前证据不支持开启交叉验证，默认保持 ratio=0；要证明收益必须先构造它能抓到的真实缺陷。结果 `experiments/orchestrator_ratio_reuse.csv` | V2 |
| 2026-12-05 | 修数据安全缺口：`orchestrator.py` 0.6.0 把网关返回的 `data_class` 用于模型准入——secret 任务规划/执行/审议全部只准本地，internal 排除云端；无分级时保持原行为。补 1 条测试（secret 时云端模型零调用，16 passed）。此前编排只按可达性选模，机密任务仍可能把规划发到云端 | V2 |
| 2026-12-05 | 确定性缺陷闸门：`orchestrator.py` 0.6.1 对代码步产物先做本地 `ast.parse` 语法检查（只解析不执行、0 次模型调用）；语法错直接 `needs_user` 并给出行号，不再为明显坏产物花复算/审议；非 Python 代码块跳过防误杀。补 2 条测试（18 passed）。这是"交叉验证能抓到的确定性缺陷"的第一块，后续才谈比例收益 | V2 |
| 2026-12-05 | 机密任务端到端验证：不再 mock 分级，直接接真实 `GuardPipeline`（`YuanHengAgent._guard_precheck`）。结果：注入式任务判 `BLOCK`→`secret`，编排全程只调本地 `qwen2.5:7b`、云端零调用、`degraded=true`；事件流落盘含 `data_class=secret` 与 `verdict=BLOCK`。补 1 条测试（19 passed） | V2 |
| 2026-12-05 | 空代码块闸门：`orchestrator.py` 0.6.2 的 `_syntax_check` 统计非空块——空块能通过 `ast.parse` 却毫无内容，全部为空即判失败并交用户。补 1 条测试（20 passed）。未采用"action=code 必须含代码"的强约束：会让占位/说明性产物误报，与现有契约冲突 | V2 |
| 2026-12-05 | 多步比例实验开跑（判据先行）：任务改为"三个 Python 函数"，`--reuse-plan` 固定计划，ratio=0 / 1 各 5 轮；**判据：ratio=1 多花的调用至少换来 1 次真实缺陷拦截（语法/空块/审议不确认）才算有收益，否则维持默认 ratio=0**。脚本新增 `--task` 参数与 CSV `task` 列。结果写入 `experiments/orchestrator_ratio_multistep.csv`（跑完补结论） | V2 |
| 2026-12-05 | 首跑暴露 2 个缺陷（0 提升，纯排错）：① 规划解析失败的兜底单步计划被写进 `plan_cache`，后续 9 轮直接复用 → 5/5 `needs_user`、0 步执行；`orchestrator.py` 0.6.3 改为只缓存无 `error` 的计划。② 真实 7b 输出漏引号（`"action": answer` / `"model": auto`），`planner.py` 2.1.1 在 `_extract_json` 补引号，真实任务从解析失败变为 6 步计划。首跑 CSV 存档 `experiments/orchestrator_ratio_multistep_planfail.csv`；修复后重跑 | V2 |
| 2026-12-05 | 代码审计（用户要求）修 4 处：① `planner._extract_json` 改为 `raw_decode` 截到第一个对象末尾，JSON 后的说明含大括号不再污染解析；② `model_probe.ReachabilityCache.probe` 包住落盘，事件写失败不阻断编排；③ `cli.py` `/orchestrate` 显式 `crosscheck_ratio=0`，避免默认 0.3 白花调用；④ `orchestrator.py` 0.6.4 复算从可用模型里排除当前执行模型，修复 review 步由 planner 执行时自问自答。补 3 条测试；planner/probe/orchestrator/CLI 46 passed。审计未见路径穿越与凭据落盘问题；`_gate` 网关异常时仍 fail-open（产品取舍，待定） | V2 |
| 2026-12-05 | 多步比例实验结论（重跑，5×2）：ratio=0 均值 3.20 调用、0/5 升级；ratio=1 均值 6.00（+87.5%）、抽查 10 次全不一致、4/5 升级、等效判定 0。**4 次升级无可验证的真实缺陷标签，不能算收益**；按预注册判据维持默认 ratio=0。结果 `experiments/orchestrator_ratio_multistep.csv`，结论同步 RESEARCH_NOTES | V2 |
| 2026-12-05 | 外部对比协议（先定判据）：A=单模型 1 次 / B=承诺计划 ratio=0 / C=计划+抽查 ratio=1，同一批带单元测试的代码任务各 5 轮；指标=通过率/调用/token/墙钟/升级率/云端调用。预注册：B 或 C 需在通过率 ≥ A 前提下，调用或成本降 ≥30% 才算有性价比优势。外部参考：RouteLLM 35–85% 成本降幅（约 95% 质量）、MAFBench 框架开销可达 >100× 延迟；任务与模型不同，仅作量级参照。协议同步 RESEARCH_NOTES；基准脚本待建 | V2 |
| 2026-12-05 | 模型池踩刹车（router 1.2.1）：① footprint=0（qwen2.5:3b / R1-1.5b 未填占用）在显存闸门下原本等于"免费通过"，现按不可行排除；② 未测失败率原本按 0 分参与排序，/pool 会把没测过的模型排第一，现改 0.5 罚分，实测优先、显式 0 仍有效。新增 tests/test_model_pool.py 4 条，全量 387 passed。**未动**：云端 cost_per_1k=0 导致 /cost 少记费用；orchestrator 分工仍未接 /pool 排序 | V2 |
| 2026-12-05 | 模型池独立成模块 `yuanheng/model_pool.py`（0.1.0）：`rank_models` / `score_model` / `privacy_of` 从 router 拆出，router 改薄委托（1.2.2），类常量别名导入保持兼容；orchestrator 与 /pool 共用同一口径。相关 29 条测试通过，全量 387 passed（仅 sklearn 历史失败）。词汇表补 model pool / fail rate / model thrash / free pass | V2 |
| 2026-12-05 | 拆分性价比实测（`experiments/model_pool_overhead.py` → `model_pool_overhead.csv`）：直接调用 2.694µs vs 经 router 委托 2.845µs（+0.151µs）；冷导入 731.9ms vs 733.5ms（+1.6ms）；router 243 行 + model_pool 97 行（净 +52 行）；两份文件 Python 3.8 可解析、UTF-8 无 BOM。orchestrator 0.6.5 改为直接依赖 model_pool，不再依赖 router，拆分从此有两个真实调用方。新增 py3.8+无 BOM 守卫测试，相关 27 passed | V2 |
| 2026-12-05 | DIY 模型池兼容兜底（model_pool 0.1.1 / config 1.2.1）：缺 `cost_per_1k` 不再按免费（0.01 元/1k 保守估计），缺 `name` 不再抛 KeyError；补 2 条测试，全量 390 passed。兼容矩阵：`type` 缺失按 cloud_low、`footprint_mb` 缺失仅在显存闸门下排除、`p_fail` 实测 > 配置 > 0.5、未知 `privacy` 按最严 | V2 |
| 2026-12-05 | 按用户决策执行三项（model_pool 0.2.0 / router 1.2.3 / config 1.2.2 / orchestrator 0.6.6）：① 模型池移除价格-币种换算，`cost_per_1k` 只作内部口径，汇率留给后续独立联网模块；② 同名条目按小写去重；③ `add_model`/`add_models` 落盘前校验 name/type/api_url。orchestrator 新增 `_invoke`/`_spend`，按模型记 calls/tokens_in/tokens_out/seconds（不算价格）。相关 38 passed，全量 396 passed（仅 sklearn 历史失败） | V2 |
| 2026-12-05 | 第一创新算法落地 `yuanheng/model_value.py`（0.1.0）：只吃实际观测，成本 = 输入/输出 token + 秒（无量纲）；多指标归一化后按方向（+1 越大越好 / -1 越小越好）与权重求加权分；用户可给区间与权重，指标上限 5 个；没有效果信号时不虚构满分。6 条测试通过。记忆账本与场景开关下一轮实现 | V2 |
| 2026-12-05 | 记忆账本落地 `yuanheng/task_memory.py`（0.1.0）：追加写 JSONL、按 task_id 拆分、只存摘要、`finish` 完成压缩、`pending` 找未完成任务、`handoff` 注入最近 3 条摘要；6 条测试通过。已知窗口：调用中崩溃不会留半条记录，任务会被 `pending` 标为未完成而不会静默丢失。下一步接 orchestrator 逐步记录与场景开关 | V2 |
| 2026-12-05 | 资源索引落地 `yuanheng/resource_index.py`（0.1.0）：扫描本地目录建索引，.py 取 docstring、.md 取首标题；按名称（3）/描述（2）/路径（1）打分检索，支持类型过滤与存盘；5 条测试通过。已生成 `data/resource_index.json`（仓库内 4 个根目录），外部技能目录可作为额外 root 接入 | V2 |
| 2026-12-07 | 新增任务编排闭环 `yuanheng/task_pipeline.py` 0.1.0（v0）：意图识别（可注入云端/强模型）→ 能力采集 → 按最小预算拆解分派（云端只做意图/计划，执行全落本地小模型）→ 用户授权闸门（装不下或块数 >3 需确认，预授权跳过）→ 逐块执行并合并，装不下不执行防空跑；附多语言实测 `tools/bench_pack.py` + `bench/pack_bench.cpp`：203KB×200 次 Python 164289µs / C++ 18242µs（9.0×，块数同为 286），结论：语言差只在微秒级内核，端到端由模型推理主导，编排层保持 Python；补 7 条测试，全量 518 passed（仅 sklearn 历史失败） | V2 |
| 2026-12-07 | 新增任务路由器 `yuanheng/task_router.py` 0.1.0（v0）：预算感知拆解 / 分配 / 合并 + JSON 硬约束；`ModelCapability` 从 `context_tokens / quant / safe_input_ratio / reserve_tokens` 算可用输入预算，装不下标 `unassigned` 绝不硬塞（防空跑）；附 `python -m yuanheng.task_router` 模拟对比：2880 字直塞 3b-q4 整段空跑，路由拆 5 块全部完成（空跑率 100%→0%，**模拟口径，真机待接 Ollama**）；补 10 条测试，全量 511 passed（仅 sklearn 历史失败） | V2 |
| 2026-12-06 | 本地 HTTP 后端对齐内核（`server.py` 0.2.0）：新增 `POST /api/chat/stream`（SSE，复用 `process_stream`）、`POST /api/cancel`（`cancel_current`，客户端中途断开也触发）、`GET /api/cost`（`get_cost_summary`）；`HTTPServer` 改 `ThreadingHTTPServer`，否则长连接流式占死单线程、取消与状态请求排不进来；补 4 条接口测试，全量 501 passed（仅 sklearn 历史失败）。**未接前端**：index.html 仍用一次性 `/api/chat` | V2 |
| 2026-12-06 | 取消端到端接线（`core.py` 1.34.0 / `cli.py` 1.13.0）：保存活动引擎引用，新增 `cancel_current()` 通知引擎关闭活动连接；一次性/流式调用都在 `finally` 里 `close()` 并清引用；流式取消不计成败（不污染 p_fail）；`process_stream` 取消后只提示、不回退、不写历史；CLI 普通对话、`/plan`、`/orchestrate` 捕获 Ctrl+C 调 `cancel_current()` 并回主循环。补 4 条测试，全量 497 passed（仅 sklearn 历史失败）。**真机取消未验证（本机 Ollama 未运行）** | V2 |
| 2026-12-06 | 引擎收口四项（`engines/` 0.5.0）：① `cancel()` 取消生成——关闭活动连接，流式返回已收内容的“已取消”结果；② `capabilities` 改诚实值（`tools` 统一 False，`json_mode` 真实现）；③ `json_mode` 翻译成 Ollama `format=json` / OpenAI `response_format`，伪字段不外发；④ 429/5xx 单次重试。补 4 条测试，引擎 15 passed；全量 493 passed（仅 sklearn 历史失败）。**取消只有单测，本机 Ollama 未运行，真机未验证** | V2 |
| 2026-12-06 | 整体设计语言草案（`docs/design/design-language.md`）：从 134 套真实 DESIGN.md 解析统计（深色画布 16.9%、中性主色 36.4%、主色色相 210–240° 占 41.6%、正文 14/16px、间距 4px 网格、圆角双轨、mono 38.8%），据此给出元衡深色 token、字体链、组件规则与验收清单；按用户选择②只作参考层，暂不落仓库根 `DESIGN.md` | 前端 |
| 2026-12-06 | 云端流式补用量（`engines/openai_compat.py` 0.4.1）：有 key 时请求带 `stream_options.include_usage`，末帧 `usage` 走原有解析，流式 token 不再恒 0；服务端回 400（不认该字段）时自动去掉重试一次，流式不中断；本地无 key 不发该字段。补 2 条测试（带 key/不带 key 的载荷、400 回退）；全量 489 passed（仅 sklearn 历史失败） | V2 |
| 2026-12-06 | `max_calls` 改为硬上限（`orchestrator.py` 0.11.3）：规划失败审议、步失败审议、交叉验证不一致审议三处附加调用前都查预算，耗尽即停并注明原因；此前只有循环顶部检查，单步内可越过上限；补 3 条测试；全量 487 passed（仅 sklearn 历史失败） | V2 |
| 2026-12-06 | 内存归还可见 + 三系统 CI（`core.py` 1.33.0 / `cli.py` 1.12.0）：`get_status` 暴露 `last_release`，`/status` 显示上次归还是否成功、平台、原生调用名（真机输出“尚未卸载过模型”）；新增 `.github/workflows/kernel-matrix.yml`，ubuntu/macos/windows × Python 3.12 跑内存/引擎/规划/编排/记忆单测并执行一次真实 `release()`；全量 484 passed（仅 sklearn 历史失败） | V2 |
| 2026-12-06 | 跨平台内存归还（新增 `memrelease.py` 0.1.0 / `core.py` 1.32.0）：`release()` 先 `gc.collect()`，再按系统调原生接口——Windows `EmptyWorkingSet`、Linux `malloc_trim(0)`、macOS `malloc_zone_pressure_relief`；失败只返回原因不抛错；`unload_model` 卸载后自动调用。真机 **Windows 工作集 32.1MB → 1.0MB（释放 31.1MB）**；7 条三平台调度/回退测试；全量 483 passed（仅 sklearn 历史失败）。**仅 Windows 真机验证，Linux/macOS 分支为调度单测，未在真机运行** | V2 |
| 2026-12-06 | `/plan` 逐步流式 + 写法修正（`planner.py` 2.3.0 / `core.py` 1.30.0 / `cli.py` 1.11.0）：`execute` 新增 `on_step`、`execute_plan` 新增 `on_step`/`on_chunk`，模型步边收边显示；`/plan` 支持 `任务` 直接带任务（此前只认精确 `/plan`，带参会掉进普通对话——真机复现过）；真机 1 步问答 2 次调用、顺序正确；补 2 条测试 | V2 |
| 2026-12-06 | 代码审查修复（`core.py` 1.31.0 / `orchestrator.py` 0.11.2）：①流式调用漏记 `call_count`/`metrics`（影响 /cost 与失败率）；②备选模型也失败时不切回原模型；③`needs_user` 停止的任务仍写完成摘要（pending 查不到、handoff 误当已完成）；④流式失败沿用上轮回答长度决定休眠。前三条各补测试；全量 462 passed（仅 sklearn 历史失败）。**仍未修**：OpenAI 流式未请求 usage（token 记 0）、orchestrator `max_calls` 可被审议/复算越过 | V2 |
| 2026-12-06 | Python 侧固定开销实测：1.6KB 流块 JSON 解析 0.007ms、3KB 回答清理 0.005ms，合计对 653ms 热调用占 **0.0018%**；本机有 clang 22.1.8；结论：内核自身换语言无用户可见收益，重活已在引擎层（Ollama HTTP / llama.cpp / mistral.rs） | V2 |
| 2026-12-06 | 单模型 `/plan` 也接历史摘要（`task_memory.py` 0.1.2 / `core.py` 1.29.0 / `cli.py` 1.10.1 / `orchestrator.py` 0.11.1）：新增 `handoff_block` 统一两条规划路径的注入格式，`plan_task` 新增 `memory` 参数（缺省不读账本），`/plan` 传入真实 `TaskMemory()`；真机探针用真实账本验证提示词含“此前的任务摘要”与“常量”摘要；补 2 条测试；全量 458 passed（仅 sklearn 历史失败） | V2 |
| 2026-12-06 | 完成摘要承载信息（`orchestrator.py` 0.11.0）：新增 `_build_summary`，摘要 = 任务名 + 结论 + 前两条产物摘要（零模型调用，截断 300 字），不再只写“计划按承诺执行完毕”；真机 `/orchestrate` 摘要变成“任务：用一句话说明什么是常量；结果：…；产物：常量是指在程序中值不改变的量。”；全量 456 passed（仅 sklearn 历史失败）。旧摘要仍是空话，只影响历史 2 条 | V2 |
| 2026-12-06 | 历史摘要注入规划器（`planner.py` 2.2.0 / `orchestrator.py` 0.10.0）：`build_prompt` / `plan` 新增 `history`，最近 3 条完成任务摘要以独立块注入，明确“只续上下文、不照抄、不重复已完成的事”；跳过空摘要与当前任务自身摘要；`plan_cache` 键纳入摘要块防止旧计划套新上下文。真机用 `data/task_memory.jsonl` 复核：2 条真实摘要进入规划提示词；补 4 条测试；全量 456 passed（仅 sklearn 历史失败）。**暴露后续问题**：现有完成摘要多为“计划按承诺执行完毕”，信息量低，注入价值有限 | V2 |
| 2026-12-06 | 引擎超时归类（`engines/` 0.4.0 / `config.py` 1.2.5 / `core.py` 1.28.0）：一次性与流式调用都捕获 `requests` 超时，错误写明秒数与调整入口，不再落到“未知问题”；模型条目新增可选 `timeout`（正数秒，落盘前校验）并透传给引擎，缺省 60；真机 0.001s 超时：非流式 22ms、流式 15ms 即返回分类错误；补 4 条断言；全量 453 passed（仅 sklearn 历史失败） | V2 |
| 2026-12-06 | 编排逐步流式（`orchestrator.py` 0.9.0 / `core.py` 1.27.0 / `cli.py` 1.10.0）：新增 `on_plan`（计划就绪后回调，CLI 先打连接测试/分工/计划）与 `on_step`（每步执行前回调）；`core.chat_stream` 按指定模型流式且结束后恢复用户当前选择；CLI 只对模型步开流式，规划/审议/复算保持静默，local 值与失败步汇总前补打；回调抛错不阻断编排。补 3 条测试；真机 `/orchestrate` 2 次调用 / 414 进 82 出 / 15.57s，输出顺序正确；全量 451 passed（仅 sklearn 历史失败） | V2 |
| 2026-12-06 | CLI 接入网关策略切换（`guard_policy.py` 0.2.0 / `cli.py` 1.9.9）：新增 `set_mode`（校验后写环境变量，非法值不改动）与 `/guard` 命令——无参查看当前档位与动作，带参 strict/balanced/open 进程内切换；`/help` 与中/港/英三语言包同步；CLI 冒烟补 4 条命令，相关 8 条测试通过 | V2 |
| 2026-12-06 | 思考流接入内核（`engines/` 0.3.0 / `core.py` 1.26.0）：`EngineChunk.thinking` 单独承载思考；Ollama 解析 `message.thinking`、OpenAI 兼容解析 `reasoning_content/reasoning`，只置 `thinking_seen`、不进入答案；推理模型（名含 r1/qwq/reason/think 或 `thinking:true`）流式先给“（思考中…）”。真机 R1-1.5b 首活动 191–506ms、首答案 4315ms、620 字符思考不进答案；对照原方案首字约 7540ms。qwen2.5:7b 无提示、热首块 653ms、冷加载 8471ms。修 `first_token_ms` 被正文覆盖的记账 bug；补 2 条引擎测试 + 2 条 core 测试；全量 447 passed（仅 sklearn 历史失败） | V2 |
| 2026-12-06 | 直接对话接入三档策略（`core.py` 1.25.0）：`_guard_precheck` 失败按 strict/balanced/open 回落；strict 时 `process`/`process_stream` 直接拒绝并提示；balanced 写 `data_class=secret` 让路由只选本地；原“埋点绝不阻断”测试改为三档断言；全量 443 passed（仅 sklearn 历史失败） | V2 |
| 2026-12-06 | 网关失败三档分层（`guard_policy.py` 0.1.0 / `orchestrator.py` 0.8.0）：`YUANHENG_GUARD_POLICY=strict|balanced|open`；strict 失败即拒（含未配置网关），balanced 失败按 secret 只准本地，open 保持旧放行；逐步网关也检查 deny。未配置网关不算故障（strict 除外）。新增 5 条策略测试；全量 441 passed（仅 sklearn 历史失败） | V2 |
| 2026-12-06 | 提示词只留英文（`prompts.py` 0.3.0）：删除中文默认提示与 `YUANHENG_PROMPT_LANG` 开关，提示词内不再含任何中文字符，降低外部平台按中文特征触发的概率；`YUANHENG_SYSTEM_PROMPT` 保留为整体覆盖出口。测试新增“提示词无中文”断言；全量 436 passed；真机默认输出 `Hi.` / 251 进 3 出。其余文件未做删除：全仓库只有 `prompts.py` 承担提示词与清理，无重复可隔离 | V2 |
| 2026-12-06 | 提示词中英双语（`prompts.py` 0.2.0）：新增 `DEFAULT_SYSTEM_PROMPT_EN`，与中文版逐条对齐；`YUANHENG_PROMPT_LANG=en` 切全英文，`YUANHENG_SYSTEM_PROMPT` 仍可整体覆盖；`clean_output` 去行尾空格但保留代码缩进。审视结果：全仓库只有 `prompts.py` 同时含系统提示与答案清理，`farquest/routing/guard_intent.py` 的提示属安全判定，职责不同不合并。补 2 条测试；全量 436 passed；真机 7B 英文模式 `Hello.` / 252 进 3 出 | V2 |
| 2026-12-05 | 系统提示词 + 输出清理（`prompts.py` 0.1.0 / `core.py` 1.24.0）：一条短系统提示（直接、简短、不展示思考）注入 `_build_messages`，`YUANHENG_SYSTEM_PROMPT` 可整体替换或置空关闭；`clean_output` 只删 `think` 块与特殊 token，不动正常措辞；`_finalize` 先清理再落历史。补 3 条测试；全量 434 passed；真机 7B 235 进 / 2 出 | V2 |
| 2026-12-05 | 温启动策略（`device_profile.py` 0.3.0 / `core.py` 1.23.0）：实测 7B 热调用首块 0.32s、卸载后 1 秒重启 3.28s（≈冷启动 3.62s）→ 卸载换不来温启动。改为 `retention_plan`：常驻 > 可用内存 80% 立即卸载；短回答且首块 <3s 保留 2 秒温窗口（下一句热启动）；长回答或首块慢则卸载。补 1 条测试；全量 431 passed | V2 |
| 2026-12-05 | 背压：数据驱动休息（`device_profile.py` 0.2.0 / `core.py` 1.22.0）：`rest_seconds` 按回答长度 10/20/30 档，可用内存 <1500MB +10s、首块 >3000ms +5s，封顶 45s；`rest()` 不再固定睡眠，先卸载再按需休息。补 1 条测试；全量 430 passed。**同 GGUF A/B 被环境阻塞**：本机无 llama-server/llama-cli、无本地 GGUF；远端 <内网主机> 仅 Ollama（8080 为无关网页服务），需另装引擎或下载 GGUF 才能做 | V2 |
| 2026-12-05 | CLI 流式打印（`core.py` 1.21.0 / `cli.py` 1.9.8）：抽出 `_build_messages` / `_finalize`，新增 `process_stream`，普通对话边收边显示，结束后照常落历史、抽事实、自检与动态休眠；中途失败保留已到内容并追加回退结果。真机 7B 对话通过（AI: 你好！…）；全量待跑 | V2 |
| 2026-12-05 | 流式引擎（`engines/` 0.2.0 / `core.py` 1.20.0）：`generate_stream` 返回 `EngineChunk`——Ollama 走 NDJSON、OpenAI 兼容走 SSE，首块延迟单独记录；`_call_chat_stream` 逐段 yield，错误进 `last_stream_error` 不抛异常。修掉 OpenAI 流末尾 `choices: []` 的越界。8 条引擎相关测试通过；真机 3B 首块 1992ms、38 进 10 出。CLI 流式打印下一步接 | V2 |
| 2026-12-05 | 内核边界重划 + 引擎适配层（`engines/` 0.1.0 / `core.py` 1.19.0）：Commons 只依赖 `Engine.generate -> EngineResult`，不再拼协议；`OllamaEngine` 与 `OpenAICompatEngine` 覆盖 Ollama / 云端 / llama.cpp / mistral.rs，额外解析 llama.cpp `timings` 得首 token 延迟；模型配置容器、模型池、`/device apply` 划为外围，不再进内核。5 条引擎测试通过；真机 3B 走新链路：35 进 / 2 出 / 3.63s / TTFT 3593ms | V2 |
| 2026-12-05 | 老设备自动档位（`device_profile.py` 0.1.0 / `config.py` 1.2.4 / `cli.py` 1.9.7）：`/device` 探测 CPU 核数与内存，按实测给线程/ctx/keep_alive/模型档位；`/device apply` 一键写入当前模型并校验落盘。规则：线程=核数封顶 8（实测 4 线程已接近 8 线程）、内存<8GB→ctx1024/3B、<16GB→ctx2048/7B、未知内存→保守 2048、常驻>总内存 60% 判不适合。补 4 条测试；全量待跑 | V2 |
| 2026-12-05 | 引擎协议层（`core.py` 1.18.0 / `config.py` 1.2.3）：新增 `api_style`（ollama/openai），**协议不再由 local/cloud 决定**——本地 Rust/C++ 引擎（mistral.rs、llama.cpp server）用 `type=local` + `api_style=openai` 直连 `/v1/chat/completions`，本地引擎无 key 不加鉴权头，非 Ollama 引擎不调用 Ollama 卸载；`engine_bench.py` 同步支持 openai 风格，便于同一脚本做引擎 A/B。补 3 条测试，相关 8 passed | V2 |
| 2026-12-05 | 老设备推理调优（`core.py` 1.17.0 / `config.py` 1.2.3 / `tools/engine_bench.py`）：本地分支透传模型条目的 `options`（num_ctx/num_thread）与 `keep_alive`，云端不注入；配置落盘前校验这两类字段。实测（qwen2.5:7b，CPU、4280MB、ctx2048）：冷加载 9.72s vs 热 1.76s；线程 2/4/8 → 9.07/12.87/13.64 tok/s（4 线程后收益递减）；ctx 512/2048/4096 在 36 token 短提示下均 ≈13.8 tok/s（短提示不受 ctx 影响）；qwen2.5:3b 4 线程 28.9 tok/s，是 7b 的 2.24 倍。结果落 `experiments/engine_bench.csv`。**Rust 引擎未实测、不宣称收益**：Python 网关单次调用开销约 3µs，瓶颈在生成速度与换载，不在语言；若要换引擎，须同一 GGUF、同一提示集做 A/B，判据为吞吐 +20% 或加载 -30% | V2 |
| 2026-12-05 | 任务记忆接入编排（`orchestrator.py` 0.7.0 / `task_memory.py` 0.1.1 / `cli.py` 1.9.6）：规划、local 步、模型步、交叉验证复算逐步记账（角色/模型类型/token/秒/分支），所有出口统一写完成摘要，崩溃或中途返回不再让任务静默消失；记忆写失败只影响观测、不阻断编排；完成摘要区分"规划记录"与"执行步"，步数按 step_id 去重。新增 `/trace` 倒查（最近任务 / 未完成数 / 单任务逐步）。真实冒烟：`/orchestrate 写一个加法函数并说明用法` → 2 次调用 / 443 进 294 出 / 46.5s；`/trace last` 读回 plan 1.554s、answer 43.831s、summary 1步/0错误/45.385s。全量 416 passed（仅 sklearn 历史失败） | V2 |
| 2026-12-05 | 资源索引接入 CLI（`cli.py` 1.9.5 / `resource_index.py` 0.1.1）：新增 `/index` 刷新索引、`/find <关键词>` 按名称 3 / 描述 2 / 路径 1 检索；缓存缺失自动重建；外部技能插件目录可用 `YUANHENG_INDEX_ROOTS` 追加，不把绝对路径写死进仓库。技能检索补两处：.md 优先读 SKILL.md frontmatter 的 description；跳过规则按相对路径判断，`.trae-cn` 这类点目录不再整棵漏掉。实测仓库索引 607 条（code 251 / data 152 / doc 107 / file 75 / config 20），外部插件库 3270 条，检索"演示文稿"命中 lark-slides；全量 415 passed（仅 sklearn 历史失败） | V2 |
| 2026-12-05 | 缓存真实冒烟（2 轮，ratio=0.5）：第 1 轮 4 次调用 / 53.53s，1 处文本不同被判功能等价（`equivalent_diffs=1`，未升级）；第 2 轮计划命中缓存 → 1 次调用 / 3.59s。暴露漏抽：第 2 轮产物无代码块 → 未抽查；已修（0.5.1 步骤说明含代码关键词也算代码步）。结果 `experiments/orchestrator_cache_smoke.csv` | V2 |
| 2026-12-05 | 计划缓存进产品：`cli.py` 1.9.3 的 `/orchestrate` 使用会话级 `plan_cache`，同一任务重复编排省 1 次规划调用；CLI 冒烟与编排测试通过 | V2 |
| 2026-12-05 | 计划缓存：`orchestrator.py` 0.5.0 新增可选 `plan_cache`（任务+规划模型为键，命中则跳过规划调用、`plan.source=cache`）；比例扫描脚本加 `--reuse-plan`，使三档比例固定同一计划，符合单变量纪律。测试 14 passed；**尚未用缓存重跑比例扫描** | V2 |
| 2026-12-05 | 功能等价审议：`orchestrator.py` 0.4.0 新增 `_review_mismatch`——交叉验证文本不一致时，仍只用 1 次审议调用，同时判 `equivalent` 与 `confirmed`；等价则计入 `equivalent_diffs` 并继续，不再升级用户。补 1 条测试（13 passed）。真实单轮冒烟（ratio=0.5，qwen2.5:7b 执行 / qwen2.5:3b 复算与审议）：仍升级，审议判"两者的实现逻辑不同"，`equivalent_diffs=0`，墙钟 101 秒 → 等价判定受限于 3b 审议员能力；本轮**不宣称升级率改善**，下一步换更强审议或加可执行测试 | V2 |
| 2026-12-05 | 成本记账补齐：`orchestrator.py` 0.3.0 新增 `usage_getter`，6 处模型调用后累计 token，`run()` 返回 `tokens_in/tokens_out/seconds`；`/orchestrate` 打印三项成本；比例扫描脚本同步加列。测试 13 passed（编排+CLI）。依据：上一轮实测 2 次调用耗 33 秒，证明"调用次数≠成本" | V2 |
| 2026-12-05 | 比例扫描实跑（5 轮 × 3 比例）：本地 qwen2.5:7b 规划/执行，qwen2.5:3b 复算/审议。ratio=0 均值 2.20 次调用、1/5 问用户；0.5 均值 3.60、4 次不一致全部升级；1.0 均值 3.20、3 次不一致全部升级。**结论：该任务下 ratio=0 最优；瓶颈是字符串比对的精度，不是比例本身**。新增 `experiments/orchestrator_ratio_sweep.py`，结果 `experiments/orchestrator_ratio_runs.csv`。同批实测发现模型抖动：单轮 2 次调用墙钟 18–64 秒，耗时在 CPU 生成与换载，不在调用次数 | V2 |
| 2026-12-05 | 新增 `qwen2.5:3b` 本地条目（.68），作为快速复核/审议模型；`orchestrator.py` 0.2.2 结果增加 `local_steps` 统计 | V2 |
| 2026-12-04 | 交叉验证口径改进 + 首次真实比例扫描：`orchestrator.py` 0.2.1 的 `_normalize` 改为抽代码块/去注释/折叠空白，抽查条件从 `action==code` 扩到「answer 产物含代码块」（规划器常把写代码标成 answer）。本地两模型（qwen2.5:7b 规划+执行，deepseek-r1:1.5b 复算）扫 ratio ∈ {0, 0.5, 1.0}：0 → 1 步/2 次调用；0.5 → 3 步（answer,code,answer）/8 次调用/2 处不一致均被审议放行；1.0 → 1 步/2 次调用（该次计划未产代码块）。结果 `experiments/orchestrator_ratio.csv`。**这是冒烟，不是达标实验**：单任务单轮，未做 ≥5 种子，不据此宣称最优比例 | V2 |
| 2026-12-04 | 本地零调用动作：新增 `yuanheng/local_ops.py` 0.1.0（count_text/hash_text/json_check/now/file_stats；只读、仓库内相对路径、未知操作 fail-closed）；`planner.py` 2.1.0 新增 `local` 动作（规划注入清单，local 步不计 calls）；`core.py` 1.16.0、`orchestrator.py` 0.2.0、CLI 1.9.1 全部接入。新增测试 12 条，相关 29 passed；全量 367 passed（唯一失败仍是 sklearn 缺失）。计划里可把确定性活儿交给本地代码，直接减少模型调用 | V2 |
| 2026-12-04 | 内网配置迁移：`models.json` 本地地址 `<内网主机A>` → **`<内网主机B>`**，并新增 `deepseek-r1:1.5b`（服务器实际标签；用户口述的 0.5B 在该主机上不存在，按实测标签配置）。首轮连接测试 3 次（tags + 真实 chat 各一次）：qwen2.5:7b tags 236/40/49ms、chat 13923/471/562ms；deepseek-r1:1.5b tags 27/42/14ms、chat 3554/1291/1010ms，6/6 全部 200。结果 `experiments/local_models_connectivity.csv`；可达记录追加 `data/model_reachability.jsonl`。发现：R1 在 `num_predict=8` 下思考占满预算，正文可能为空（第 1 次即如此），连接正常 | V2 |
| 2026-12-05 | M 线回归主线：链路 4 跨设备迁移通过（win→linux / linux→win，torch 2.14.1 / 2.14.0；参数 sha 一致，logits 差 7.63e-6 / 5.72e-6；v2 atol 1e-4 + 随机扰对照 0.537）。尺子教训：整矩阵加常数会被 LayerNorm 平移不变性吃掉（加 0.1 只改 7.6e-6），对照必须用零均值随机扰动。近几轮 COPA 探针属 §15 创新，不计入主线 80% | M |
| 2026-12-05 | 链路 4 续训闭合：win↔linux 双向各续训 5 步，loss 最大差 1.91e-6（相对 7.6e-8）；去掉优化器状态的对照偏离 1.515 被检出；同机续训逐位一致。局限：无 dropout、batch 预存、仅 5 步。`link4_continue.py` / `link4_continue.csv` | M |
| 2026-12-06 | G 线技术报告 `docs/paper/static-hash-note.md`（数据来自 M 线 B 臂）：哈希静态记忆工程可制作但被精确字典全面支配（top1 0.2436 vs 0.2468、内存 368 vs 64MB、延迟 7.5 vs 1.6µs）；三条旧主张证伪；不改变结构冻结，不投产。 | G/M |
| 2026-12-06 | M 线中间路线 P0（纯统计）：`alloc_probe.py` 读 `data/f_events/2026-12.jsonl`（请求级 950 条 real）与 `orchestrator_ratio_*.csv`。a(模型请求)=90.1%（CI 82.3–94.7%）、a(含审计)=99.1%、a(只看 verdict)=7.3%；c1/c0=1.825（配对 t=1.64，未显著）/2.564；成本倍数 1.74–2.41 倍，压到 1.30× 需 a≤36.4%。缺口：无 token 字段、cost_yuan 全 0、模型请求 session_id 全空、无检索标记。结果 `experiments/model/alloc_batch1.csv`，图 `docs/figs/alloc_cost.png`；判「讨论稿，未验证」，P1/P2 未启动 | M |

---

## 5. 判据与口径校订（M 线）

> 来源：2026-11-25 对《一页说清：模型要求、主旨、项目任务》的核对。**已确认错误项必须先改口径再跑实验。**

### 5.1 必须改（不改会失真）

| # | 原文 | 问题 | 改为 |
|:---|:---|:---|:---|
| 1 | 链路 4「通过（小尺度）」 | 判据含"可迁移"，但证据写"跨设备与续训未测" | 「部分通过：存取 ✓，迁移未测」 |
| 2 | 链路 1「验证集功效 <10%」 | 功效（power）是统计量，应 ≥0.8；<10% 实际指验证集占比 | 「验证集占比 <10%，功效未计算」 |
| 3 | 「硬件全面成本」 | 公式只含折旧 + 电费，缺运维、网络、存储、备件；8760 h 为满载上界 | 改名「硬件持有成本（折旧 + 电费）」，或补运维系数 |
| 4 | 硬规则 2 称「S-6 已验」，尺子表称「S-6 随 L1 落地」 | 同一编号两种状态 | 拆为 S-6a（已验）/ S-6b（待 L1） |
| 5 | 「宪法」同时指训练宪法与模型宪法 | 一词两义 | 前者称「实验铁律」，后者称「模型宪法」 |

### 5.2 建议改（严谨性与可索引）

| # | 项 | 改法 |
|:---|:---|:---|
| 6 | 结构声明用 H2，与可证伪假设 H1/H2/H3 撞号；Q1–Q5 未定义 | 结构声明改 D1/D2/D3；Q1–Q5 加一句定义或删编号 |
| 7 | 「S-4 对照 2.87」「状态差 1.147」 | 补单位与口径（差值定义、量纲） |
| 8 | L0 冻结「v1.0」与论文 v1.0 撞名 | 改 `L0-freeze-1` |
| 9 | 「L1 机制 <100M」而 L1-full = 100M | 统一为 ≤100M |
| 10 | 不做端到端多模态训练，却要求「多模态有好的水平」 | 明写能力来源：接口就绪 + 外部模型拼接 |
| 11 | 「壁垒建在别人不愿意做上」为结论 | 降为待验证假设，不用作论证前提 |
| 12 | 一页说明无判据原文位置 | 每项后加文件路径锚点，供其他会话索引 |

### 5.3 核验无误

- TCO 四则：2666.7 + 1576.8 = 4243.5；÷1e6 = 0.00424 元；只算电费 1577 元，低估 62.8% ≈ 63%。
- 六链路状态、五条约束、七项尺子（5 + S-2 + S-6 = 7）与 TASKS.md §2 一致。

---

## 6. 数据审计记录

### 6.1 `data/f_events/2026-11.jsonl`（2026-11-27 审计）

**结论：不可用于更新论文，判为无效证据。**

| 项 | 实测 | 判断 |
|:---|:---|:---|
| 条数 / 坏行 | 116 / 0 | 格式合规 |
| `source` | 116 条全部 `replay` | 非真实使用，违反「真实数据只能来自真实使用」 |
| `latency_ms` | 112 条为 0.0 | 判定链未真实执行 |
| `cost_yuan` | 全 0 | 无模型调用，链路空转 |
| FN 的 `layer_hits` | 全部为空数组 | 检测器未收到输入 |
| 会话 / 时间跨度 | 3 会话 / 12 分钟 | 无法排除重复回放 |
| 敏感度 | 24/64 = 37.5% | 与论文 0.985 冲突，写入即自相矛盾 |
| 特异度 | 34/48 = 70.8% | 同上 |
| 样本 ID | 无 | 无法逐样本对齐、无法去重 |

### 6.2 必须修的管线缺陷（F 线）

1. 回放必须调用 `GuardPipeline.check()` 并记录真实耗时（`time.perf_counter`），不得用构造好的 `GuardResult` 直接写盘
2. schema 增 `sample_id`、`run_id`、`reason`（FN 必填，指明该拦未拦的层）
3. 同 `sample_id` 在 `run_id` 内只允许一条，重跑换 `run_id`
4. `source=real` 的数据必须来自 MCP 实际调用，回放不得冒充

### 6.3 生效规则

**回放数据只能用于「管线自检」，不得进入论文、不得进入训练集。** 论文数字只在 `source=real` 或修复后的回放（有 `sample_id` + 真实 latency）上更新。

## [2026-11-30 夜间] 两台机器的任务下达

| 机器 | 任务 | 产物 | 判据 | 守护 |
|:---|:---|:---|:---|:---|
| Ubuntu（16 核） | O2：10M 地址消融，5 种子 × 2 臂，lr=1e-4 | `big_pos1d.csv` / `big_addr2d.csv` | addr2d ≥ pos1d+0.20 且 t 超临界 | cron `resume_big.sh`（10 分钟自检） |
| Ubuntu（队尾） | O1 跨机复现：N∈{32,64,128} × q∈{1,4,16} × 5 种子 | `num_io_grid_ubuntu.csv` | 同 O1 | cron `queue_after_big.sh`（等 10M 结束才启动） |
| 本机（Windows） | O1：监督密度网格，45 次 | `num_io_grid.csv` | N=64,q=16 ≥0.80；N=128,q=16 ≥0.50 | `--resume`，中断可续 |

跨机同判据 = 独立复现，用来排除机器/线程数差异。

---

## 6. 2026-11-30 B 阶段收口 + V1–V3（M 线）

| 编号 | 内容 | 结果 | 判据 | 文件 |
|:---|:---|:---|:---|:---|
| B | L=512 真实文本三臂 | full 0.9997 / addr 0.4780 / pos 0.4531 | addr ≥ full+0.05 不成立 → 停 | `long_ctx.csv` |
| V1 | q=4 收尾，q∈{4,16} 网格关闭 | full 0.9995 / addr 0.0146 / pos 0.0270 | 结论不变 | `long_ctx_q4.csv` |
| V2 | 归因：只压 32 个事实位 | addr 0.7773 / pos 0.8645（全序列 0.481/0.442） | 背景占槽为主因（+0.30~0.42） | `long_ctx_slotonly.csv` / `long_ctx_samecorpus.csv` |
| V3 | distilgpt2 外部基线 | tpp≈0.515 < 10 | 纸面否决，不跑 | — |
| L3 | 链路 3 数据核对 | 423 条、字段齐全、脱敏 0 泄漏、real 72.6% | 训练/评测隔离仍缺 | `data/f_events/2026-11.jsonl` |
| L1 | 链路 1 梯度健康 | 三族 × 5 种子 × 300 步，G1–G4 全成立 | 无 nan/inf，梯度中位数 6.42 | `link1_gradcheck.py` / `link1_grad.csv` |
| L5 | 链路 5 可复现 | RNG 入 ckpt，续跑逐位相同，失效对照不同 | R1–R3 通过 | `link5_repro.py` / `link5_repro.csv` |
| L3b | 链路 3 切分 | 432 行 / 5 会话；train 384 / eval 48，eval 占比 0.111 | S3 未过；eval 零 real，等 ≥20 会话 | `link3_split.py` / `splits/` |
| L6 | 链路 6 评测 + 服务 | E1/E2 PASS；MCP SELFTEST OK，三态正确 | 通过（本尺度） | `eval_ckpt.py` / `farquest/mcp_server.py` |
| L2 | 链路 2 配置放大 | 同尺寸稳定；放大需 GPU | **未验证，不伪造** | — |
| L4m | 链路 4 跨设备迁移 + 续训（2026-12-05） | 迁移：win→linux logits 差 7.63e-6、linux→win 5.72e-6；续训：双向 5 步 loss 差均 1.91e-6 | v2 通过（atol 1e-4 + 随机扰对照 0.537）；续训对照（丢优化器状态）偏离 1.515 被检出 | `link4_migrate.py` / `link4_continue.py` / `link4_migrate_v2.csv` / `link4_continue.csv` |

> **口径登记（2026-12-05）**：COPA §15 探针（反事实 / 生成 / 在线修正 + 跨容量复核）只用于能力评估、不参与训练，属创新侧（§8.3 的 ≤20% 配额）；数据源为公开人工标注 COPA，不经 F 线，按「评估数据例外」登记，不写入训练集。主线仍以六链路为准，近几轮探针不计入主线投入。

> **待验收（q4 保真探针，判据先行）**：部署模型 `qwen2.5:7b` 实测为 **Q4_K_M**（4.7GB），但 COPA 结论来自 fp32 0.5B/1.5B。先在 1.5B 上比「原件 vs q4」：固定 100 条上下文，top-1 一致率 ≥95%、top-10 重合 ≥90%、COPA 决策翻转率 ≤5%；没过则 q4 不能承载 fp 结论。7B 原件 fp16 约 15.2GB > 本机 13GB 可用内存，**不能直接测**；只能退而做 q4-vs-q8（约 8.1GB）近似。

> **论文靶点（2026-12-06 预登记）**：暂定《4-bit 量化是否改变模型的选择？——决策级保真度研究》。H：1.5B 上 q4_K_M 相对 fp16 的 COPA 决策翻转 ≤5%，且 PPL 变化低估翻转。臂：fp16(HF) / q8 / q4_K_M(Ollama)。指标：top-1 一致率、决策翻转率、平均 |Δlogprob|、held-out PPL、PPL 差与逐条翻转的相关。判据：翻转 ≤5% 且一致率 ≥95% 为过；>10% 记「部署不安全」。对照：q4 vs q4 必须 0 翻转；字母打分法先在 fp16 上用 20 条与 `choice_logprob` 对齐验证，不齐则改用生成式打分。算力分配：Ubuntu 跑全部推理；本机只改脚本/汇总。

> **两线论文计划（2026-12-06）**
> - **方向 A（模型侧压缩）**：4-bit 量化是否改变决策（1.5B，fp16 vs q4；判据见上）。
> - **方向 B（记忆侧压缩）**：长键 LSH 的收益边界（键长 8/32/128；exact vs hash；指标 top1 / 内存 / 延迟；找精确与哈希的交叉点）。
> - **共同主题**：压缩换来了什么、失去了什么；两条都按预登记 + 对照 + 可复现执行。
> - **评级规则**：A（预登记 + 对照 + 跨模型/语料复现）＞ B（预登记 + 对照，单模型/单语料）＞ C（仅观察，无对照）。
> - **传播映射**：A → 技术帖（知乎 / 掘金 / 公众号）；B → 抖音科普（3 分钟“撞桶实验”演示）。
> - **当前预期**：A 为 B+（单模型；补 7B q8 可到 A−）；B 为 B（找到交叉点）或 C（无交叉点，按负结果发）。
> - **算力**：全部推理/扫描在 Ubuntu；本机只写脚本、汇总、成稿。

> **A 结果（2026-12-06，已跑完）**：`quant_fidelity.py`；对齐 20 条时字母打分/生成式与 `choice_logprob` 均只一致 15/20（0.75）→ 按预登记改**生成式判定**并记录口径变更。val 100：一致 0.950、翻转 0.050（CI 0.0215–0.1118）、准确率 0.91→0.86、q4 重复 0 翻转；test 498（1 条无效）：一致 0.938、翻转 **0.0622**（CI 0.0441–0.0868）、重复 0 翻转。翻转集中在近邻：bf16 margin ≥2 nats 门控后翻转 0.30%（覆盖 67.3%）；仅用 q4 margin ≥2 为 2.16%（覆盖 83.6%）。**判读：未过 5% 及格线，但未触发 10% 不安全线；4-bit 非决策中性，关键路径需 margin 门控/升级臂。** 评级 **B+**（补 q8、顺序互换、跨家族可到 A−）。报告 `docs/paper/quant-fidelity-note.md`；CSV `quant_fidelity_results.csv` / `_test.csv` / `_align.csv`。

> **B 结果（2026-12-06，已跑完）**：`b_arm.py --n {3,8,32,128}`，3 种子；`b_arm_longkey.csv`（96 行）。键长 3 时 seen 覆盖 7162 条，8 时 52 条，**32/128 为 0**（精确匹配无题可答）。seen 池 top1：n=3 exact 0.2430 vs hash 0.2400；n=8 两者均 0.4423（打平）；但 hash 内存 368/469MB vs exact 63.6/77.0MB（贵 5.8–6.1 倍）、延迟慢 4.6–5 倍。unseen 池：exact≈0–0.8%，hash 0.3–0.7% 且碰撞后错误率 **99.2–99.5%**；失效对照 `hash_fail` 碰撞错误率 85–90%，证明指标有效。**结论：本规模下无交叉点，负结果。** 评级 **C**（单语料/单规模；`hash` 为整键桶哈希，非 LSH）。报告 `docs/paper/hash-longkey-note.md`。

> **传播稿（2026-12-06，草稿，未发布）**：A → `docs/posts/tech-post-quant-decision.md`（知乎/掘金/公众号）；B → `docs/posts/douyin-hash-collision.md`（抖音 3 分钟撞桶实验）。发布前须再核一遍数字与脱敏，不虚构未跑出的指标（PPL 未测）。

> **方向 C 预登记（2026-12-06，前沿创新，跑前写死）**：翻转预警器——只用 q4 自身信号（字母 margin / 选项左右互换一致性 / 3 次采样自一致率）预测「bf16 与 q4 决策是否翻转」。判据：order AUC ≥0.65、sc AUC ≥0.70；三项 OR 规则在覆盖率 ≥50% 时把翻转率压到 ≤2% → 判「可部署预警」；三特征 AUC 全 <0.60 → 记「翻转不可由行为信号预测」负结果。对照：随机特征 AUC≈0.5、奇偶分半各报。成本 ≤1 小时；脚本 `flip_guard.py`，产物 `flip_guard_features.csv` / `flip_guard_summary.csv` / `flip_guard_rule.csv`。

> **C 结果（2026-12-06，已跑完）**：498 条、31 次翻转。AUC：order **0.740**（奇 0.716 / 偶 0.758，过 0.65）、sc 0.608（未过 0.70）、margin **0.473（≈随机）**、三项秩平均 0.684。OR 规则 τ=2：升级 22.3%、召回 87.1%、留存 77.7% 的翻转率 **1.03%**；τ=3：升级 29.7%、召回 93.5%、留存 70.3% 的翻转率 **0.57%** → 预登记「留存 ≥50% 且 ≤2%」成立，判「可部署预警」。**核心反直觉结论：q4 置信度不能预测翻转，选项顺序敏感性才是强信号。** 评级 **B**（单模型单基准；换 0.5B/3B 或第二个二选一任务可到 A−）。报告 `docs/paper/flip-guard-note.md`；评估 `docs/paper/direction-value-allocation.md`。修复过一次规则汇总的类型 bug（int 与字符串比较导致 order 信号静默丢失），已记 `debug_experience.md`。

**结构线状态（2026-12-06 用户授权）**：冻结仅针对 HINNI 基座本身；用户确认「选择只要做好证明就可以开」，按 **T1'** 先开 G2 低秩调制等算力验证，目标是有限算力下压出性价比。证明包 = 预登记判据 + iso-FLOPs + 5 种子 + 随机调制失效对照 + 结果 CSV + 负结果照发；单结构 ≤2 小时 CPU、≤1 天日历，超限先出中间判据再申请。其余主线仍按 80/20 投：链路 1 补梯度范数、链路 3 补采样窗口与训练/评测 split、链路 5 建 run 目录规范（RNG 入 ckpt 已完成）；链路 4 在小尺度已闭合，向 100M 的放大验证随 L2 一起排队（缺 GPU）。

> **T1' 任务卡（2026-12-06，已执行，负结果）**：G2 低秩调制 vs G0 裸循环 vs G3 独立层（iso-FLOPs）。
> - 基线：G0 重跑同实现版 5 种子 **1.1742**（sd 0.0098）；旧 G0 1.1806 作为外部参照。
> - G2：每步 LoRA（rank=4）加在 `attn.out` 与 MLP 两个 Linear 上，增量 27,648 = G3 的 5.5%（C2 通过）。
> - 数据/规模：`mod_lm.py` 复用 `paper_lm.py` 的语料与固定验证集（5M 字符、d=144、k=2、9000 步），1 种子先测墙钟。
> - 结果：G2 **1.1773**（sd 0.0082），配对差 +0.0031（t=0.77，df=4，不显著）→ **C1 失败**；按预登记停线，rand/g3 未跑。
> - 判定：调制线关闭，记负结果；结构类再开需等「融合体 ≥ 最强单模」的可复现证据。
> - 产物：`mod_lm.py`、`mod_lm_batch1.csv`、`mod_lm_smoke.csv`。

---

## 7. 断电暂停（2026-11-30 夜）与恢复步骤

**已暂停并验证**（Ubuntu，原 crontab 备份在 `/home/kai/crontab.bak_20261130`）：

| 自动任务 | 处置 |
|:---|:---|
| `@reboot autorestart_train_v9.sh`（1.5B 自动续训） | 已加 `#PAUSED_20261130` |
| `*/10 resume_big.sh`（每 10 分钟拉 big_ablation） | 已加 `#PAUSED_20261130` |
| `*/10 queue_after_big.sh`（每 10 分钟拉 num_io 网格） | 已加 `#PAUSED_20261130` |

实验残留进程已清（0）。本机无训练进程。

**12-01 21:00 来电后恢复顺序**：
1. **先找 Ubuntu IP**（DHCP 会变）：`arp -a` 看 `192.168.2.x` 邻居，逐个 `Test-NetConnection -Port 8766`；命中后设 `AIR_BRIDGE=http://<ip>:8766/run`
2. 恢复定时任务：`crontab /home/kai/crontab.bak_20261130`
3. 按优先级开工：链路 1 补梯度范数 → 链路 3 补采样窗口与训练/评测 split → 链路 5 建 run 目录 + RNG 入 checkpoint
4. 结构创新仍冻结（§8），解冻条件见 `docs/hinni-external-review.md` §7

**本次已保存**：`long_ctx.csv`、`long_ctx_q4.csv`、`long_ctx_slotonly.csv`、`long_ctx_samecorpus.csv`；`RESEARCH_NOTES.md` 的 B/V2/V3/V1 四条；本文件 §6 汇总表。

---

## 2026-12-14 目录整理登记

| 项 | 内容 | 归属 |
|:---|:---|:---|
| `hermes_core/` 登记 | WORKSPACE_MAP 由「待确认只读」改为内核线（模型层）已登记；新增 `README.md`（模块/CLI/测试/产物去向）、`.gitignore`（/target） | 内核线 |
| 实测产物迁出 `hermes_core/examples/` | `metrics.measured.json` → `experiments/model/hermes_metrics_measured.json`；`score_config.measured.json` → `experiments/model/hermes_score_config_measured.json` | 内核线 → M 线 |
| 数学图迁入 M 线 | `docs/figs/kv_cache_200m.png|.md` → `experiments/model/hermes_kv_cache_200m.png|.md`（用户 2026-12-14 要求；MATH_JOURNAL M-37 路径同步） | M 线 |
| yuanheng 索引 | 新增 `yuanheng/INDEX.md`：模块职责、入口、路由策略速查；**不改源码、不动子目录** | 内核线 |

## 2026-12-16 拼接与硬上限（任务管理常驻条款）

- **一体两壳**：Python（yuanheng）保留主壳：聊天/流式/UI/记忆/卸载计时器；Rust（hermes_core）保留分配/验证/升级/安全/经验索引；边界只传 JSON，失败一律降级回 Python 旧路径。
- **共享数据四件**：`examples/models.json`（模型能力）、`experiments/model/capabilities.json`（能力索引）、`experiments/model/experience.jsonl`（验证过的问答）、`data/model_reviews/*.jsonl`（审查记录）。四件只增不改口径，任何一方写入必须带 `source` 字段。
- **硬上限（不可越过）**：单任务成本 ≤ 基线 × 1.2；质量（契约通过率）必须 > 基线；超限即判失败并回退，不允许"再试一次"。
- **轻思考预算**：每个任务只保留 ≤120 token 的结论式思考（选谁、为什么、失败规则），过程不落盘；超过预算的推理视为成本超限。
- **模型冲击下的稳定**：能力契约与任务类型是抽象层，换模型只换 `models.json` 里的 tag 与 `quality_prior`；不得把某个模型名硬编码进路由或验收。
- **积累字段**：每条任务记录必须带 `judge`（判据）、`result`（过/不过）、`lesson`（一句话）三列，供后续测试与后训练复用。

## 2026-12-17 归档与内核收口登记

| 项 | 内容 | 归属 |
|:---|:---|:---|
| 实验归档（B 方案） | `tools/archive_experiments.py --keep-2 --yes`：127 族中保留最新 2 份，移动 75 份到 `experiments/model/archive/`，目录剩 197 份，**删除 0** | M 线 |
| yuanheng 内核新增 | `acceptance.py`（Python 验收契约）、`stepplan.py`（步骤计划）、`plan_runner.py`（拓扑执行）、`plugin_adapter.py`（插件清单校验）、`dashboard.py`（观测行）、`toolbox.py`（白名单工具通道）、`gate.py`（并发闸门）、`kernel_bridge.py`；`/api/plan` 入口接入 `server.py` | 内核线（yuanheng） |
| 经验库 | `experience.py` 加 `ttl_days=30` 过期与 `model` 作用域，跨模型不再误命中 | 内核线（yuanheng） |
| 误删修复 | `tests/test_planner.py` 曾被误删（229 行 / 20 测试），已 `git checkout` 恢复并跑通；Python 基线由 581 修正为 **601 passed** | 内核线（yuanheng） |
| hermes_core 入库 | Rust 判据内核首次入库（32 个源码/配置/测试文件，`target/` 已被 .gitignore 挡住）；本机 **74 passed / 1 ignored** | 内核线（模型层） |
| 安全自查 | 入库前扫描新增代码目录：无内网 IP、无 `sk-`/`ghp_`/私钥；`models.json`、`.env`、`data/` 均未入库 | 全线 |

### 2026-12-17 任务分配测试与本地对照（yuanheng）

| 项 | 内容 | 证据 |
|:---|:---|:---|
| 分配矩阵（零调用） | 10 条任务经 `HermesRouter.route` + `allocator.decide` + `rank_models`：云 5 / 7b 3 / r1:1.5b 2；激活 2/10（R2、R3） | `experiments/model/hermes_alloc_matrix.csv` |
| 已暴露缺陷 | ①「只回覆 OK」被判中等并派 `deepseek-chat`；②「设计完整方案」派给 `deepseek-r1:1.5b`；③ secret/public 榜首同为本地，因云端 `cost_per_1k=0` 与本地并列 25 分，成本维度失效 | 同上 CSV |
| 本地对照开关 | `config.py` 新增 `YUANHENG_LOCAL_ONLY=1`：加载时剔除云端条目，默认模型若指向云端则改回首个本地；4 条单测 | `tests/test_config_local_only.py`，4 passed |
| 本地真实调用 | 3 条任务、qwen2.5:7b、仅本地：2/3 契约通过，合计 42.4 s，缓存命中 0；失败项为要求「只返回数值」却回了 749 字符代码 | `experiments/model/hermes_local_probe.csv` |
| Trae 对照 | 同题同契约：本地 2/3、Trae 3/3；延迟不可比，样本 n=3，计划题契约偏弱（仅查 SQLite 与 600 字符） | `experiments/model/hermes_trae_vs_local.csv` |
| 回归 | 605 passed（新增 4 条本地开关测试） | `pytest -q` |

### 2026-12-17 分配根因与流程级证明（yuanheng）

| 项 | 内容 | 证据 |
|:---|:---|:---|
| 根因（重读代码） | ①`assess_complexity` 只认「解释/说明」等词，短应答落「中等」→ `match_model` 给云端 +2；②「复杂」分支没有本地大模型加分，bigram 让 1.5B 模型拿最高分；③`score_model` 把云端 `cost_per_1k=0` 当免费，与本地并列 25 分 | `router.py` L100-126、L155-171；`model_pool.py` L45-50 |
| 修复 | 短输入且无任务动词 → 简单；复杂任务给 `footprint_mb ≥ 2000` 的本地模型 +3；云端 cost=0 按未知单价计 | `tests/test_router_alloc_fix.py` 3 passed |
| 修复后分布 | 原始路由 7b 5 / 云 4 / 1.5B 1；最终路由 7b **9** / 1.5B 1（概念题按「简单」派小模型，待盲评验证） | `hermes_alloc_matrix.csv`、`hermes_route_final.csv` |
| 流程缺口 | `plan_runner` 不传已完成步骤的产物 → 每步只看到抽象步骤名，模型复读计划 JSON；已改为 `run_step(kind, goal, context)` 并补测试 | `plan_runner.py` L30-46，7 passed |
| 流程级证明 | 排版任务：首轮 4 次模型调用 / 18.9 s / 契约通过；次轮 0 次调用 / 0.04 s / 同产物通过（5 次缓存命中） | `experiments/model/hermes_process_proof.csv` |
| 微软开源对照 | 补 Microsoft Agent Framework 1.0、Orchard、Freehand 三条（均标未核实）；无公开 $/任务 口径，不可直接比 | `experiments/model/hermes_bench_compare.csv` |
| 回归 | 609 passed | `pytest -q` |

### 2026-12-17 并发上限与硬件反馈（yuanheng）

| 项 | 内容 | 证据 |
|:---|:---|:---|
| 缺口 | 闸门上限固定 2 且未接服务器；无“单任务并行子 agent”概念（`plan_runner` 串行）；远端 .68 硬件不可观测 | `gate.py`、`plan_runner.py` |
| 已补 | `device_profile.parallel_limit`（内存余量 ÷ 模型常驻，首块 >3 s 降到 1）；`ConcurrencyGate.set_limit` 运行时调限并唤醒等待者；`server` 的 `/api/chat` 与 `/api/chat/stream` 过闸，满员返回 429 | `tests/test_parallel_limit.py` 4 passed |
| 数据依据 | 1/2/4 并发平均 21.7/43.7/39.4 s，并发翻倍只排队无吞吐收益 → 默认上限 2 | 历史压测记录 |
| 仍缺 | 按首块延迟动态调限；单任务内并行子 agent；远端硬件探测接口 |  |
| 回归 | 613 passed | `pytest -q` |

### 2026-12-17 证据链贯穿响应（yuanheng）

| 项 | 内容 | 证据 |
|:---|:---|:---|
| 判据 | 证据链完整率 $R$ = 带 `evidence` 的响应数 ÷ 响应数，目标 1.0；必填 `model/elapsed_ms/calls/cache_hit/judged` | `evidence.py` `REQUIRED` |
| 实现 | `/api/chat`、`/api/plan`、`/api/chat/stream` 的 done 帧全部附 evidence；缓存命中时 `calls=0` | `server.py` L139-166、L170-178、L72-74 |
| 单测 | 5 条（字段齐全、缓存零调用、计划步骤与来源、空计划不通过、完整率 1.0） | `tests/test_evidence_contract.py` |
| 真机验证 | 8766 临时实例：冷调用 8904.5 ms / calls=1 / judged.passed=true；同题第二次 145.1 ms / calls=0 / cache_hit=true；计划 16445.6 ms / 6 步 / source=model | 本轮接口返回 |
| 未生效 | 8765 仍是旧进程，重启后才带 evidence 与并发闸门（未擅自停服） |  |
| 回归 | 618 passed | `pytest -q` |

### 2026-12-18 整体完成度闸门（tools/full_check.py）

| 项 | 内容 | 结果 |
|:---|:---|:---|
| 判据 | 硬门槛（Python + Rust 全绿）为乘法项；软项加权求和；总分 <0.9 或硬门槛失败 = 未完成 | `AGENTS.md §10 第 8 条` |
| 权重 | Python 40 / Rust 20 / 三端 evidence 15 / 账本 10 / 插件清单 5 | `tools/full_check.py` |
| 本次结果 | Python 618 passed；Rust 74 passed / 0 failed（13 个二进制求和）；三端 evidence 已接；账本在；**插件 manifest 0 个** | `experiments/model/full_check.csv` |
| 得分 | **85/90 = 94.4%，硬门槛通过，verdict=PASS** | 同 CSV |
| 结论 | 局部微调不再单独判完成；插件清单是唯一整体缺口，列入下一步 |  |

### 2026-12-18 外部插件准入扫描（Trae 插件目录）

| 项 | 内容 | 结果 |
|:---|:---|:---|
| 对象 | `C:\Users\Administrator\.trae-cn\plugins`（只读，不复制不安装） | 45 个 `.trae-plugin/plugin.json`、183 个 SKILL.md |
| 原始清单校验 | Trae schema 只有 name/version/description/keywords/interface，缺 triggers/inputs/outputs/timeout_s | **raw_valid 0/45** |
| 适配后校验 | `from_trae_plugin`：keywords→triggers，inputs/outputs 用声明默认值，timeout 120 s 并封顶 300 | **mapped_valid 45/45** |
| 语义路由 | kinds 分布 generic 39 / code 5 / plan 1 / typeset 0 | 结构 100%，语义仅 **6/45 = 13.3%** |
| 单测 | 4 条（映射、缺版本拒绝、超时封顶、无 keywords 回退） | `tests/test_trae_plugin.py` |
| 闸门 | `full_check` 插件项改为读 intake CSV | **90/90 = 100%，PASS**；Python 622 passed，Rust 74 |

### 2026-12-18 computer-use 插件功能测试

| 项 | 内容 | 结果 |
|:---|:---|:---|
| 清单 | `computer-use 0.0.5`：无 SKILL.md、无 triggers/inputs/outputs/timeout_s，`infer_kind` 落 generic | 结构需适配；四档 kind 不含“UI 控制” |
| list_apps | scope=running + includeWindowIds | ✅ 8 个应用、15+ 窗口，含 Trae CN / explorer / chrome |
| get_app_state（Trae 主窗） | depth=3 | ⚠️ partial_projection degraded，仅 18 节点，树不能独立支撑操作 |
| get_app_state（Explorer） | depth=4 | ✅ projection complete，含 button/scroll/set_value 可用 id |
| 输入动作 | click/type_text | 未执行（只读探针；UI 副作用需用户确认） |
| 证据 | `experiments/model/plugin_computer_use_test.csv` | 2 pass / 1 conditional / 1 skipped |
| 截图路径 | Trae 与 Explorer 各试一次 `disableScreenshot=false` | ❌ 均 `0x80070057 CreateForWindow failed`，采集后端整机不可用；按规则不猜坐标、不重试 |

### 2026-12-18 文件夹任务实测与 0.3.0 发行

| 项 | 内容 | 结果 |
|:---|:---|:---|
| 插件 | `data-processing 0.1.0`（只读引用，不装系统指令） | manifest 映射通过 |
| 任务 | 3 个文件按扩展名复制归档 + manifest.csv，遵守插件约束“不改原文件” | 1 次模型调用（13.7 s），rules 由模型给出 |
| 判据 | 原文件保留 / 副本齐全 / 清单行数 / ≤60 s | **6/6 通过**，`plugin_folder_task.csv` |
| 外部对齐 | Hermes Index 63.31 分·$4.99、57.09 分·$1.19；Freehand +5.1% 得分、−49% 成本 | 任务集不同，三条均“未核实、不可比” |
| 世界及格判定 | 需同任务集 + 同判据 + 同成本口径 | **0/3 条件满足，不能宣称达标** |
| 发行包 | `dist/lumiagent-0.3.0.zip`，3273 项，8.5 MB，不含 data/.venv | 含 RELEASE_NOTES.md |
| 密钥扫描 | 打包源码命中 2 处，均为测试用**伪造**字符串（`sk-abcdef…`、伪私钥头） | 无真实密钥、无内网 IP |
| 本地整体测试 | 622 + 74，闸门 90/90 PASS；页面 200/37,766 B；对话证据 `calls=0` | PASS |

### 2026-12-18 dsh 直连对比 + 编译产物（非压缩包）

| 项 | 内容 | 结果 |
|:---|:---|:---|
| 对比对象 | 本地 qwen2.5:7b vs 本地配置的 deepseek-chat（dsh） | 同 3 题、同契约 |
| 得分 | 本地 2/3；dsh 2/3，同一题同因失败（`missing:SQLite`） | 能力持平，失败在契约/提示而非模型 |
| 延迟 | 冷调用 8.78 / 10.53 s vs 1.54 / 1.61 s | dsh 快约 5.7 倍；本地“表格 0.01 s”是缓存命中，不可比 |
| Token | 本地 275+7、363+50；dsh 338+4、380+15、423+76 | 本地缓存行 token 为上次残留，已标注 |
| 编译软件 | `lumiagent.exe` 255.93 MB（PyInstaller onefile）+ `hermes_cli.exe` 2.63 MB（Rust release） | `dist/LumiAgent-0.3.0-windows/` |
| 冒烟 | 页面 200 / 37,766 B；`/api/status` 返回 qwen2.5:7b；Rust CLI 打印 usage | PASS |
| 注意 | onefile 首启约 45 s 解包；可改 onedir 提速 | 已在发行说明标注 |
