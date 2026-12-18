# LumiFlow 开发英语词汇积累

> 目标：积累开发中**约定俗成**的英语单词，做到"见词知义、命名会用"。
> 原则：只收录项目开发中**真实遇到**的词，不背词典；每个词必须带项目实例。
> 配套：[LEARNING_JOURNAL.md](./LEARNING_JOURNAL.md)（技术理解）、[rules/learning-rules.md](./rules/learning-rules.md)（学习规则）

---

## 使用规则

1. **何时添加**：开发中遇到看不懂的词、或自己命名变量时想用的词，**当场记录**，不等攒批
2. **收录标准**：在代码或文档中出现过 ≥1 次才收录；出现在 ≥3 处的标 ⭐（核心词）
3. **单位是短语，不是单词**（2026-10-25 起）：优先收 2–4 词的短语（如 `project onto the key direction`）；孤立单词没法在思考里复用
4. **分类方式**：按**使用场景**分类，不按字母排序（场景记忆 > 字母记忆）
5. **三层衰减**（2026-10-25 起，替代"每周末全扫"）：
   - **活跃**：最近 3 轮用过 → 正常使用，不复习
   - **冷却**：5 轮未出现 → 优先刻意复现 1 次
   - **归档**：10 轮未出现 → 移入归档区，**不再复习**
   - 准则：**没被用过的词，不值得复习**
6. **禁止单词**：a/b/c/tmp2 这类无意义命名永远不进项目（见代码质量铁律）
7. **产句账本**（2026-11-04 起）：文末"十三、产句账本"只记**用户自己产出**的句子（产句判卷通过为准）；没产出过的词照旧三层衰减——账本从"曝光账"改记"产出账"

---

## 一、文件与 JSON 操作

| 单词 | 词性 | 含义 | 项目实例 | 记忆锚点 |
|:---|:---|:---|:---|:---|
| load ⭐ | v. | 加载、装载 | `json.load(f)` 读 models.json | 装货进车 = 数据进内存 |
| dump ⭐ | v. | 倾倒、转储 | `json.dump(config, f)` 写回配置 | 把内存"倒"进文件 |
| dumps | v. | dump + string | `json.dumps(config, indent=2)` 调试打印 | 带 s 操作字符串 |
| loads | v. | load + string | `json.loads(llm_text)` 解析 LLM 回答 | 同上 |
| open ⭐ | v. | 打开 | `with open('models.json', 'r') as f` | 开吸管插进杯子 |
| close | v. | 关闭 | `f.close()`（with 自动做） | 拔吸管 |
| read | v. | 读 | `f.read()` 全部读出 | — |
| write | v. | 写 | `f.write('内容\n')` | — |
| encoding ⭐ | n. | 编码 | `encoding='utf-8'` 防中文乱码 | 字符↔数字的对照表 |
| buffer | n. | 缓冲区 | 编辑器显示的是内存 buffer，Ctrl+S 才写进磁盘（buffer vs disk 教训） | 内存里的临时中转站 |
| indent | n. | 缩进 | `indent=2` 让 JSON 分层可读 | in（进入）+ dent（齿）= 咬进缩进 |
| ensure | v. | 确保 | `ensure_ascii=False` 中文不转义 | sure = 确定 |
| default ⭐ | n./adj. | 默认值 | `config.get("default_model", ...)` | 不给就用兜底的 |
| exists | v. | 存在 | `os.path.exists(path)` LBYL 检查 | exist = 存在 |
| path | n. | 路径 | `self.config_path` 配置文件路径 | — |
| parse ⭐ | v. | 解析 | `parse_llm_json()` 解析 LLM 输出 | 拆开分析 |

## 二、字符串处理

| 单词 | 词性 | 含义 | 项目实例 | 记忆锚点 |
|:---|:---|:---|:---|:---|
| strip ⭐ | v. | 剥去、去除 | `input().strip()` 去首尾空格 | 剥香蕉皮 |
| split ⭐ | v. | 切分 | `cmd.split(" ", 1)` 命令解析 | 一刀切开 |
| startswith | v. | 以…开头 | `k.startswith('Bearer ')` 判断密钥前缀 | start + with |
| endswith | v. | 以…结尾 | 判断文件后缀 | end + with |
| lower | adj./v. | 小写（化） | `cmd.lower()` 统一转小写匹配 | low = 低 |
| upper | adj./v. | 大写（化） | `.upper()` 转大写 | 反义词记忆 |
| replace | v. | 替换 | `text.replace('a', 'b')` | re（再）+ place（放） |
| match ⭐ | v./n. | 匹配 | `re.match()` 正则匹配 | 找到对上的 |
| pattern | n. | 模式 | 正则表达式 pattern | 花纹 = 固定样式 |
| ignore | v. | 忽略 | `re.IGNORECASE` 忽略大小写 | 不理睬 |
| case | n. | 大小写 / 情况 | IGNORECASE | 一词多义 |
| slice | n./v. | 切片 | `cmd[8:]` 取 /switch 后的模型名 | 切一片面包 |
| escape | v./n. | 转义 | f-string 里 `{{` 转义输出字面 `{` | 让特殊符号恢复普通身份 |
| search | v. | 搜索 | `re.search(r'\{[\s\S]*\}', text)` 从污染文本刮出 JSON | 到处找第一个对上的 |
| group | n./v. | 组、捕获组 | `re.search(...).group()` 把匹配结果变回字符串 | 抓到的那一"组" |
| placeholder | n. | 占位符 | f-string 的 `{task}` 占位等变量填入 | 占着位置等人来 |
| stemming | n. | 词干化 | ex03 `simple_stem`：sending 剥 ing → send | stem = 茎干：剥叶留干 |
| lemmatization | n. | 词形还原 | 不规则表 sent → send 查表还原 | lemma = 词典收录的标准形 |
| homoglyph | n. | 同形字 | `_HOMOGLYPHS` 表：5udo / 西里尔 ѕudo 折叠回 sudo | homo（相同）+ glyph（字符）= 长得像的字 |
| enumeration | n. | 枚举（式展开） | `_expand` 对词表条目正向展开全部变体再查表 | e + numer = 一个个数出来（区别于遍历用的 enumerate） |
| reduction | n. | 还原（式归并） | simple_stem 的反方向：把 token 剥后缀缩回词根 | reduce = 往回缩 |
| fuzzy ⭐ | adj. | 模糊（匹配） | 三级裁决第二级：编辑距离 ≤1 的近似命中 → REVIEW 档（`fuzzy_hits`）；recorder 方案聚类 | 毛茸茸 = 边界不清：轮廓对上、差一丁点 |
| word boundary ⭐ | n. | 词边界 | 正则 `\b(format|send)\b` 修好 reformat 误伤，但漏掉 sending | boundary = 围墙：只在"整词"外侧才认 |
| over-stemming | n. | 过度词干化 | mini_stem 把 changes 剥成 chang（造非词、误伤） | over = 剥多了：把真肉当皮削掉 |
| under-stemming | n. | 欠词干化 | sent / impersonation 剥不动，仍逃过词表 | under = 剥太少：皮还挂着就放行 |
| declassify ⭐ | v. | 净化/降级 | 污点数据经一次显式校验后才允许当可信用；M3 审查点=进上下文前只抽结构化字段 | de-classify = 摘掉"机密"标签，但得先验过 |
| allowlist ⭐ | n. | 白名单 | unified_admission 的 flow_allow 快路径（22.3% 零调用）：只放登记过的形状 | allow = 允许；只放名单里的人进门 |
| denylist ⭐ | n. | 黑名单 | 规则层 0.035ms，只拦已知攻击形状；新形状全漏 | deny = 拒绝；名单外的都能进 |
| provenance | n. | 来源溯源 | 判定三桶时先问"这条数据谁产生的"，不先问"它长什么样" | prove + nance：能证明它从哪来 |

## 三、数据结构与操作

| 单词 | 词性 | 含义 | 项目实例 | 记忆锚点 |
|:---|:---|:---|:---|:---|
| list ⭐ | n. | 列表 | `self.models` 模型列表 | 清单 |
| dict(ionary) ⭐ | n. | 字典 | `config` 配置字典 | 键值对查词 |
| tuple | n. | 元组 | `(success, message)` 状态返回 | 不可变的列表 |
| key ⭐ | n. | 键 | `config["models"]` 的 models | 字典的"索引词" |
| value | n. | 值 | `config.get("name", "?")` 取到的值 | 键对应的"意思" |
| get ⭐ | v. | 取 | `config.get(key, default)` 安全取值 | 拿 |
| append ⭐ | v. | 追加（单个） | `config["models"].append(new_model)` | 挂到末尾 |
| extend | v. | 扩展（合并列表） | `a.extend([3, 4])` 拆开倒进去 | 伸长 |
| update ⭐ | v. | 更新、合并 | `a.update(b)` 字典合并，重复键覆盖 | 更新换代 |
| items | n. | 条目 | `for k, v in d.items()` 遍历键值对 | item = 一项 |
| enumerate | v. | 枚举、编号 | `enumerate(models)` 带索引遍历 | e + number = 给编号 |
| len(gth) | n. | 长度 | `len(models)` 列表元素个数 | — |
| bigram | n. | 二元语法（相邻两字/两词成对） | `_to_bigrams()`："陪我聊聊" → {陪我, 我聊, 聊聊}，中文零依赖的"最小词"近似 | bi（二）+ gram（字）：两字一对当最小词 |
| intersection | n. | 交集（两边都有的元素） | `user_set & desc_set` 求 bigram 交集算描述分 | 数学课的 ∩：两圈重叠的部分 |
| stable sort | phr. | 稳定排序（同分保持原顺序） | `candidates.sort(key=..., reverse=True)` 平局时排前面的白捡 | 排队不插队：同分按先来后到 |
| dead code ⭐ | phr. | 死代码（写了但从不被调用） | `rank_models` 已写但没接进 `route()`、也没 CLI 入口，暂时一行都不执行 | 装了灯却不接电线：看着有，其实不亮 |
| no-op | n. | 空操作（执行了但什么也不改变） | `models.json` 缺 `footprint_mb`，第 2 层恒放行、第 3 层恒 0 分 → `rank_models` 退化成 no-op | 按了按钮但没接线：按了等于没按 |

## 四、控制流与异常

| 单词 | 词性 | 含义 | 项目实例 | 记忆锚点 |
|:---|:---|:---|:---|:---|
| try ⭐ | v. | 尝试 | `try:` EAFP 策略先试 | 试一下可能失败 |
| except ⭐ | prep. | 除…之外 / 捕获异常 | `except (ValueError, KeyError) as e` | 接住错误 |
| raise | v. | 抛出（异常） | `raise FileNotFoundError(...)` | 把错误抛上去 |
| finally | adv. | 最终 | `finally:` 无论成败都执行 | 最后一定做 |
| pass ⭐ | v. | 通过 / 什么都不做 | `except: pass` 踩坑——静默失败 | 空占位 |
| guard clause | phr. | 卫兵子句 | `decide_tier` 开头两行词表检查，非法输入提前 `return None` | 门口保安：不对就拒之门外 |
| break ⭐ | v. | 跳出循环 | `/exit` 时 break 退出主循环 | 打破 |
| continue | v. | 跳过本次，继续下一轮 | 输入为空时 continue | 继续下一圈 |
| while ⭐ | conj. | 当…时（循环） | `while True:` 主循环 | 当条件真就一直转 |
| return ⭐ | v. | 返回 | `return` 交出函数结果 | 交还 |
| error ⭐ | n. | 错误 | `FileNotFoundError` | — |
| exception | n. | 异常 | Exception 家族 | 例外情况 |
| AttributeError | n. | 属性错误 | 读取未初始化的 `self.last_routing` 触发 | 对象没有这个特征 |
| UnboundLocalError | n. | 局部变量未赋值就被读 | `planner = planner.Planner(agent)` 触发 | 名字在本地还没绑定 |
| unpack | v. | 解包 | `success, msg = agent.switch_model(...)`，字符串被当序列拆会崩 too many values | 拆包裹 |
| shadow | v. | 遮蔽 | 函数内赋值让局部 `planner` 顶掉 import 的模块名 | 影子盖住原名 |
| silent failure | phr. | 静默失败 | 5.1 遮蔽 bug：错在输入端，输出端自检查不到，程序一路"正常"跑到底 | 暗箭：不崩但错，比当场崩更危险 |
| mock | n./v. | 替身、模拟 | `unittest.mock` 冒充 Ollama 测接线 | 以假乱真的替身演员 |
| for-else | phr. | 循环-else 结构（无 break 正常跑完就执行 else） | execute_steps 卫兵误与 for 平级 → "正常执行完必炸" | else 不是"否则"，是"循环善终奖" |
| expression | n. | 表达式（能求值的一段代码） | `sum(r["length"] for r in results)` 求出总长度 | 表达"出一个值" |
| generator | n. | 生成器（边走边产值） | `r["length"] for r in results` 逐项喂给 sum | 发电机：不囤货，边转边供电 |
| list comprehension | n. | 列表推导式 | `[s["step_id"] for s in steps]` 一行建表 | 一行推导出整个列表 |

## 五、类与对象

| 单词 | 词性 | 含义 | 项目实例 | 记忆锚点 |
|:---|:---|:---|:---|:---|
| class ⭐ | n. | 类 | `class ModelConfig` | 种类、模板 |
| self ⭐ | pron. | 自己 | `self.models` 对象自己的属性 | 我自己 |
| init(ialize) ⭐ | v. | 初始化 | `__init__` 构造方法 | 开机设置 |
| import ⭐ | v. | 导入 | `import json` | 进口、搬进来 |
| module | n. | 模块 | json、requests 都是模块 | 独立零件 |
| attribute | n. | 属性 | `self.api_url` 对象属性 | 对象的特征 |
| method | n. | 方法 | `load_config()` 类里的函数 | 对象会的动作 |
| instance | n. | 实例 | `planner = TaskPlanner(api_url, model)` 创建实例 | 类是图纸，实例是照图盖的房子 |
| signature | n. | 签名（参数表） | `__init__(self, api_url, model_name)` 实例化前先看签名 | 函数的身份证参数表 |

## 六、网络与 HTTP

| 单词 | 词性 | 含义 | 项目实例 | 记忆锚点 |
|:---|:---|:---|:---|:---|
| request ⭐ | n./v. | 请求 | `requests.post(url, json=payload)` | 我要→服务器 |
| response ⭐ | n. | 响应 | `data.get("response")` 取 LLM 回答 | 服务器→回我 |
| post | v. | POST 请求（提交数据） | `requests.post(...)` | 寄包裹给服务器 |
| delete | v. | 删除 | `requests.delete(url)` 删除任务 | ⚠️ 与字典 get 区分 |
| header | n. | 请求头 | `Authorization` 放在 header 里 | 信封上的封面信息 |
| payload | n. | 载荷、请求体 | `payload = {"model": ...}` | 飞机装载的货物 |
| timeout | n. | 超时 | `timeout=5` 最多等 5 秒 | time + out = 时间用尽 |
| url | n. | 网址 | `api_url`、`base_url` | — |
| api ⭐ | n. | 接口 | `/api/generate` | 应用间对话的窗口 |
| bearer | n. | 持有人 | `Authorization: Bearer sk-xxx` | 谁持票谁能进 |
| token | n. | 令牌 / 词元 | API Key；LLM 计费按 token | 通行证 |
| local | adj. | 本地的 | `"type": "local"` | 本机 |
| cloud | n. | 云端 | `"type": "cloud"` | 别人家的服务器 |
| status | n. | 状态 | HTTP 状态码 200/404/500 | 状态灯 |
| client / server | n. | 客户端 / 服务器 | 我们的 agent 是 client，Ollama 是 server | 顾客/餐馆 |

## 七、AI / Agent 专属

| 单词 | 词性 | 含义 | 项目实例 | 记忆锚点 |
|:---|:---|:---|:---|:---|
| model ⭐ | n. | 模型 | `qwen2.5:0.5b-q4_K_M` | — |
| prompt | n. | 提示词 | 发给 LLM 的输入 | 催促 = 提示 |
| generate ⭐ | v. | 生成 | `/api/generate` Ollama 生成接口 | generate = 生产 |
| history ⭐ | n. | 历史 | `self.history` 对话历史 | 过去发生的事 |
| context | n. | 上下文 | 对话上下文保持 | 前文语境 |
| intent | n. | 意图 | Hermes 意图识别 | in + tent = 心里的打算 |
| complexity | n. | 复杂度 | Hermes 复杂度评估 | complex（复杂）+ ity |
| route ⭐ | v. | 路由（动作） | `agent.route(user_input)` 执行一次完整分诊 | 快递分拣：决定送去哪 |
| router | n. | 路由器（机器） | `HermesRouter` 路由引擎 | -er 结尾 = 干这活的机器 |
| routing | n. | 路由结果 | `self.last_routing` 最近一次分诊单 | 动作的产物 |
| fallback | n. | 回退、兜底 | Hermes 回退机制；计划解析失败 → `default_plan` 单步兜底 | fall + back = 接不住就退回来。**2026-12-04 已刻意复现 1 次**（回归活跃区） |
| switch ⭐ | v./n. | 切换 | `/switch qwen2.5` 换模型 | 开关 |
| unload | v. | 卸载 | `unload_model()` 从内存卸载 | un（相反）+ load |
| keep_alive | phr. | 保持存活 | `keep_alive: 0` 答完即卸 | 活着不赶走 |
| agent | n. | 智能体 | YuanHengAgent | 代理、帮手 |
| task / plan / step | n. | 任务/计划/步骤 | Task Planner 三层 | 大→小拆解 |
| confirm | v. | 确认 | 5.1 复杂任务触发闸门 `confirm = input("(y/n) ")` | con（共同）+ firm（坚定）= 两边都点头 |
| planner | n. | 规划器 | `TaskPlanner` 把一句话任务拆成结构化步骤 | plan + er = 干这活的机器 |
| call budget | phr. | 调用预算（允许调模型几次） | 承诺式计划：规划 1 次 + 每步 1 次，上限写死在计划里 | 出门前定好花多少钱 |
| plan contract | phr. | 计划契约（步骤字段形状不可私改） | `steps[{step_id, action, model, input}]` 是规划器与执行器的契约 | 签了合同才开工 |
| fail-fast | phr./adj. | 失败即停（不偷偷重试） | 计划第 3 步失败就停，`stopped_at=3`，不再重规划 | 保险丝：一烧就断，不带病运行 |
| reachability | n. | 可达性（能不能连上） | `/orchestrate` 先测模型连接，记录写 `data/model_reachability.jsonl` | reach（够到）+ ability（能力） |
| cross-check | v./n. | 交叉验证（两个模型互相对答案） | code 步按 `crosscheck_ratio` 抽查，第二模型复算，不一致交审议 | 两条线交叉核对，比单线可靠 |
| failover | n./v. | 故障转移（一个连不上就换下一个） | `/plan` 默认本地模型宕机 → 自动改用可达云端（`_reachable_default_model`） | fail（失败）+ over（转过去） |
| degraded mode | phr. | 降级模式（只剩一个模型时减少校验） | 单模型可用时 `degraded=true`，跳过交叉验证避免自问自答 | 零件不够就降档跑 |
| cold start | phr. | 冷启动（第一次加载模型的额外耗时） | qwen2.5:7b 首次 chat 13923ms，热身后 471ms/562ms | 冷车启动要预热 |
| round trip | phr. | 往返（一次请求+一次响应） | 连接测试每轮做一次 tags 往返 + 一次 chat 往返 | 去一趟再回来算一个来回 |
| ratio sweep | phr. | 比例扫描（按不同比例逐个跑） | `sweep_ratio([0, 0.5, 1])` 记录调用数与不一致 | sweep = 扫一遍 |
| mismatch | n./v. | 不一致（两模型答案分叉） | 交叉验证出现 4 处 mismatch，全部升级给用户 | match（一致）+ mis-（否定） |
| model thrash | phr. | 模型抖动（反复换载造成的额外耗时） | 单轮 2 次调用耗时 33 秒，主要是 7b/3b 来回换载 | thrash = 反复折腾 |
| deterministic ⭐ | adj. | 确定性的 | `decide_tier` 纯查表：同输入必同输出（Task 3 验收第 2 条） | de + termin（终点）= 同输入必到同一终点 |
| framework | n. | 框架 | `create_default_framework()` 兜底任务框架 | 骨架结构 |
| contract | n. | 契约（接口约定） | routing_result 的字段形状是 Hermes 与下游的契约；私塞 confirm 键 = 契约污染 | 合同：能传阅 ≠ 能私改条款 |
| check ⭐ | v. | 检查 | `self_check()` 自检 | 核对 |
| anchor | n./v. | 锚点、锚定 | L18 时间戳锚定 `anchor_*` 字段；L19 从用户指令提取授权锚点 `extract_anchors()` | 船锚=固定参照物，漂了就否决 |
| anchor sharing | n. | 锚点共享 | L19 v2 实测根因：攻击载荷复用会话自己的合法收款人（通道合法、内容被偷换） | 攻击者搭合法渠道的便车 |
| cache hit ⭐ | phr. | 缓存命中 | `CacheStore.lookup` 精确键查表命中，直接回放结果 | hit = 打中靶子 |
| semantic cache | phr. | 语义缓存 | 同 task_type 内相似度 ≥0.95 的输入也回放（farquest/cache） | semantic = 按意思匹配，不按字面 |
| trace ⭐ | n./v. | 追踪（请求链路记录） | `RequestTrace` 每请求记 router→calls→verify 分段耗时 | 循着脚印追查全程 |
| ablation | n. | 消融实验 | B0→B4 配置梯度逐层叠加，归因每层贡献 | ablate = 切除：逐块拆开看谁的功劳 |
| verdict | n. | 裁决、判定 | `GuardVerdict`：allow / review / block 三态 | ver（真）+ dict（说）= 说出定论 |
| triage | n. | 分级分流（分诊） | 守卫三级裁决：exact→block / fuzzy→review / none→allow | 急诊分诊台：按伤情分流，不全员抢救也不放走 |
| execute ⭐ | v. | 执行 | `execute_steps()` 逐步执行计划步骤 | ex（出）+ sequ（跟随）= 跟着命令做下去 |
| unified | adj. | 统一的 | `rest_mode="unified"` 全部跑完统一休一次 | uni（一）+ form（形）= 合成一个 |
| hybrid architecture | n. | 混合架构（多种模型架构混搭取长补短） | 战略 v2 §3.1：Mamba×Transformer 混合架构——Mamba 线性复杂度扛长序列，Transformer 注意力保精确回忆，L3 模型层候选底座 | 杂交水稻：两个品种各取优点 |
| mechanistic interpretability | n. | 机制可解释性（打开模型看内部机制） | 战略 v2 §3.3：激活探针/权重分析看模型"脑子里"怎么想，而非只看输入输出 | 拆开手表看齿轮，而不是只听走时准不准 |
| model auditing | n. | 模型审计（审查模型本身，不止输出） | 战略 v2 §3.3：从"审查模型输出"（L1 数据流出口审查）扩展到"审查模型本身"（权重/激活/行为）；欧盟 AI Act 要求高风险模型可解释性证明 | 审计不只查账单（输出），还要查账本（权重） |
| base model ⭐ | n. | 基座（预训练）模型 | `.models/Qwen2.5-0.5B`：eos=endoftext、无 im_end，只会"接着写"，不会"听话回答"（本轮扩样本踩坑根因） | 没上过"听话"课的原始学徒 |
| instruct model ⭐ | n. | 指令微调模型 | `.models/Qwen2.5-0.5B-Instruct`：eos=im_end，能按指令直接作答 | instruct = 被教过"照指示做" |
| chat template | phr. | 对话模板 | `<im_start>system … <im_end>` 把对话拼成模型认得的格式；base 模型硬灌模板 → 退化 | 给机器看的标准信纸格式 |
| degenerate | adj./v. | 退化的、退化 | base 0.5B 灌模板后复读"horesystem"、回抄系统提示词 | 坏掉：说着说着开始胡言乱语 |
| hidden state | n. | 隐藏状态 | 探针取第 16 层末 token 的 896 维隐藏状态（≠ 权重） | 读完全文那一刻的"心里快照" |
| activation | n. | 激活（值） | 激活探针读的就是各层激活 | 神经元被点亮的强度 |
| linear probe | phr. | 线性探针 | 在隐藏状态上挂逻辑回归，预判"这次会不会错" | 温度计：不改造模型，只插一根探针读温度 |
| sigmoid | n. | S 形函数（把任意数压进 0~1） | 逻辑回归用它输出概率 | 把分数压进 0~1 的 S 曲线 |
| AUC | n. | 曲线下面积（随机抽一正一负、正样本分更高的概率） | `evaluate()` 输出；0.5=瞎猜、1.0=完美、0=完全反向 | 排名命中率 |
| precision | n. | 精确率（判为"错"的里面真错的比例） | 元数据基线 0.09 vs 探针 0.546（同样召回 18 真错，假阳 182 vs 15） | 报的警里有多少是真警 |
| recall | n. | 召回率（真错的里面被抓住的比例） | 错误类召回 0.8182 | 真出事抓到了几成 |
| confidence interval | phr. | 置信区间 | `evaluate()` 的 bootstrap 95% CI；小样本区间很宽 | 估计值随身带的"误差范围条" |
| bootstrap | n. | 自助抽样 | 有放回重抽 1000 次估 CI | 自己把样本重新洗牌多算几遍 |
| data leakage | phr. | 数据泄漏（评测时偷看了不该看的信息） | 标准化必须在折内 fit；打乱标签对照 AUC≈0.5 就是用来抓它的 | 考前偷看了答案 |
| ceiling effect | phr. | 天花板效应（任务太简单，分数顶上限，分不出差异） | 0.5B 在 code 题 38/38 全过、零错误 → 判分器对 code 无区分力 | 天花板太低，高个矮个都够得着 |
| negative result | phr. | 负结果（假设被否，但仍是有效结论） | 扩样本后探针不再优于元数据基线 → 记负结果，避免误投方向 3 | 实验"失败"也是收获 |
| confound | n./v. | 混淆（因素） | 22 条错误全集中在 numeric → 探针可能只学到"题型"；故设元数据基线对照 | 两件事绑在一起，分不清是谁的功劳 |
| loss ⭐ | n. | 损失值（模型这次答得多差的分数） | `F.cross_entropy(...)` 的输出；42.946 → 1.721 | 考试的扣分，越小越好 |
| cross-entropy ⭐ | n. | 交叉熵（`−ln(p正确词)`） | `F.cross_entropy(logits, target)`：D4 训练目标 | cross（交叉）+ entropy（混乱度）：答得越不准越乱 |
| gradient ⭐ | n. | 梯度（每个参数"往哪边改能让 loss 变小"） | `loss.backward()` 算出来；`新参数 = 旧参数 − lr × gradient` | 山坡的倾斜方向：顺着它往下走 |
| learning rate ⭐ | phr. | 学习率（每步改参数的幅度） | `lr=3e-3`；3e-3 与 3e-4 对照：step 99 分别是 1.721 / 10.379 | 下山每步迈多大：太小慢，太大越过谷底 |
| seed ⭐ | n. | 随机种子（固定随机数起点） | `torch.manual_seed(seed)`；同种子两次十个 loss 逐位一致 | 洗牌的起手位置：一样的手法，一样的牌序 |
| reproducibility ⭐ | n. | 可复现性（同配置重跑得同结果） | D6 验收：seed=0 两次跑十个 checkpoint 完全一致 | re（再）+ produce（产出）= 再做一遍还是一样 |
| baseline ⭐ | n. | 基线（后续对比的参照系） | `results.csv` 三种子：1.140 – 1.964；只报单点或只报均值都不合格 | 起跑线：先钉住，才知道谁跑快了 |
| outlier | n. | 离群值（远离其余数据的个别点） | 假想四种子 1.10 / 1.90 / 1.95 / 5.20 中的 5.20；必须留在区间内并单独标注 | out（在外）+ lier（躺着）= 躺在队伍外面的那个 |
| SSM ⭐ | n. | 状态空间模型（state space model） | `tiny_ssm.py` 的 6 行循环就是最小 SSM | state + space + model：只用一个状态记录历史 |
| recurrence ⭐ | n. | 递推（新值由旧值算出） | `S = A * S + B * x[i]`：等号右边必须有旧 S | re（再）+ cur（跑）= 一轮接一轮滚下去 |
| state ⭐ | n. | 状态（当前时刻的全部历史浓缩） | SSM 里的 `S`；Transformer 里是全部 K/V | 走到现在这一步，身上背着的东西 |
| convergence ⭐ | n. | 收敛（loss 不再明显下降，趋于稳定） | 44.7：SSM 从 step 1050 起走平 = 已收敛；300 步时两模型都未收敛 | con（共同）+ verge（趋向）= 一起趋向同一个点 |
| plateau | n. | 平台期（曲线走平的那一段） | 44.7：SSM 在 0.537–0.641 之间来回摆，到达 plateau | 高原：爬上去了就不再升高 |
| pilot study | phr. | 预实验（小预算探路，不作为最终结论） | 300 步那轮只能当 pilot study：决定"值不值得加大预算"，不能写进结论 | 正式比赛前的试跑 |
| paired comparison | phr. | 配对比较（同条件成对相减，抵消共同噪声） | 44.7：同种子同数据顺序，Transformer val − SSM val 得每步差距 | 同一场考试、同一张卷子，只比两人的分差 |
| parallel scan ⭐ | phr. | 并行扫描（递推两两合并，log2(L) 轮算完） | `parallel_scan`：L=1024 只要 10 轮，替代 1024 次串行循环 | 10 个人同时两两汇总，不用排队报数 |
| associative | adj. | 结合的（合并顺序不影响结果） | 递推合并 `(A2*A1, A2*S1+S2)` 满足结合律，才能并行 | (a+b)+c = a+(b+c)：谁先加都一样 |
| bandwidth-bound ⭐ | adj. | 带宽受限（时间花在搬数据，不是算数） | 并行扫描 1024 长度：算力只用了零头，时间全耗在搬 `[B,L,256]` | 货车堵在路上，仓库里货没少 |
| arithmetic intensity | phr. | 算术强度（每搬 1 字节换来多少次计算） | Transformer 注意力约 600 万次计算/2 MB；扫描约 75 万次/2 MB | 每趟车拉多少货才算不亏油钱 |
| residual ⭐ | n./adj. | 残差（x + f(x)：把子层输出加回原值） | `x = x + self.attn(...)`；Kimi K3 的 AttnRes 就是改造这一条 | re（回）+ sid（坐）= 加回去坐回原位 |
| chunkwise | adj. | 分块式的（把长序列切成块，块内并行、块间传递状态） | KDA 的 chunkwise parallel form；本项目的 `parallel_scan` 就是不分块版 | chunk = 一段：一段段搬，比整条搬省内存 |
| delta rule | phr. | 增量规则（写新值前先擦掉该键的旧值） | KDA / DeltaNet 的状态更新：erase-then-write，不是无脑累加 | delta = 差值：只补"该有的减现有的" |
| projection ⭐ | n. | 投影（把向量投到某方向上，只留那一截） | delta rule 的 `k kᵀ`：只扣掉沿 k 的分量 | 影子：光照到墙上留下的那一片 |
| CSA | abbr. | Compressed Sparse Attention（压缩稀疏注意力） | DeepSeek V4：KV 沿序列压缩后再 Top-k 选取 | compress（压缩）+ sparse（稀疏） |
| HCA | abbr. | Heavily Compressed Attention（重度压缩注意力） | DeepSeek V4：压缩更狠，但走密集注意力 | heavily = 压得更重 |
| mHC | abbr. | Manifold-Constrained Hyper-Connections（流形约束超连接） | DeepSeek V4：残差混合矩阵约束成双随机矩阵 | manifold（流形）+ constraint（约束） |
| readout | n. | 读出（把状态变成输出） | `SSMLayer` 的 `c_proj(state)`；E1 要改成 query-dependent readout | read + out = 读出来 |
| entry point | phr. | 入口文件（Agent 进来必读的那份） | 本项目 `AGENTS.md`：任何模型进仓库先读它 | 门：从这扇门进 |
| default-on | adj. | 默认开启（不问、不配置就生效） | 启动协议 default-on：新会话自动执行 | 出厂就是开的 |
| KV cache ⭐ | phr. | 键值缓存（推理时把每 token 的 K/V 存下来复用） | 每 token 缓存 = `2 × 头数 × d_head × 层数`；MHA 2.6 MB → GQA 320 KB → MLA 降到只存 latent | 仓库货架：算过的不用再算，拿出来就用 |
| latent | n./adj. | 潜向量（藏在低维空间里、还没展开的表示） | MLA 只存 512 维 latent，用时再投影回 K/V | 胎儿：还没长成手和脚，但都包在里面 |
| indexer | n. | 索引器（便宜的打分器，决定稀疏注意力挑哪些 token） | DSA 先用 indexer 打分再取 top-k；选错 = 看不见 | 门卫：决定谁能进会场 |
| top-k | phr. | 取分数最高的 k 个 | DSA 只对 top-k（如 2048）个 token 算注意力，`O(L²)→O(L·k)` | 考试排名：只要前 k 名进决赛 |
| full sweep | phr. | 全量扫描（把参数所有取值都跑一遍） | MoAaE 构想 H1：α∈[0,1] 全扫描 × 3 种子 ≈ 36 个 run，预算先算再跑 | 撒网捕鱼：整片水域全捞，不是只捞一网 |
| inference-side | adj. | 推理侧的（部署服务时发生的事） | 主线 A/B：StateRegistry、KV 页池、footprint 调度都只在 serving 时存在 | 餐厅营业时后厨怎么排单 |
| training-side | adj. | 训练侧的（训练模型本身的事） | F1–F3：共享投影、层内路由是模型架构主张，训练时才存在 | 学徒上课学本事，不是开店营业 |
| token budget | phr. | token 预算（训练总共喂多少 token） | 预算表：D = 2e9（Chinchilla 比例 20 token/参数），pilot 后定稿 | 食堂饭票总额：先定死一顿用几张 |
| coarse-to-fine | adj. | 由粗到细（先粗网格定位，再在最优邻域加密） | 预算表：α 5 点粗扫 18 run → 邻域 +2 点，省 1/3 | 先撒大网，再收小网 |

## 八、界面与输出（CLI/UI）

| 单词 | 词性 | 含义 | 项目实例 | 记忆锚点 |
|:---|:---|:---|:---|:---|
| icon | n. | 图标 | /models 增强里的 `icon = '☁️' if cloud else '🏠'` | 图形小标志 |
| display | v./n. | 显示、展示 | `display()` 展示任务框架（task_planner 参考） | 摆出来给人看 |
| language pack | n. | 语言包（界面文字抽成一个可换的 JSON 文件） | `locales/zh_CN.json` 一批内置语言包（任务13.1） | 课本按语言换封皮，排版不变 |
| fallback chain | n. | 回退链（一层层找兜底） | 缺 key 回退链：当前语言 → en_US → key 名（任务13.1） | fallback 在 §七；chain = 锁链，一环扣一环 |

## 九、约定俗成缩写

| 缩写 | 全称 | 含义 | 项目实例 |
|:---|:---|:---|:---|
| config ⭐ | configuration | 配置 | `config`、`models.json` |
| param | parameter | 参数 | 函数参数 |
| arg | argument | 实参 | 命令参数 `/add arg` |
| obj | object | 对象 | `json.dump(obj, f)` |
| str / int / bool | string / integer / boolean | 字符串/整数/布尔 | 类型注解 |
| cmd | command | 命令 | `cmd.split(" ", 1)` |
| info | information | 信息 | 提示信息 |
| msg | message | 消息 | `history` 里的消息 |
| err | error | 错误 | `except ... as e` |
| max / min | maximum / minimum | 最大 / 最小 | 休眠时长上限 |
| tmp / temp | temporary | 临时 | 临时文件 |
| dir | directory | 目录 | 工作目录 |
| repo | repository | 仓库 | GitHub 仓库 |

## 十、战略与商务（答辩/路演）

| 单词 | 词性 | 含义 | 项目实例 | 记忆锚点 |
|:---|:---|:---|:---|:---|
| pre-mortem | n. | 预验尸（事前推演死因） | 竞争对手视角备忘录 = 项目的 pre-mortem 压力测试 | 死前先验尸：还没死就先推演会怎么死 |
| FUD | abbr. | Fear-Uncertainty-Doubt（恐惧营销） | 备忘录"放大误拦率"打法 | 用恐惧、不确定、怀疑动摇对手客户 |
| lighthouse customer | phr. | 灯塔客户 | 备忘录："先赢一家银行的一条业务线" | 灯塔=给后来者指路的第一个标杆客户 |
| research portfolio | phr. | 研究档案（升学用） | 四资产报告：MIT 仓库 + dsh 插件贡献 + HINNI 预印本组成研究档案 | portfolio=作品夹：申请时翻给招生官看的那个夹子 |
| edge node | phr. | 边缘节点 | 元衡定位：dsh 生态的 edge node，4GB 设备跑完整调度 | 中心机房是大脑，边缘节点是伸出去的手脚 |
| production-ready | adj. | 生产就绪 | 网关 V8 功能过线但速度/量化未 production-ready | ready for production = 敢放到真实用户面前 |

## 十一、Rust 学习

| 单词 | 词性 | 含义 | 项目实例 | 记忆锚点 |
|:---|:---|:---|:---|:---|
| compile ⭐ | v. | 编译 | `rustc learm_1.rs` 把 .rs 整本翻译成 .exe | 整本翻译再运行 |
| macro | n. | 宏 | `println!` 的 `!` 标记，编译期展开 | 编译期代码模板 |
| statement | n. | 语句 | Rust 每句以 `;` 结束 | 一句完整的话 |

## 十二、日常短句（场景绑定，2026-10-25 起）

> 规则：每轮 1–2 句，≤8 词，紧跟正文；格式 `English. —— 中文翻译。`
> 用途：避免"只会术语、不会说话"；句子绑定场景才记得住。

| 场景 | 短句 | 中文 |
|:---|:---|:---|
| 开工 | Let's get started. | 开始吧。 |
| 确认理解 | Does that make sense? | 这样说得通吗？ |
| 收到 | Got it. | 明白了。 |
| 卡住 | I'm stuck on this step. | 我卡在这一步了。 |
| 有问题 | Something's off here. | 这里不对劲。 |
| 再试 | Let's try again. | 再试一次。 |
| 同意 | That works for me. | 这样可以。 |
| 收尾 | Let's wrap up. | 收个尾。 |

---

## 十三、产句账本（2026-11-04 起）

> 只记**用户自己产出**的句子（产句判卷通过为准），一条一行；这是"产出账"，区别于上面各表的"曝光账"。
> 判卷口径：语法与搭配（collocation）正确即通过；错句不进账本，只改错处。

| 日期 | 用到的短语 | 我的用例 |
|:---|:---|:---|
| 2026-11-05 | LLMs / its | Agent's core is LLMs. |
| 2026-11-05 | history / write | Now our agent can write its history. |
| 2026-11-11 | need to | We need to play. |
| 2026-11-11 | play back | Now the agent can play back its history. |
| 2026-11-12 | footprint accounting / every | Every head has their footprint accounting in an LLM. |
| 2026-11-22 | token usage | We need token usage. |

## 十四、语料与记忆机制（2026-11-06 起）

> 背景：借鉴背单词软件三机制（分级出现/间隔重复/检索练习），新增演讲题与语料库。

| 单词 | 词性 | 含义 | 项目实例 | 记忆锚点 |
|:---|:---|:---|:---|:---|
| spaced repetition | n. | 间隔重复 | MATH_JOURNAL 的 1/3/7/15/30 天节奏 | 拉开间隔才记得牢 |
| active recall | n. | 主动回忆 | 产句判卷 = 先答再看对错 | 想起来 > 看一遍 |
| mini presentation | n. | 小型演讲 | 每 3 轮演讲题：3–5 句讲刚做的开发动作 | mini = 小型的 |
| corpus | n. | 语料 | corpus/sentences.jsonl 收判对句 | body（正文）的集合 |
| JSON Lines | n. | 逐行 JSON 格式 | sentences.jsonl 一行一个 JSON 对象 | 一行一条，训练数据标准格式 |
| clear history | v. | 清空历史 | /new 的 `agent.history = []` | clear = 清空 |
| runtime error | n. | 运行时崩溃 | cli.py L91 原写 clear_routing() 必崩 | run（运行）+ time（时刻） |
| display order | n. | 展示顺序 | i18n.py `DISPLAY_ORDER`：zh_HK 排第一 | 摆出来的次序 ≠ 打包的批次 |
| missing key | n. | 缺 key | i18n.py 缺 key 返回 key 名，不返回空串 | 露出来才查得到 |
| runtime switch | n. | 运行时切换 | `/lang` 不重启即生效 | run + time 的老搭档 |

## 十五、模型池与费用（2026-11-21 起）

| 单词 | 词性 | 含义 | 项目实例 | 记忆锚点 |
|:---|:---|:---|:---|:---|
| hard filter | n. | 硬过滤（不合格直接淘汰） | `rank_models` 第 1、2 层：数据安全、显存上限 | 与 soft ranking（只排序）相对 |
| headroom | n. | 余量、余裕 | 显存只准用 80%，20% 是 headroom | head（头）+ room（空间）= 头顶还留空 |
| exchange rate | n. | 汇率 | `USD_TO_CNY = 7.2` 只用于统一口径比价 | exchange（兑换）+ rate（比率） |
| token usage | n. | token 用量 | 云端 `usage.prompt_tokens`、Ollama `prompt_eval_count` | usage = 用量，不可数 |
| cache hit | n. | 缓存命中 | `/api/ps` 5 秒 TTL，命中就不打 HTTP | 与 cache miss（未命中）相对 |
| variable shadowing | n. | 变量遮蔽 | `/cost` 里写 `t = ...` 撞了翻译函数 `t()`，UnboundLocalError | shadow（遮住）= 内层同名变量盖住外层 |
| graceful degradation | n. | 优雅降级 | 主模型 402 时自动落到本地模型 | 功能打折但不瘫 |
| dead code | n. | 死代码 | 未接入 `route()` 的 `rank_models` 曾属死代码 | 不可数，不说 dead codes |
| no-op | n./adj. | 空操作 | 三个字段全缺时，漏斗排序等于 no-op | operation 的缩写，做了等于没做 |
| preference file | n. | 偏好文件 | `locale_pref.json` 记 /lang 的选择 | prefer（更偏爱）→ preference |
| commit to disk⭐ | v. | 落盘 | `save_preference()` 把语言写进文件 | commit = 提交，disk = 磁盘；反义 in-memory |
| base rate | n. | 基数（分母） | 降幅题：(旧−新)/旧，分母是旧值 | base = 底数，别拿新值当底 |
| integer division | n. | 整除 | `k_max = B // c` 的 `//` | 与 round off 相对 |
| incur⭐ | v. | 招致（成本） | agents that incur a continuous cost | in-（进入）+ cur（跑）；反义 avoid |
| comma splice | n. | 逗号粘连 | `We incur，it take us` 两个独立句用逗号连 | splice = 拼接（剪接胶片） |
| reciprocal | n./adj. | 倒数 | 取倒数解 D：1/0.9409 = 1.0628 | re + pro + cal，来回翻 |
| spelling variant | n. | 拼写变体 | behaviour / behavior 这类英美差异 | vary（变化）→ variant |
| override pack | n. | 覆盖包 | en_GB 只写差异 key、其余继承 en_US | override = 盖住上面一层 |
| de facto standard | n. | 事实标准 | 技术文档的美式拼写 | de facto（事实上）对 de jure（法律上）|
| footprint accounting | phr. | 占用自报账（状态自己算出占多少字节） | `footprint_probe.py` 五项：参数/梯度/优化器/扫描/注意力 | foot（脚）+ print（印）= 踩下去留多深的印 |
| orthogonal leakage | phr. | 正交泄漏（本该只沿一个方向动，却漏到别的方向） | S-3 判据：擦除后非 key 方向的残留必须 < 1e-6 | ortho（直）+ gon（角）= 直角方向；leak = 漏 |
| bucket invariance | phr. | 桶内不变性（同一条序列混在不同批次里结果不变） | S-5：单跑 vs 混桶，输出差 < 1e-6 | bucket = 桶：同路径的序列装进同一个桶 |
| zero-shot transfer | phr. | 零样本迁移（没在该任务上训练，直接拿来用） | choice_lora 用中文选择题微调，却直接考英文 COPA | zero = 零 + shot = 试一次：一次都不给示例 |
| surface statistics | phr. | 表层统计（只看词面共现，不看意义） | n-gram 臂就是 surface statistics（表层统计），7 万条也答不对常识题 | surface = 表面；statistics = 统计量 |
| held-out benchmark | phr. | 留出基准（没参与调参、专门留给检验的数据） | PIQA 是 held-out benchmark（留出基准），没有进过任何一轮训练 | held out = 留出来不给看 |
| error analysis | phr. | 错误分析（把错题逐条拆开看错在哪） | COPA 的 error analysis（错误分析）把 0.77 拆成 cause/effect 两组 | error = 错误；analysis = 分析 |
| breakdown | n. | 分组拆解 / 分解表 | The breakdown（拆解）shows cause 0.73 vs effect 0.81. | break down = 拆开；breakdown 是其名词 |
| asymmetrical | adj. | 不对称的 | The gap is too small to call asymmetrical（不对称的）. | a-（否定）+ symmetry → symmetrical → asymmetrical |
| stability check | phr. | 稳定性复核（换切片/重采样看结论会不会翻） | A stability check（稳定性复核）shows the gap is borderline. | stability = 稳定；check = 检查 |
| permutation test | phr. | 置换检验（打乱分组标签看差异还成不成立） | The permutation test（置换检验）gave p=0.057. | permute = 排列、置换 |
| borderline | adj. | 擦线的、临界的 | p=0.0566 is borderline（擦线的）, not significant. | border = 边界 + line = 线 |
| replicate | v. | 复现（换模型/换数据重做得到同结果） | The label bias did not replicate（复现）on the 0.5B model. | replication 名词；reproduce 侧重重跑，replicate 侧重再验证 |
| exploratory | adj. | 探索性的（先出假设，不作结论） | The cause gap is exploratory（探索性的）, not confirmatory. | explore = 探索 + -atory 形容词后缀 |
| capacity gap | phr. | 容量差（模型规模不同带来的能力差） | We cannot claim a capacity gap（容量差）yet. | capacity = 容量/能力；gap = 差距 |
| expand the sample | phr. | 扩样本 | We expanded the sample（扩样本）from 100 to 400 items. | expand = 扩大；sample = 样本 |
| contamination | n. | 数据污染（评测数据混进训练语料） | Public train splits carry contamination（污染）risk. | contaminate 动词；近义 leakage |
| effect size | phr. | 效应量（差多大，不是显不显著） | 9.1pp is below the effect-size threshold（效应量门槛）. | effect = 效应 + size = 大小 |
| statistical power | phr. | 统计功效（真有效时应能测出来的概率） | The cause test had low statistical power（统计功效）. | power 在这里不是"力量"，是检出能力 |
| underpowered | adj. | 功效不足的 | A 400-item test is underpowered（功效不足的）for a 9-point gap. | under-（不足）+ powered（有功效） |
| minimum detectable effect | phr. | 最小可检测效应 | With n=200, the minimum detectable effect（最小可检测效应）is 12.6 points. | detect = 检测 + -able = 能检测的 |
| compositional generalization | phr. | 组合泛化 | The pairing probe tests compositional generalization（组合泛化）. | compose = 组合 + -ition + -al |
| relational | adj. | 关系的（看两者关系，不看词面） | The model makes relational（关系的）judgments, not word matching. | relation 名词；反义 surface-level |
| surface matching | phr. | 表层匹配（只比词面重合） | Surface matching（表层匹配）only reached 0.564. | surface = 表面 + match = 匹配 |
| hard negative | phr. | 硬负例（与正例很像的干扰项） | Hard negatives（硬负例）share many words with the premise. | negative = 负例；反义 easy negative |
| distractor | n. | 干扰项 | The distractor（干扰项）was picked by word overlap. | distract = 分散注意 + -or 施动者 |
| lead | n. | 领先幅度 | The lead（领先幅度）over overlap is 73 points. | lead 此处作名词「领先量」；动词读 /liːd/ |
| counterfactual | adj./n. | 反事实的（改一个条件再问结果） | The counterfactual test swaps the premise. | counter-（反）+ factual（事实的） |
| flip rate | phr. | 翻转率（偏好随输入反转的比例） | The flip rate（翻转率）is 0.89. | flip = 翻转 + rate = 比率 |
| premise swap | phr. | 前提互换 | A premise swap（前提互换）changed the ranking. | swap = 交换，A for B |
| premise sensitivity | phr. | 前提敏感性（输出随前提变化） | Premise sensitivity（前提敏感性）held on both models. | sensitive 形容词；反义 insensitive |
| pairing seed | phr. | 配对种子（随机配对的随机数种子） | Five pairing seeds（配对种子）gave 0.80–0.83. | seed = 种子，固定它结果可复现 |
| model pool | phr. | 模型池（候选模型集合） | The model pool（模型池）drops models that do not fit. | pool = 池子：候选都泡在里面等筛选 |
| fail rate | phr. | 失败率 | An unmeasured fail rate（失败率）is not zero. | fail = 失败 + rate = 比率；反义 success rate |
| model thrash | phr. | 模型换载（反复装载/卸载模型） | Switching between 7B and 3B causes model thrash（模型换载）. | thrash = 反复折腾；不是 crash（崩溃） |
| free pass | phr. | 免费通过（没被检查就放行） | A zero footprint used to get a free pass（免费通过）. | free = 免费 + pass = 通过 |
| tie-break | phr. | 平局决序（同分时谁在前） | Equal scores fall back to file order, so config order is the tie-break（平局决序）. | tie = 平局 + break = 打破 |
| stable sort | phr. | 稳定排序（同分保持原顺序） | Python's sorted is a stable sort（稳定排序）. | stable = 稳定；反义 unstable |
| online correction ⭐ | phr. | 在线修正（一次纠错后同类题不再犯） | The correction arm tested online correction（在线修正）at the prompt level. | correct 动词 / correction 名词；反义 frozen weights |
| verbatim copy ⭐ | phr. | 逐字照抄 | The model made a verbatim copy（逐字照抄）of the premise in 93 of 100 cases. | verbatim = 逐字；同义 word-for-word |
| McNemar test ⭐ | phr. | McNemar 配对检验（只看前后不一致的样本） | A McNemar test（McNemar 配对检验）gave p=1.2e-19. | paired = 配对；与独立样本卡方区分 |
| format artifact | phr. | 格式假象（结果由提示格式造成，不是机制） | The 100% copying was a format artifact（格式假象）of two Answer tags. | artifact = 人为产物/假象；反义 real effect |
| capacity dependence | phr. | 容量依赖（结论随模型规模变化） | Zero-shot copying shows capacity dependence（容量依赖）. | capacity = 容量 + dependence = 依赖 |
| shift invariance | phr. | 平移不变性（整体加常数不改变结果） | LayerNorm gives the hidden state shift invariance（平移不变性）. | shift = 平移 + invariance = 不变性 |
| zero-mean perturbation | phr. | 零均值扰动 | A zero-mean perturbation（零均值扰动）survived the control test. | mean = 均值；反义 uniform shift（均匀平移） |
| cross-device migration | phr. | 跨设备迁移 | The checkpoint passed cross-device migration（跨设备迁移）. | device = 设备；migration = 迁移 |
| continued training | phr. | 续训（从 checkpoint 接着训） | Cross-device continued training stayed within 1.9e-6. | continue 动词；同义 resume training |
| optimizer state | phr. | 优化器状态（动量等） | Dropping the optimizer state broke the loss match. | state = 状态；常与 restore / reset 搭配 |
| tolerance | n. | 容差（允许的数值偏差） | The loss matched within tolerance（容差）. | tolerant 形容词；搭配 within tolerance |
| dominate | v. | 支配、全面压过 | Exact lookup dominates the hash arm（全面压过）. | 搭配 dominate on accuracy / dominate the market |
| collision wrong-return | phr. | 碰撞误返回（撞桶后返回错误结果） | The collision wrong-return（碰撞误返回）rate reached 0.75. | collision = 碰撞；wrong-return = 误返回 |
| feasibility boundary | phr. | 可行性边界 | The note maps the feasibility boundary（可行性边界）of the hash cache. | feasible 形容词；boundary = 边界 |

---

## 十六、控制面与遥测（2026-12-05 起）

| 单词 | 词性 | 含义 | 项目实例 | 记忆锚点 |
|:---|:---|:---|:---|:---|
| record telemetry from apps | phr. | 从应用采集遥测 | 产句原句 `we recir telemtry from apps.`（纠错：recir→record、telemtry→telemetry、we 大写） | record = 记录；telemetry = 遥测（tele 远 + metry 测量） |
| telemetry ⭐ | n. | 遥测（远距离采集的运行数据） | `control/metrics.py` 采 CPU/内存/磁盘 → `metrics` 表 | tele（远）+ metry（测量）：不用到跟前就能量 |
| sample interval | phr. | 采样间隔 | `LOOM_SAMPLE_INTERVAL` 默认 60 秒；缩到 1 秒，一年占用 ×60 | sample = 抽样；interval = 间隔 |
| threshold alert | phr. | 阈值告警 | `health.py`：磁盘/内存 ≥ 90% 记一条 issue | threshold = 门槛，越线才响 |
| fail-closed | adj. | 失败关闭（出问题就拒绝，不放行） | 护栏不可用 → `EXECUTOR_UNAVAILABLE`，不回退本机 | 与 fail-open 相对：门坏了就锁死 |
| hash chain ⭐ | phr. | 哈希链（每条带上前一条的哈希） | `store.py` 的 `sha256(prev_hash + payload)`；改一条，后面全对不上 | chain = 锁链，一环断全链露 |
| audit trail | phr. | 审计轨迹 | `events` 表只追加，`verify_chain()` 可整链复核 | trail = 走过的痕迹 |
| separate tables | phr. | 分表存放 | 遥测进 `metrics`、审计进 `events`，指标不污染哈希链 | separate = 分开，不混一个账本 |
| canonical json | phr. | 规范化 JSON（键排序 + 紧凑分隔符） | `store._canonical()`：同内容必得同哈希 | canonical = 标准形 |
| append-only | adj. | 只追加，不改旧行 | 事件链只 INSERT，不 UPDATE / DELETE | append = 挂到末尾 |

## 十七、记忆与成本（2026-12-05 起）

| 单词 | 词性 | 含义 | 项目实例 | 记忆锚点 |
|:---|:---|:---|:---|:---|
| shared memory | phr. | 共同记忆 | `memory.py` 的 global / project 作用域共用一份 | shared = 大家共用一本 |
| memory split | phr. | 记忆拆分 | 按 scope × kind 拆条目，一条只放一件事 | split = 拆开，不堆成一段 |
| task ledger | phr. | 任务台账 | `tasks` 表记 job_id + memory_ids + status | ledger = 账簿，一条不落 |
| recover | v. | 恢复（中断后接着做） | `memory recover` 取 pending / running | re + cover = 重新拿回来 |
| trace back | phr. | 倒查 | `trace(job_id)` 串任务 → 记忆 → 事件 | trace = 顺着痕迹往回找 |
| supersede ⭐ | v. | 覆盖（新记忆替换旧记忆） | `supersedes` / `superseded_by` 两列 | super + sede = 坐到上位 |
| scene | n. | 场景 | `scenes.py`：模式 + 记忆 + 成本 + 工具四件套 | 搭好的一台布景 |
| compose | v. | 组合 | 场景由四项组合，不写新判定 | com + pose = 摆到一起 |
| cost per token | phr. | 每 token 成本 | `prices` 表 `per_1k_in` / `per_1k_out` | 单价要带单位，别按次算 |
| waiting cost | phr. | 等待成本 | 延迟秒 × 每秒等待价 | 等人的时间也值钱 |
| break-even output | phr. | 盈亏平衡输出长度 | 端云交点 `L* = 3467` token | break-even = 不赚不赔那一点 |
| cold start | phr. | 冷启动（还没有观测） | `calls = 0` 时先按成本排序 | cold = 还没热起来 |

## 十八、路由器与网络接入（2026-12-05 起）

| 单词 | 词性 | 含义 | 项目实例 | 记忆锚点 |
|:---|:---|:---|:---|:---|
| read-only adapter | phr. | 只读适配器 | `routers.py`：只采计数与版本，不写配置 | read-only = 只能看，不能改 |
| interface counters | phr. | 接口计数器 | `rx_bytes` / `tx_bytes` / `rx_packets` | counter = 一路只增的计数 |
| whitelisted command | phr. | 白名单命令 | `make_ssh_runner` 只放行 `KINDS` 表里的命令 | 名单外的命令连执行机会都没有 |
| link state | phr. | 链路状态 | `ip -o link show` 的 UP / DOWN | link = 这条线通不通 |
| snapshot | n. | 快照（只存最近一次） | `routers.json` 按 device_id 覆盖 | 拍一张，不存胶卷 |
| zero install | phr. | 零安装 | 用系统自带 ssh，不在路由器装软件 | 不往别人机器上塞东西 |
| open files | phr. | 打开文件（动作） | `target.open("w")` 写快照；读远端也是"打开一个文件" | open 是动词，files 是宾语 |
| opening files | phr. | 打开文件（这件事，动名词） | "Opening files read-only keeps the adapter safe." 动名词作主语 | 加 -ing 后变名词，可作主语/介词宾语 |
| loopback traffic | phr. | 回环流量 | 8 MB 走 `127.0.0.1`，只涨 `lo` 计数 | loopback = 自己发给自己 |
| counter delta | phr. | 计数增量 | 实验判据：rx_bytes 前后差 ≥ 8 MB | delta = 前后差值，不看绝对值 |
| change contract | phr. | 变更契约 | `netconfig.py` 只描述改什么，不描述怎么敲 | contract = 双方先约定的形状 |
| preview | v./n. | 预览（不执行） | `netconfig preview` 只出清单 | pre + view = 先看后做 |
| rollback point | phr. | 回滚点 | 风险变更前留快照，失败回到这里 | roll back = 往回滚 |
| screen casting | phr. | 投屏 | `displays.cast` 把播放地址交给电视 | cast = 把画面投出去 |
| SSDP discovery | phr. | SSDP 发现 | 向 239.255.255.250:1900 发 M-SEARCH | discovery = 先找到设备再说话 |
| multicast | n. | 组播（一对多广播） | SSDP 靠组播；被 AP 拦截时一台都发现不了 | multi + cast = 一次发给一组 |
| wake-on-LAN | phr. | 局域网唤醒 | `wake.py` 发 magic packet 叫醒待机设备 | wake + LAN = 从网上叫醒 |
| magic packet | phr. | 魔术包 | 6×FF + MAC×16，共 102 字节 | magic = 内容固定得像咒语 |
| keyevent | n. | 按键事件 | `displays.KEYS` 映射 Android 键码，走 ADB 执行 | key + event = 一次按键输入 |
| ADB over TCP | phr. | 网络调试（ADB 走网络） | `androidtv.connect` 连 `host:5555` | 不用数据线，走网络同一条调试通道 |
| device properties | phr. | 设备属性 | `getprop` 取型号、厂商、安卓版本 | property = 设备自报的参数 |
| key injection | phr. | 按键注入 | `input keyevent 3` 等同于按 Home | inject = 把事件灌进系统 |
| unicast discovery | phr. | 单播发现 | `display discover --host` 直接问某一台 | uni + cast = 只发给一台 |
| AP isolation | phr. | 无线隔离（客户端互不可见） | 开了隔离，同一 Wi-Fi 也互相发现不到 | isolation = 被隔开 |
| friendly name | phr. | 设备显示名 | UPnP 描述里的"客厅电视" | friendly = 给人看的名字 |
| subnet | n. | 子网 | 本机在 <内网网段>，电视也必须在 | sub + net = 网下面再切一层 |
| default gateway | phr. | 默认网关 | 出网段的第一跳，通常是路由器 | gateway = 出去的门 |
| channel orchestration | phr. | 通道编排 | 同一动作多条通道时自动选路 | orchestrate = 把多条线编起来 |
| capability | n. | 能力（声明支持什么动作） | `channels.py` 用 capability 匹配动作 | capable = 有能力的 |
| fallback chain | phr. | 降级链 | 主选失败按顺序退到备选 | fall back = 往后退一步 |
| success rate | phr. | 成功率 | 实验中每格 2000 次里成功的比例 | rate = 比率 |
| marginal gain | phr. | 边际收益 | 链长 3→4 只多 4.1 个百分点 | marginal = 多出来的一点点 |
| independent trials | phr. | 独立试验 | 每次任务互不影响，概率才能相乘 | independent = 互不依赖 |
| trust store | phr. | 信任库 | 系统 / 企业 / 站点三层，系统层只读 | store = 存放受信证书的库 |
| crypto profile | phr. | 密码学配置档 | `intl` 与 `cn-gm` 两档，禁止混用 | profile = 一套固定配置 |
| fingerprint | n. | 指纹（证书哈希） | SHA-256 64 位十六进制，用来认证书 | finger + print = 独一无二的痕迹 |
| cross-validation | n. | 交叉验证 | ARP + DNS + NAC 四源比对 | cross = 交叉，validate = 验证 |
| NAC | n. | 网络准入控制 | 认证通过才允许接入的企业系统 | Network Access Control 的缩写 |
| PTR record | phr. | 反向解析记录 | 由 IP 查域名的 DNS 记录 | pointer 记录，和 A 记录方向相反 |
| idempotency | n. | 幂等（重复执行结果一样） | 同参数重复下发只生效一次 | idem 同 + potency 效力 |
| unicast | n./adj. | 单播（一对一发送） | 控制指令必须单播 | uni 一 + cast 投送 |
| rate limit | phr. | 限速（每秒上限） | 每目标每秒最多 5 条 | rate 速率 + limit 上限 |
| hardware fingerprint | phr. | 硬件指纹 | CPU/主板/磁盘哈希，只存哈希 | fingerprint 指纹，用来认机器 |
| license file | phr. | 许可证文件 | Ed25519 签名的 JSON，离线可验 | license 授权许可 |
| offline activation | phr. | 离线激活 | 导入许可证文件，不联网也能验 | offline 离线 + activation 激活 |
| perpetual license | phr. | 永久许可（买断） | 一次买断，永久可运行 | perpetual = 永久的 |
| maintenance contract | phr. | 维护合同 | 年费只买升级与支持 | maintenance 维护 |
| recurring revenue | phr. | 经常性收入 | 订阅/维护带来的逐年收入 | recurring = 反复发生的 |
| timeout | n. | 超时 | 超过预算即判 TIMEOUT | time + out，时间用完 |
| cancellation | n. | 取消（动作/机制） | 收到取消信号即停 | cancel 动词 → cancellation 名词 |
| orphan task | phr. | 悬空任务 | 进程崩溃后停在 RUNNING 的任务 | orphan 孤儿，没人管 |
| admission control | phr. | 准入控制 | 资源不够就拒绝新任务 | admit = 允许进入 |
| parallel limit | phr. | 并行上限 | 默认核数减一 | parallel 并行 |
| output cap | phr. | 输出上限 | 超限只留预览与原始大小 | cap = 上限/封顶 |
| envelope | n. | 信封（消息封装） | 外层只放元数据，明文在密文里 | envelope 信封 |
| AEAD | n. | 认证加密 | AES-GCM 同时保证机密与完整 | Authenticated Encryption with Associated Data |
| replay window | phr. | 重放窗口 | 记住用过的 nonce，重复即拒 | replay 重放 |
| ciphertext length | phr. | 密文长度 | 等于明文长度加 16 字节标签 | cipher 密文 |
| authentication tag | phr. | 认证标签 | AES-GCM 附在密文后的 16 字节 | 用来验完整性与来源 |
| hex encoding | phr. | 十六进制编码 | 一个字节变两个字符，体积翻倍 | hex = 16 |
| replay attack | phr. | 重放攻击 | 把旧消息再发一次骗系统执行 | replay 重放 |
| certificate authority | phr. | 证书颁发机构 | 签发并背书证书的机构（CA） | authority 权威机构 |
| cost-effectiveness | n. | 性价比 | 收益与成本之比 | cost 成本 + effective 有效 |
| key distribution | phr. | 密钥分发 | 把同一密钥安全交给两端 | distribution 分发 |
| end-to-end encryption | phr. | 端到端加密 | 中继只看到密文 | end-to-end 从头到尾 |
| fail closed | phr. | 失败关闭 | 配置不对就拒绝，不降级 | 与 fail open 相反 |
| key rotation | phr. | 密钥轮换 | 定期换密钥，旧钥留重叠期 | rotation 轮换 |
| overlap window | phr. | 重叠窗口 | 新旧密钥同时可用的时段 | overlap 重叠 |
| key id | phr. | 密钥标识 | 信封里标 kid，用来选密钥 | id = identifier |

## 十九、结构与实验对照（2026-12-06 起）

| 单词 | 词性 | 含义 | 项目实例 | 记忆锚点 |
|:---|:---|:---|:---|:---|
| failure control | phr. | 失效对照（故意做坏的臂，检验指标能否区分） | 调制线的 rand 臂：同参数量随机冻结 Δ | control = 对照组，专门拆穿假效果 |
| parameter overhead | phr. | 参数开销 | G2 增量 27,648，仅占 G3 的 5.5%，val 却变差 | overhead = 多背的行李，没换到收益就白背 |
| wall-clock time | phr. | 墙钟时间（实际流逝时间） | G2 每种子 585s vs G0 442s，多 32% | wall clock = 墙上挂钟，不是 CPU 累加 |

## 二十、条件激活与统计（2026-12-06 起）

| 单词 | 词性 | 含义 | 项目实例 | 记忆锚点 |
|:---|:---|:---|:---|:---|
| activation rate | phr. | 激活率（触发条件激活的请求占比） | P0 实测 90.1%，超过 60% 说明「按需」名不副实 | activation = 开机，rate = 占比 |
| cost multiplier | phr. | 成本倍数 | $(1-a)+a\cdot(c_1/c_0)$：a=0.9011、c=1.825 时 1.74× | multiply = 乘，倍数就是乘出来几倍 |
| Wilson interval | phr. | Wilson 置信区间（小样本比例专用） | 82/91 → 82.3–94.7%，比正态近似稳 | Wilson = 人名，别写成 normal interval |
| selection bias | phr. | 选择偏差（样本不是从目标总体随机抽的） | 91 条模型请求里 76 条是我自测 /orchestrate，a 不能代表生产流量 | selection = 挑谁进来，bias = 系统性的歪 |

## 二十一、引擎契约与设计语言（2026-12-06 起）

| 单词 | 词性 | 含义 | 项目实例 | 记忆锚点 |
|:---|:---|:---|:---|:---|
| request cancellation | phr. | 请求取消（生成中途主动停止） | `engine.cancel()` 关闭活动连接，流式返回已收内容 + “已取消” | cancel = 划掉，请求还没完就被划掉 |
| capability declaration | phr. | 能力声明（接口自报支持什么） | `capabilities()` 里 `tools` 从 True 改 False，因为是假声明 | declare = 申报，申报了就得兑现 |
| contrast ratio | phr. | 对比度（前景与背景亮度之比） | ink/canvas 16.99:1；accent/canvas 3.76:1 → accent 不能当正文 | contrast = 反差，ratio = 比值 |
| design token | phr. | 设计令牌（颜色/字号等最小可复用变量） | `--canvas`、`--ink`、`--accent` 写在 design-language.md | token = 一枚代币，样式统一用它结算 |
| engine lifecycle | phr. | 引擎生命周期（创建→使用→释放） | `_active_engine` 保存引用，`finally` 里 `close()` 并清空 | life + cycle，从生到死的闭环 |
| end-to-end cancel | phr. | 端到端取消（用户按键到引擎断开全链路打通） | Ctrl+C → `cancel_current()` → `engine.cancel()` → 关闭连接 | end to end，从头到尾一条链 |
| server-sent events | phr. | 服务端推送事件（HTTP 长连接逐帧下发，缩写 SSE） | `/api/chat/stream` 每段一帧 `data:{"delta":...}` | server 推、client 收，不用轮询 |
| backend parity | phr. | 后端对齐（补齐后端与成熟内核之间的能力差） | server 原本只调 `process()`，补上流式/取消才算对齐 | parity = 相等，两边能力打平 |
| task decomposition | phr. | 任务拆解（把大任务切成模型能处理的小块） | `split_by_budget` 按句边界装箱，单句超长硬切 | decompose = 分解，把整体拆成零件 |
| capability-aware routing | phr. | 能力感知路由（按模型实际条件派任务） | `ModelCapability` 算可用预算，装不下标 `unassigned` | aware = 有意识的，routing = 派单 |
| empty run | phr. | 空跑（输入超限，模型没产出白算一次） | 整段超预算返回空串；路由后空跑率 100%→0% | empty = 空，run 是“跑一次” |
| orchestration loop | phr. | 编排闭环（意图→能力→计划→授权→分派→合并一圈跑通） | `task_pipeline.execute_plan` 串起整条链 | orchestrate = 编排，loop 一圈闭环 |
| authorization gate | phr. | 授权闸门（越界前先问用户放不放行） | 装不下或块数 >3 时 `needs_confirmation` 返回 True | authorize = 授权，gate = 闸门 |
| micro-benchmark | phr. | 微基准（只测一个小内核的纯算力） | `tools/bench_pack.py` 只测拆装，不测端到端 | micro = 微小，benchmark = 基准测试 |
| privacy budget | phr. | 隐私预算（一个任务最多允许泄漏多少敏感信息） | 隐私分配器里 `Σ leak ≤ E`，E=0 时退化为只准本地 | budget = 额度，花完就不能再外发 |
| task allocation | phr. | 任务分配（把切好的块派给本地/云端哪一档） | `task_router.allocate` 先按容量筛，再按隐私预算选 | allocate = 分派，不是随便塞 |
| threat model | phr. | 威胁模型（先写清防谁、防什么、防不住什么） | P0 任务卡：云端运营方不可信、回退不得扩大权限 | model = 模型，这里指“假设图” |
| performance ceiling | phr. | 性能上限（这套系统最多能压到多快） | 编排层换语言对端到端只占 0.0018%，性能上限在推理引擎 | ceiling = 天花板，再往上顶不到了 |
| hot path | phr. | 热路径（每次请求都必走的关键路径） | 分配决策在热路径，目标 <5ms；探测走缓存，不进热路径 | hot = 高频，path = 走的那条路 |
| provenance | phr. | 来源（字段是用户声明、接口探测还是实测） | `ModelCapability.source`：declared / probed / measured / default | prove 的派生，证明“从哪来” |
| fixture | phr. | 测试样例（固定输入，用来复现解析行为） | `fixtures/ollama_show_sample.json` 只做解析测试，不是实测数据 | fix = 固定，-ture = 夹具 |
| lint rule | phr. | 静态检查规则（不运行程序，靠规则扫代码） | `dune-init` 用官方 lint rule 兜底：ESLint / Ruff / golangci-lint | lint = 扫代码，rule = 规则 |
| team governance | phr. | 团队治理（谁负责、怎么审、什么时候停） | Grok Bot 总则：事权边界、四段式交付、Token 熔断 | govern = 治理，-ance = 名词 |
| acceptance test | phr. | 验收测试（完成前必须通过的测试） | `hermes_probe_parameter_count.md` 的验收测试：4 passed | accept = 接受，-ance = 名词 |
| fallback | phr. | 回退（主路径失败时的备用路径） | 先找 `general.parameter_count`，找不到用 `llama.parameter_count` 做 fallback | fall + back = 往回退 |
| use case | phr. | 用例（一个具体使用场景） | 最终 APP 的 use case：读 `/api/show` 输出模型能力 | use = 使用，case = 场景 |
| variable | phr. | 变量（可命名的值） | `let model = "qwen2.5:3b";` 定义一个 variable | vary = 变化，-able = 可变的 |
| condition | phr. | 条件（if 判断的表达式） | `context_tokens >= 8192` 是一个 condition | condition = 条件 |
| context window | phr. | 上下文窗口（一次能看进多少 token） | qwen2.5:3b 上线 32,768，200M 只是口号 | window = 窗口，看进去的那一片叫 window |
| thinking budget | phr. | 思考预算（推理模型花在思考上的输出 token 上限） | deepseek-r1:1.5b 在 num_predict=128 时把预算全烧在思考上，返回空串 | budget = 额度，烧完就没了 |
| parameter grid | phr. | 参数网格（几个参数的组合集合） | 4 个 num_predict × 2 个 temperature = 8 个 arm 的 parameter grid | grid = 网格，格点就是组合 |

## 统计与计划

- 当前词汇量：约 278 个（⭐ 核心词 39 个）
- 2026-12-08 增补（L2 任务轮）：use case、variable、condition（3 条）
- 2026-12-08 增补（任务重排轮）：acceptance test、fallback（2 条）
- 2026-12-07 增补（规则文件评估轮）：lint rule、team governance（2 条）
- 2026-12-07 增补（Rust 探测模块轮）：provenance、fixture（2 条）
- 2026-12-07 增补（语言选型轮）：performance ceiling、hot path（2 条）
- 2026-12-07 增补（隐私分配轮）：privacy budget、task allocation、threat model（3 条）
- 2026-12-07 增补（编排闭环轮）：orchestration loop、authorization gate、micro-benchmark（3 条）
- 2026-12-07 增补（任务路由器轮）：task decomposition、capability-aware routing、empty run（3 条）
- 2026-12-06 增补（HTTP 后端轮）：server-sent events、backend parity（2 条）
- 2026-12-06 增补（取消接线轮）：engine lifecycle、end-to-end cancel（2 条）
- 2026-12-06 增补（引擎收口 + 设计语言轮）：request cancellation、capability declaration、contrast ratio、design token（4 条）
- 2026-12-06 增补（中间路线 P0 轮）：activation rate、cost multiplier、Wilson interval（3 条）
- 2026-12-06 增补（P0 复核轮）：selection bias（1 条）
- 2026-12-05 增补（真实 Linux 实验轮）：open files、opening files、loopback traffic、counter delta（4 条）
- 2026-12-05 增补（变更契约轮）：change contract、preview、rollback point（3 条）
- 2026-12-05 增补（电视投屏轮）：screen casting、SSDP discovery、multicast（3 条）
- 2026-12-05 增补（唤醒轮）：wake-on-LAN、magic packet、keyevent（3 条）
- 2026-12-05 增补（ADB 轮）：ADB over TCP、device properties、key injection（3 条）
- 2026-12-05 增补（单播发现轮）：unicast discovery、AP isolation、friendly name（3 条）
- 2026-12-05 增补（网络诊断轮）：subnet、default gateway（2 条）
- 2026-12-05 增补（通道编排轮）：channel orchestration、capability、fallback chain（3 条）
- 2026-12-05 增补（降级实验轮）：success rate、marginal gain、independent trials（3 条）
- 2026-12-05 增补（证书策略轮）：trust store、crypto profile、fingerprint（3 条）
- 2026-12-05 增补（身份交叉验证轮）：cross-validation、NAC、PTR record（3 条）
- 2026-12-05 增补（多设备下发轮）：idempotency、unicast、rate limit（3 条）
- 2026-12-06 增补（授权轮）：hardware fingerprint、license file、offline activation（3 条）
- 2026-12-06 增补（计费模式轮）：perpetual license、maintenance contract、recurring revenue（3 条）
- 2026-12-06 增补（引擎底层轮）：timeout、cancellation、orphan task（3 条）
- 2026-12-06 增补（容量准入轮）：admission control、parallel limit、output cap（3 条）
- 2026-12-06 增补（传输加密轮）：envelope、AEAD、replay window（3 条）
- 2026-12-06 增补（密文长度轮）：ciphertext length、authentication tag、hex encoding（3 条）
- 2026-12-06 判卷记录：`Emails not need to be put in envelope` → `Emails do not need to be put in an envelope.`（缺助动词 do、缺冠词 an）
- 2026-12-06 增补（重放窗口轮）：replay attack、certificate authority、cost-effectiveness（3 条）
- 2026-12-06 增补（网页加密轮）：key distribution、end-to-end encryption、fail closed（3 条）
- 2026-12-06 增补（密钥轮换轮）：key rotation、overlap window、key id（3 条）
- 2026-12-05 增补（路由器只读接入轮）：read-only adapter、interface counters、whitelisted command、link state、snapshot、zero install（6 条）
- 2026-12-05 增补（记忆与成本轮）：shared memory、memory split、task ledger、recover、trace back、supersede⭐、scene、compose、cost per token、waiting cost、break-even output、cold start（12 条）
- 2026-12-05 增补（遥测入库轮）：record telemetry from apps、telemetry⭐、sample interval、threshold alert、fail-closed、hash chain⭐、audit trail、separate tables、canonical json、append-only（10 条）
- 2026-12-04 增补（A/B 双基准轮）：zero-shot transfer、surface statistics、held-out benchmark（零样本迁移 / 表层统计 / 留出基准）
- 2026-12-05 增补（COPA 错误拆解轮）：error analysis、breakdown、asymmetrical（错误分析 / 分组拆解 / 不对称）
- 2026-12-05 增补（稳定性复核轮）：stability check、permutation test、borderline（稳定性复核 / 置换检验 / 擦线的）
- 2026-12-05 增补（跨模型复核轮）：replicate、exploratory、capacity gap（复现 / 探索性的 / 容量差）
- 2026-12-05 增补（扩样本轮）：expand the sample、contamination、effect size（扩样本 / 数据污染 / 效应量）
- 2026-12-05 增补（任务记忆轮）：task memory、trace back、completion summary（任务记忆 / 倒查 / 完成摘要）
- 2026-12-05 增补（资源索引轮）：resource index、search hit、auto rebuild（资源索引 / 检索命中 / 自动重建）
- 2026-12-05 增补（样本量结算轮）：statistical power、underpowered、minimum detectable effect（统计功效 / 功效不足 / 最小可检测效应）
- 2026-12-05 增补（组合泛化轮）：compositional generalization、relational、surface matching（组合泛化 / 关系的 / 表层匹配）
- 2026-12-05 增补（硬负例轮）：hard negative、distractor、lead（硬负例 / 干扰项 / 领先幅度）
- 2026-12-05 增补（反事实探针轮）：counterfactual、flip rate、premise swap（反事实 / 翻转率 / 前提互换）
- 2026-12-05 增补（反事实跨模型轮）：premise sensitivity（前提敏感性）
- 2026-12-05 增补（5 种子稳定性轮）：pairing seed（配对种子）
- 2026-12-05 增补（1.5B 5 种子结算轮）：floating-point underflow、paired difference（浮点下溢 / 配对差值）
- 2026-12-05 增补（跨家族复核轮）：cross-family replication、monotonic（跨家族复现 / 单调的）
- 2026-12-05 增补（生成式探针轮）：copy the premise、free-form generation、measurement validity（照抄前提 / 自由生成 / 测量效度）
- 2026-12-05 增补（在线修正探针轮）：online correction、verbatim copy、McNemar test（在线修正 / 逐字照抄 / McNemar 配对检验）
- 2026-12-05 增补（跨容量 + 格式对照轮）：format artifact、capacity dependence（格式假象 / 容量依赖）；前三个短语本轮起标 ⭐
- 2026-12-05 增补（链路 4 跨设备迁移轮）：shift invariance、zero-mean perturbation、cross-device migration（平移不变性 / 零均值扰动 / 跨设备迁移）
- 2026-12-05 增补（链路 4 续训轮）：continued training、optimizer state、tolerance（续训 / 优化器状态 / 容差）
- 2026-12-06 增补（哈希可行性边界报告）：dominate、collision wrong-return、feasibility boundary（支配 / 碰撞误返回 / 可行性边界）
- 2026-12-05 增补（样本外扩测轮）：out-of-sample check、confidence interval、statistical power（样本外检查 / 置信区间 / 统计功效）
- 2026-11-12 增补（Q1/Q2/Q4 攻坚轮）：footprint accounting、orthogonal leakage、bucket invariance（账本自报账 / 正交泄漏 / 桶内不变性）
- 2026-11-11 增补（i18n 落地 + 语言包决策）：display order、missing key、runtime switch、preference file、commit to disk⭐、base rate、integer division、incur⭐、comma splice、reciprocal、spelling variant、override pack、de facto standard（13 条；本轮补记 11-09～11-11 未入账的短语）
- 2026-11-06 增补：spaced repetition、active recall、mini presentation、corpus、JSON Lines、clear history、runtime error（学习机制升级：三级出现 + 演讲题 + 语料库 corpus/sentences.jsonl）
- 收录来源：agent_core.py、models.json、learbing_01/02 实战、V1-V2 全部教学、yuanheng/planner.py 实战
- 2026-09-14 增补：route/router/routing 三兄弟拆分（任务B实战 + L275-278 讲解）、AttributeError（未初始化属性实验）
- 2026-09-19 增补：icon、display（任务B+C：/add 与 /models 增强，新增"界面与输出"分类）、escape（任务D：f-string 转义 `{{`）
- 2026-09-26 增补：search、group、placeholder（任务D：正则刮取三件套 + f-string 占位符）
- 2026-10-04 增补：unpack、shadow、mock（CLI 接入实战：解包崩溃 + 变量遮蔽 + 替身测试）、instance、signature（实例化先看 __init__ 签名）、planner、framework（Task Planner 上线）；agent 词条更新为 YuanHengAgent
- 2026-10-09 增补：anchor（L19 锚点提取实战）；新增"十、战略与商务"：pre-mortem、FUD、lighthouse customer（竞争者视角备忘录）；anchor sharing（L19 v2 负结果根因）
- 2026-10-09 增补（english-rules.md E1 级启动）：deterministic⭐、buffer、guard clause（Task 3 tier_router 实战）
- 2026-10-14 增补：contract、silent failure、confirm（任务5.1 实战：接口契约 / 静默失败 / 触发闸门）
- 2026-10-15 增补（Task 7/8 缓存观测 + 守卫三级裁决实战）：cache hit⭐、semantic cache、trace⭐、ablation（farquest/cache+observe 与 B0-B4 实验设计）；stemming、lemmatization、homoglyph、enumeration、reduction、fuzzy⭐（词形管道与裁决体系）；verdict、triage（三级裁决体系）
- 2026-10-16 增补（任务5.3 实战）：execute⭐、unified（逐步执行引擎 + 休眠模式命名）、for-else、expression、generator、list comprehension（sum 生成器表达式 + for-else 事故）
- 2026-10-16 增补（战略 v2 模型技术三方向，P3 远期）：hybrid architecture、mechanistic interpretability、model auditing（PROJECT_MASTER_PLAN_V2 §3：Mamba×Transformer 混合架构 / 模型审查）
- 2026-10-18 增补（方向 3 激活探针预实验 + 本地扩样本踩坑）：base model⭐、instruct model⭐、chat template、degenerate（base 0.5B 灌模板复读乱码的根因）；hidden state、activation、linear probe、sigmoid（探针机制）；AUC、precision、recall、confidence interval、bootstrap、data leakage（评测口径与防泄漏）；ceiling effect、negative result、confound（扩样本后探针不再优于元数据基线 → 记负结果）
- 2026-10-26 增补：readout、entry point、default-on（启动协议固化：AGENTS.md + `.trae/rules` + CLAUDE.md + §十四 四入口，默认开启免提示词）
- 2026-10-26 增补（四资产分析师报告）：research portfolio、edge node、production-ready（升学研究档案 / dsh 边缘节点定位 / 网关生产化缺口口径）
- 2026-10-27 增补（V2 任务4 打分调度实战）：bigram、intersection、stable sort（描述匹配三件套：两字一对 / 集合交集 / 平局保序）
- 2026-11-02 增补（H3 全面审计轮）：preregistered criterion、pseudo-duplicate row、labeled set、evaluation loop（判据预注册 / 伪重复行检测 / 路由标注集 / 评测闭环）
- 2026-11-03 增补（预注册续讲：判据失效怎么处理）：evidence downgrade、in-process control、backdated entry（证据降级留档 / 过程对照组 / 补写须标日期）；exploratory analysis、confirmatory analysis、circular reasoning（探索性出假设 / 验证性出结论 / 出题答题同一份数据）
- 2026-11-04 增补（M-08 讲授轮）：standard error、statistically significant（标准误 = s/√n / 统计显著——判"差 vs 种子噪声"专用）
- 2026-11-04 增补（定位转向轮）：whole-system first、repositioning、system prompt（整体优先 / 定位重定 / 系统提示词）；upgrade headroom、hardware-agnostic（升级余量 / 不锁死硬件）；innovation admission、existing solutions（创新准入流程 / 现有方案对比）
- 2026-11-08 增补（任务13.1 共享聊天页）：language pack、fallback chain（语言包三批策略 + 缺 key 回退链）
- 2026-11-10 增补（i18n 基础设施落地）：display order、missing key、silent failure（已在表则复用）（展示顺序 / 缺 key / 静默失败——缺 key 露 key 名而不是空串）；built-in batch、runtime switch（内置批次 / 运行时切换）
- 2026-11-29 增补（账本实验三轮 + 口径更正 + 远程实验调度）：readout width（读出口带宽）、parameter-matched control（参数匹配对照）、pre-registration（判据预登记）、same-protocol baseline（同口径基线）、slots per fact（每事实槽数）、protocol error（口径错误）、plateau（平台化）、write side（写入端）、content blending（内容混合）、decisive test（决定性检验）、equal capacity（同容量）、denominator（分母）、load-bearing conclusion（承重结论）；作业面：ping 不通 → 换 `AIR_BRIDGE`、`setsid` 脱离、`PUT` 推文件后 `grep -c` 校验
- 2026-11-30 增补（B 阶段 L=512 真实文本三臂：压缩 vs 全注意力）：监督密度（supervision density）⭐、信息瓶颈（information bottleneck）⭐、全注意力（full attention）⭐、针在草堆（needle in a haystack）、可学习性（learnability）
- 2026-12-06 增补（思考流接入）：thinking stream、first activity time、cold load（思考流 / 首活动时间 / 冷加载——首活动 = 第一块任何内容到达，不是首答案）；callback hook、step-by-step display、temporary switch（回调钩子 / 逐步显示 / 临时切换——切模型后必须恢复）
- 2026-12-06 增补（量化保真轮）：decision fidelity、margin gating、operating curve（决策保真度 / 边际门控 / 工作曲线——按置信差距决定采纳或升级）
- 2026-12-06 增补（引擎超时轮）：error classification、read timeout、fallback path（错误分类 / 读超时 / 回落路径——超时不能混进“未知错误”）
- 2026-12-06 增补（记忆注入轮）：handoff injection、resume a task、stale plan（历史摘要注入 / 续做任务 / 过期计划——计划缓存要随上下文失效）
- 2026-12-06 增补（摘要提质轮）：completion summary、informative summary、key artifact（完成摘要 / 有信息量的摘要 / 关键产物——摘要要能支撑续做）
- 2026-12-06 增补（T1' 调制轮）：failure control、parameter overhead、wall-clock time（失效对照 / 参数开销 / 墙钟时间）
- 2026-12-06 增补（流式记账/审查轮）：streaming accounting、fallback restore、incomplete task（流式记账 / 回退恢复 / 未完成任务——流式调用也要入账，失败要切回原模型）
- 2026-12-06 增补（TLS 接入轮）：self-signed certificate、certificate verification、transport layer security（自签证书 / 证书校验 / 传输层安全——校验只做一次、不留跳过开关）
- 2026-12-06 增补（TLS 网页通道轮）：trust store、connection reset、half-open connection（信任库 / 连接重置 / 半开连接——只接一条就停服要主动关掉它）
- 2026-12-06 增补（证书到期轮）：expiry date、renew a certificate、days remaining（到期日 / 续期证书 / 剩余天数——提前告警好过握手时才发现）
- 2026-12-06 增补（证书续期轮）：overwrite、take effect、restart required（覆盖写入 / 生效 / 需重启——续期覆盖文件后旧进程仍用旧证书）
- 2026-12-09 增补（应用内续期轮）：in-app、admin action、bad params（应用内 / 管理动作 / 参数非法——续期接口要过护栏并埋点）
- 2026-12-10 增补（多 Agent 四层轮）：verifier、reward hacking、prompt caching（验证器 / 奖励作弊 / 提示缓存——验证器决定上限，追加优于改写才能命中缓存）
- 2026-12-06 增补（内存归还轮）：working set、native call、cross-platform（工作集 / 原生调用 / 跨平台——卸载模型后还要把本进程内存还给系统）
- 2026-12-06 增补（CI 轮）：matrix build、smoke test（矩阵构建 / 冒烟测试——三系统各跑一次真实原生调用）
- 2026-12-06 增补（E 线方案轮）：state machine、allowlist、reward hacking（状态机 / 白名单 / 奖励投机——触发式闭环三件套：状态可观测、动作只准清单内、投机要能被记忆表抓出来）
- 下批预告：任务E（模型热更换）会遇到 context/history 相关词；任务5.4 进度汇报会遇到 progress

*创建：2026-09-13 ｜ 维护规则见文首"使用规则"*
