"""YuanHeng CLI 交互入口（yuanheng 包模块之一）

职责：命令行主循环（/help /models /route /switch /add /plan exit + 复杂任务自动拆解确认）
来源：2026-09-27 从 agent_core.py 的 main() 拆分独立
"""

from yuanheng.core import YuanHengAgent
from yuanheng.i18n import get_translator, t
from yuanheng.workers import WorkerHub

__version__ = "1.13.0"  # 2026-12-06：Ctrl+C 取消生成（普通对话 / /plan / /orchestrate）

# 国内模型来源：只导入这些厂商；境外强模型端点协议不同，不在此列
DOMESTIC_PROVIDERS = {"deepseek", "zhipu", "aliyun", "moonshot"}


def registry_model_entry(info):
    """把 farquest 注册表条目翻译成 models.json 条目（只存 key 的环境变量名）"""
    return {
        "name": info.get("api_model") or info.get("name"),
        "api_url": info["base_url"].rstrip("/") + "/chat/completions",
        "type": "cloud",
        "footprint_mb": 0,
        "cost_per_1k": 0,
        "cost_currency": "CNY",
        "api_key_env": info.get("auth_ref"),
        "description": info.get("note") or info.get("name", ""),
    }


def run_promise_plan(agent, task):
    """展示计划 → 用户确认 → 按计划执行（/plan 与复杂任务通道共用）

    调用预算是承诺的一部分：规划 1 次 + 每步 1 次，执行中不重新规划。
    """
    from yuanheng.task_memory import TaskMemory

    plan = agent.plan_task(task, memory=TaskMemory())
    steps = plan["steps"]
    model_steps = len([s for s in steps if s["action"] != "local"])
    print(f"\n计划来源：{plan['source']} ｜ 步数：{len(steps)} "
          f"（本地 {len(steps) - model_steps}）｜ 预计调用：{1 + model_steps} 次")
    for step in steps:
        print(f"  [{step['step_id']}] {step['action']} ｜ model={step['model']} ｜ {step['input']}")
    if plan.get("error"):
        print(f"  （规划退化：{plan['error']}）")
    if plan.get("truncated"):
        print("  注意：计划步数超上限，已截断")
    if input("要按这个计划执行吗？(y/n) ").strip().lower() != "y":
        return

    def on_step(step_id, action, model):
        if action == "local":
            return
        print(f"\n[{step_id}] {action}（{model}）：", end="", flush=True)

    try:
        result = agent.execute_plan(plan, on_step=on_step,
                                    on_chunk=lambda piece: print(piece, end="", flush=True))
    except KeyboardInterrupt:
        # Ctrl+C：通知活动引擎关闭连接，本次执行作废，不回写历史
        agent.cancel_current()
        print("\n已取消本次生成")
        return
    # 模型步已边收边显示；这里只补 local 值（失败信息在下方单独打印）
    for row in result["results"]:
        if row["action"] == "local":
            print(f"\n[{row['step_id']}] local：{row['answer']}")
    print(f"\n本次合计模型调用 {1 + result['calls']} 次（规划 1 + 执行 {result['calls']}）")
    if result["error"]:
        print(f"第 {result['stopped_at']} 步失败，已按承诺停在这里：{result['error']}")


def main():
    """主函数：CLI交互循环，接收输入、调用process和rest"""
    # 打印体现算力平权理念的欢迎语（文案走语言包，任务13.1）
    print("=" * 50)
    print(f"  {t('cli.welcome.title')}")
    print(f"  {t('cli.welcome.engine')}")
    print("=" * 50)
    
    # V1.3 新增：异常处理 — 配置文件缺失或格式错误
    try:
        agent = YuanHengAgent()  # 创建元衡Agent实例
    except FileNotFoundError as e:
        print(t("cli.error.cfg_missing", msg=e))
        return
    except (ValueError, KeyError) as e:
        print(t("cli.error.cfg_invalid", msg=e))
        return
    # 任务15：执行器注册表——boss 层分派的"手脚"都登记在这里
    hub = WorkerHub()
    
    print(t("cli.status.model", model=agent.model))
    print(t("cli.status.models", count=len(agent.config.models)))
    
    # 会话级计划缓存：同一任务重复编排时跳过规划调用，省一次模型调用
    plan_cache = {}
    while True:  # 无限循环，持续接收用户输入
        user_input = input(t("cli.prompt.input")).strip()  # 读取用户输入并去除首尾空格
        
        if user_input.lower() in ("exit", "quit", "退出"):
            # 如果输入是退出命令，打印告别语并结束循环
            print(t("cli.bye"))
            break
        
        # === /help 命令 ===
        if user_input.lower() == "/help":
            print("\n" + "=" * 50)
            print(f"  {t('cli.help.title')}")
            print("=" * 50)
            print(t("cli.help.idea"))
            print(t("cli.help.innovation"))
            print(t("cli.help.usage_header"))
            # 逐行取词：新增命令只需在语言包补一条 key，不用再改这里
            for name in ("ask", "route", "models", "switch", "auto", "status",
                         "mode", "add", "import", "plan", "orchestrate",
                         "find", "index", "trace", "device", "guard",
                         "workers", "do", "lang", "help", "exit", "new"):
                print(t(f"cli.help.{name}"))
            print(t("cli.help.github"))
            print("=" * 50)
            continue

        # === /lang 命令（任务13.1 配套）：查看或切换界面语言 ===
        low_lang = user_input.lower()
        if low_lang == "/lang" or low_lang.startswith("/lang "):
            tr = get_translator()
            arg = user_input[5:].strip()
            if not arg:
                print(t("cli.lang.current", lang=tr.lang, available="/".join(tr.available())))
                continue
            if tr.set_lang(arg):
                print(t("cli.lang.switched", lang=tr.lang))
            else:
                print(t("cli.lang.notfound", lang=arg, available="/".join(tr.available())))
            continue
        
        # === /models 命令（V1.3 新增）===
        if user_input.lower() == "/models":
            print("\n可用模型列表：")
            for i, m in enumerate(agent.config.models, 1):
                icon = "云端" if m.get("type") == "cloud" else "本地"
                current = " ← 当前" if m["name"] == agent.model else ""
                print(f"  {i}. {m['name']} [{icon}] - {m.get('description', '无描述')}{current}")
                p = m.get("api_url", "未配置")
                print(f"地址：{p}")
            continue

        # === /pool 命令（2026-11-21 新增）：模型池三层漏斗预览 ===
        # /pool          → 不过滤，只看软指标排序
        # /pool local    → 第 1 层：只留本地模型（数据不出境）
        # /pool 8000     → 第 1+2 层：再加显存约束（实际可用 = 8000 × 0.8 = 6400MB）
        low_pool = user_input.lower()
        if low_pool == "/pool" or low_pool.startswith("/pool "):
            arg = user_input[5:].strip()
            need_local = False
            vram_mb = None
            if arg == "local":
                need_local = True
            elif arg.isdigit():
                vram_mb = int(arg)
            elif arg:
                print("用法：/pool（全部）｜ /pool local（只要本地）｜ /pool <显存MB>")
                continue
            rates = agent.get_fail_rates()
            ranked = agent.router.rank_models(
                need_local=need_local, vram_mb=vram_mb, fail_rates=rates
            )
            conds = []
            if need_local:
                conds.append("仅本地")
            if vram_mb is not None:
                conds.append(f"显存{vram_mb}MB（可用{vram_mb * 0.8:.0f}MB）")
            cond_text = "，".join(conds) if conds else "无约束"
            print(f"\n模型池漏斗结果（{cond_text}）：")
            if not ranked:
                print("  （空）三层过滤后无可用模型")
                continue
            for i, m in enumerate(ranked, 1):
                measured = m["name"] in rates
                p_fail = rates.get(m["name"], m.get("p_fail", 0))
                cost = m.get("cost_per_1k", 0)
                cur = m.get("cost_currency", "CNY")
                # 单价可能来自不同币种，入分前统一折成人民币（与 rank_models 同一口径）
                cost_cny = cost * agent.router.USD_TO_CNY if cur.upper() == "USD" else cost
                score = cost_cny * 100 + p_fail * 50
                footprint = m.get("footprint_mb", "未填")
                # 没到样本门槛时不能显示 0.00%，那会被误读成"实测零失败"
                fail_text = f"{p_fail:.2%}" if measured else "样本不足"
                print(f"  {i}. {m['name']} ｜ 分={score:.2f} ｜ 占用={footprint}MB "
                      f"｜ 失败率={fail_text} ｜ 单价={cost:g}/{cur}")
            continue

        # === /cost 命令（2026-11-22 新增）：整体费用整合 ===
        # 口径：每个模型按它自己在 models.json 里设置的单价 × 实际 token 累计，再统一折成人民币汇总
        if user_input.lower() == "/cost":
            summary = agent.get_cost_summary()
            print("\n费用整合（单价已统一折算为人民币）：")
            if not summary["models"]:
                print("  （还没有调用记录，先问一个问题）")
                continue
            for name, row in summary["models"].items():
                tokens = row["prompt_tokens"] + row["completion_tokens"]
                print(f"  {name}：调用{row['calls']}次 失败{row['fails']}次 "
                      f"token={tokens} 费用={row['cost_cny']:.6f}元")
            total = summary["total"]  # 别用 t：会和翻译函数 t() 撞名，导致整段作用域内 t 变成局部变量
            tokens = total["prompt_tokens"] + total["completion_tokens"]
            print(f"  合计：调用{total['calls']}次 失败{total['fails']}次 "
                  f"token={tokens} 费用={total['cost_cny']:.6f}元")
            continue

        # === /index 与 /find 命令（2026-12-05）：本地资源清单与检索 ===
        # 索引覆盖技能/插件/文档/代码；检索只看名称、描述、路径，不联网、不调模型
        low_find = user_input.lower()
        if low_find == "/index" or low_find == "/find" or low_find.startswith("/find "):
            import os
            from pathlib import Path
            from yuanheng.resource_index import ResourceIndex

            roots = ["yuanheng", "rules", "docs", "tools", "experiments",
                     "scripts", "tests", "corpus"]
            # 额外目录（如外部技能插件库）用环境变量追加，避免把绝对路径写死进仓库
            roots += [p for p in os.environ.get("YUANHENG_INDEX_ROOTS", "").split(os.pathsep)
                      if p.strip()]
            index_path = Path("data/resource_index.json")
            indexer = ResourceIndex(roots)

            if low_find == "/index":
                entries = indexer.scan()
                indexer.save(entries, index_path)
                counts = {}
                for entry in entries:
                    counts[entry["kind"]] = counts.get(entry["kind"], 0) + 1
                print(f"\n资源索引已刷新：{len(entries)} 条 → {index_path.as_posix()}")
                print(f"  分布：{counts}")
                continue

            entries = ResourceIndex.load(index_path)
            if not entries:  # 首次使用或缓存缺失：先扫一遍再检索
                entries = indexer.scan()
                indexer.save(entries, index_path)
            body = user_input[5:].strip()
            if not body:
                print(f"\n资源索引 {len(entries)} 条（缓存 {index_path.as_posix()}）")
                print("用法：/find <关键词>；新增文件后用 /index 刷新")
                continue
            hits = ResourceIndex.search(entries, body, limit=5)
            print(f"\n检索「{body}」命中 {len(hits)} 条：")
            if not hits:
                print("  （无匹配；可换关键词，或 /index 刷新后重试）")
            for entry in hits:
                print(f"  [{entry['kind']}] {entry['name']} ｜ {entry['description']}"
                      f" ｜ {entry['path']}")
            continue

        # === /route 命令（V2 任务1 新增）===
        if user_input.lower() == "/route":
            if agent.last_routing:
                print("\n最近一次路由结果：")
                for line in agent.last_routing["routing_log"]:
                    print(f"  {line}")
            else:
                print("\n  暂无路由记录，请先输入问题")
            continue

# === /new 命令（V2 任务6 新增）===
# 判断条件、清空动作、提示语、continue —— 四件套照 /route 的样子写
        if user_input.lower() == "/new":
            agent.flush_pending()  # A 方向（2026-11-09）：清空前把攒着的消息压成摘要，防无声丢失
            agent.history = []
            agent.summary = ""  # 连摘要一起清：/new = 新对话，旧摘要不许漏进来
            agent.pending_pool = []  # A 方向：待压缩池一起清（long_term.json 事实表跨会话保留）
            print("\n对话历史已清空，开始新对话")
            continue

        # === /history 命令（V2 任务12-A 新增）===
        # 四件套照 /new 的样子写：
        #   1) 判断 user_input.lower() == "/history"
        #   2) 打印当前保留条数 len(agent.history) 和上限 agent.max_messages
        #   3) for 循环逐条打印 role 和内容前 20 字（提示：m["content"][:20]）
        #   4) continue
        if user_input.lower() == "/history":
            print(f"\n当前保留条数：{len(agent.history)}，上限：{agent.max_messages}")
            for m in agent.history:
                print(f"  {m['role']}： {m['content'][:20]}...")
            continue
        
        # === /note 命令（任务11）：记一条经验到思考记录本 ===
        # 用法：/note <库> <内容>；库可选 habit / experience / error
        low_note = user_input.lower()
        if low_note == "/note" or low_note.startswith("/note "):
            from yuanheng.notebook import Notebook
            body = user_input[5:].strip()
            parts = body.split(" ", 1)
            if len(parts) < 2:
                print("\n用法：/note <库> <内容>，库可选 habit / experience / error")
                continue
            try:
                entry = Notebook().add(parts[0].lower(), parts[1])
                print(f"\n已记入 {parts[0].lower()} 库 #{entry['id']}：{entry['text']}")
            except ValueError as exc:
                print(f"\n记录失败：{exc}")
            continue

        # === /insight 命令（任务11）：查看思考记录本 ===
        # 用法：/insight [库] [关键词]；不带库名看三库条数
        if low_note == "/insight" or low_note.startswith("/insight "):
            from yuanheng.notebook import Notebook
            nb = Notebook()
            body = user_input[8:].strip()
            if not body:
                print(f"\n三库条数：{nb.stats()}")
                continue
            parts = body.split(" ", 1)
            kind = parts[0].lower()
            kw = parts[1] if len(parts) > 1 else ""
            try:
                rows = nb.query(kind, kw)
            except ValueError as exc:
                print(f"\n{exc}")
                continue
            print(f"\n{kind} 库匹配 {len(rows)} 条（最多显示最近 10 条）：")
            for r in rows[-10:]:
                print(f"  #{r['id']} {r['ts'][:10]} {r['text']}")
            continue

        # === /workers 命令（任务15 新增）：查看执行器注册表 ===
        if user_input.lower() == "/workers":
            print("\n执行器注册表（boss 层的手脚）：")
            for name, w in hub.workers.items():
                print(f"  {name} [{w['type']}/{w['risk']}] - {w['description']}")
            print(f"  {hub.status_line()}")
            continue

        # === /do 命令（任务15 新增）：分派 → 收回 ===
        # 用法：/do <执行器名> <任务文本>；native 只读工具自动放行，subprocess 类受熔断闸门管
        low_cmd = user_input.lower()
        if low_cmd == "/do" or low_cmd.startswith("/do "):
            body = user_input[3:].strip()  # 从原文切任务，避免把路径/内容强制小写
            if not body:
                print("用法：/do <执行器名> <任务文本>，例如 /do sys_info 或 /do echo_worker 你好")
                continue
            parts = body.split(" ", 1)
            worker_name = parts[0]
            args_text = parts[1] if len(parts) > 1 else ""
            print(f"\n分派给 {worker_name}...")
            ok, output = hub.dispatch(worker_name, args_text)
            mark = "已收回" if ok else "失败"
            print(f"{mark}：{output}")
            continue

        # === /trace 命令（2026-12-05）：倒查任务记忆账本 ===
        # /trace 看最近完成任务；/trace last 看最后一次；/trace <task_id> 看某任务逐步记录
        if low_cmd == "/trace" or low_cmd.startswith("/trace "):
            from yuanheng.task_memory import TaskMemory

            mem = TaskMemory()
            arg = user_input[6:].strip()
            if not arg:
                rows = mem.handoff(limit=5)
                print(f"\n最近完成任务 {len(rows)} 条 ｜ 未完成 {len(mem.pending())} 个")
                for row in rows:
                    print(f"  {row['task_id']} ｜ 错误{row['errors']} ｜ {row['summary'][:80]}")
                print("用法：/trace <task_id>；/trace last 看最后一次")
                continue
            tid = arg
            if arg == "last":
                rows = mem.handoff(limit=1)
                tid = rows[0]["task_id"] if rows else ""
            items = mem.load(tid) if tid else []
            if not items:
                print(f"\n没有任务记录：{tid or '（空）'}；先跑一次 /orchestrate")
                continue
            print(f"\n任务 {tid} 共 {len(items)} 条记录：")
            for row in items:
                if row["kind"] == "summary":
                    print(f"  [summary] {row['steps']}步 错误{row['errors']} "
                          f"token {row['tokens_in']}/{row['tokens_out']} "
                          f"{row['seconds']}s ｜ {row['summary']}")
                else:
                    err = f" ｜ {row['error']}" if row["error"] else ""
                    print(f"  [{row['step_id']}] {row['action']}/{row['role']} "
                          f"{row['model_type']} {row['status']} {row['seconds']}s"
                          f"{' ｜ ' + row['branch'] if row['branch'] else ''}{err}")
            continue

        # === /device 命令（2026-12-05）：硬件探测 + 老设备调优参数 ===
        # /device 只看建议；/device apply 把线程/ctx/keep_alive 写进当前模型条目
        if low_cmd == "/device" or low_cmd.startswith("/device "):
            from yuanheng.device_profile import detect, recommend

            profile = detect()
            info = agent.config.get_model_info(agent.model) or {}
            rec = recommend(profile, info.get("footprint_mb", 0))
            print("\n设备档位建议：")
            print(f"  CPU {profile['cpu_count']} 核 ｜ 内存 {profile['ram_total_mb']}MB"
                  f"（可用 {profile['ram_available_mb']}MB）")
            print(f"  建议：线程={rec['num_thread']} ctx={rec['num_ctx']} "
                  f"keep_alive={rec['keep_alive']} 模型档位={rec['model_tier']}")
            if rec["fits"] is False:
                print("  注意：当前模型常驻超过总内存 60%，建议换更小规格")
            if user_input.lower().strip().endswith("apply"):
                ok, msg = agent.config.update_model(agent.model, {
                    "options": {**(info.get("options") or {}),
                                "num_thread": rec["num_thread"],
                                "num_ctx": rec["num_ctx"]},
                    "keep_alive": rec["keep_alive"]})
                print(f"  {msg}")
            else:
                print("  用法：/device apply 写入当前模型（可手工回改 models.json）")
            continue

        # === /guard 命令（2026-12-06）：查看或切换网关失败策略 ===
        # /guard 看当前档位；/guard strict|balanced|open 切换（本次进程生效）
        if low_cmd == "/guard" or low_cmd.startswith("/guard "):
            from yuanheng.guard_policy import MODES, mode, on_guard_error, set_mode

            arg = user_input[6:].strip().lower()
            if not arg:
                print("\n网关失败策略：")
                print(f"  当前：{mode()} → 动作 {on_guard_error()}")
                print("  strict=拒绝（高危）｜ balanced=只准本地（默认）｜ open=放行（低风险）")
                print("  用法：/guard strict|balanced|open（本次进程生效；重启回环境变量值）")
                continue
            if not set_mode(arg):
                print(f"未知策略：{arg}；可选：{'/'.join(MODES)}")
                continue
            print(f"网关失败策略已切换：{arg} → 动作 {on_guard_error()}")
            continue
        if user_input.lower().startswith("/switch "):
            model_name = user_input[8:].strip()
            if not model_name:
                print("用法：/switch <模型名>")
                continue
            success, msg = agent.switch_model(model_name)
            if success:
                agent.update_api_url()
            print(f"\n{msg}")
            # 任务13 修复：手动切换即锁定——提示 Hermes 自动路由已关
            if success and not agent.auto_route:
                print("自动路由已关闭（Hermes 不再覆盖你的选择）；输入 /auto 重新开启")
            continue

        # === /auto 命令（任务13 修复配套）：开关 Hermes 自动路由 ===
        if user_input.lower() == "/auto":
            new_state = agent.set_auto_route(not agent.auto_route)
            state_text = "已开启（每条消息由 Hermes 智能选模型）" if new_state else "已关闭（沿用当前模型）"
            print(f"\nHermes 自动路由{state_text}")
            continue

        # === /status 命令（H-M1 C 方向配套，2026-11-09）：一屏看全设备与记忆状态 ===
        if user_input.lower() == "/status":
            s = agent.get_status()
            print("\n元衡状态快照：")
            print(f"  当前模型: {s['model']} ｜ 自动路由: {'开' if s['auto_route'] else '关'}")
            print(f"  设备档位: {s['device_mode']}（/mode 切换）")
            print(f"  内存驻留模型: {', '.join(s['loaded_models']) if s['loaded_models'] else '无'}")
            print(f"  对话历史: {s['history_len']} 条 ｜ 会话摘要: {s['summary_len']} 字")
            print(f"  待压缩池: {s['pending_pool_len']} 条 / {s['pending_pool_chars']} 字")
            print(f"  长期事实表: {s['facts_count']} 条（long_term.json，跨会话保留）")
            rel = s.get("last_release")
            if rel:
                ok, system, detail = rel
                print(f"  上次内存归还: {'成功' if ok else '未执行'} ｜ {system} ｜ {detail}")
            else:
                print("  上次内存归还: 尚未卸载过模型")
            continue

        # === /mode 命令（H-M1 C 方向配套，2026-11-09）：切换设备档位 ===
        # 标准 = 未加载本地模型打 6 折；省资源 = 打 4 折（老设备更不愿意换载）
        low_mode = user_input.lower()
        if low_mode == "/mode" or low_mode.startswith("/mode "):
            arg = user_input[5:].strip()
            if not arg:
                print(f"用法：/mode <档位>，可选：{'/'.join(agent.device_penalties)}（当前：{agent.device_mode}）")
                continue
            ok = agent.set_device_mode(arg)
            if ok:
                print(f"\n设备档位已切换：{agent.device_mode}（未加载本地模型 ×{agent.device_penalties[arg]}）")
            else:
                print(f"档位 '{arg}' 不存在，可选：{'/'.join(agent.device_penalties)}")
            continue

        # === /add 命令（V2 任务3 新增）===
        if user_input.lower() == "/add":
            print("\n添加新模型（逐项输入，回车确认）：")
            name = input("  1. 模型名: ").strip()
            if not name:
                print("模型名不能为空，已取消")
                continue
            api_url = input("  2. API地址: ").strip()
            if not api_url:
                print("API地址不能为空，已取消")
                continue
            # 根据地址推断类型：https 开头视为云端，其余视为本地
            type_ = "cloud" if api_url.startswith("https://") else "local"
            api_key = ""
            if type_ == "cloud":
                raw_key = input("  3. API Key（支持 Bearer 前缀）: ").strip()
                # 兼容 "Bearer sk-xxx" 和 "sk-xxx" 两种输入格式
                api_key = raw_key[7:].strip() if raw_key.startswith("Bearer ") else raw_key
            description = input("  4. 擅长描述: ").strip() or "暂无描述"
            new_model = {"name": name, "api_url": api_url, "type": type_, "description": description}
            if api_key:
                new_model["api_key"] = api_key
            success, msg = agent.config.add_model(new_model)
            print(f"\n{msg}")
            continue

        # === /import 命令（2026-12-04）：从注册表导入国内模型 ===
        # 用法：/import 列清单 ｜ /import <键名> [<键名> ...]
        if low_note == "/import" or low_note.startswith("/import "):
            from farquest.models.registry import build_registry
            registry = build_registry()
            domestic = {k: v for k, v in registry.all().items()
                        if v.get("provider") in DOMESTIC_PROVIDERS}
            if low_note == "/import":
                print("\n可导入的国内模型（注册表）：")
                for key, info in domestic.items():
                    print(f"  {key} ｜ {info['name']} ｜ key 环境变量={info.get('auth_ref')}")
                print("用法：/import <键名> [<键名> ...]")
                continue
            picked = user_input[8:].split()
            unknown = [k for k in picked if k not in domestic]
            entries = [registry_model_entry(domestic[k]) for k in picked if k in domestic]
            if unknown:
                print(f"\n跳过未知或非国内键名：{', '.join(unknown)}")
            if not entries:
                continue
            added, skipped = agent.config.add_models(entries)
            print(f"\n已导入 {len(added)} 个：{', '.join(added) if added else '无'}")
            if skipped:
                print(f"已存在跳过：{', '.join(skipped)}")
            print("提示：调用前先设置对应 key 的环境变量（/models 可查看地址）")
            continue

        if not user_input:
            # 如果输入为空，跳过不请求模型
            continue

        # === /plan 命令：承诺式自规划（1 次规划 + 每步 1 次，执行中不改计划）===
        # 支持 `/plan 任务` 直接带任务，与 /orchestrate 的写法保持一致
        if low_cmd == "/plan" or low_cmd.startswith("/plan "):
            task = user_input[len("/plan"):].strip()
            if not task:
                task = input("请输入任务描述：").strip()
            if not task:
                print("任务不能为空，已取消")
                continue
            run_promise_plan(agent, task)
            continue

        # === /orchestrate 命令（2026-12-04）：第二功能——多模型编排 ===
        # 连接测试 → 规划 → 执行（模型步边收边显示）→ 小比例交叉验证 → 审议 → 仅不确定时才问用户
        low_orch = user_input.lower()
        if low_orch == "/orchestrate" or low_orch.startswith("/orchestrate "):
            from yuanheng.orchestrator import Orchestrator
            task = user_input[len("/orchestrate"):].strip()
            if not task:
                task = input("请输入任务描述：").strip()
            if not task:
                print("任务不能为空，已取消")
                continue
            from yuanheng.local_ops import run_local
            from yuanheng.task_memory import TaskMemory

            # 只有模型步开流式：规划/审议/复算保持静默，避免把内部 JSON 打给用户
            state = {"stream": False}

            def on_plan(rows, roles, plan, degraded):
                print("\n连接测试：")
                for row in rows:
                    mark = "可达" if row["reachable"] else "不可达"
                    auth = {True: "已配 key", False: "未配 key", None: "无需 key"}[row["auth_configured"]]
                    print(f"  {row['name']} [{row['type']}] {mark} ｜ {row['latency_ms']}ms "
                          f"｜ {auth} ｜ {row['detail']}")
                if roles:
                    print(f"\n分工：规划={roles['planner']} ｜ "
                          f"执行={roles['worker']} ｜ 审议={roles['reviewer']}")
                    if degraded:
                        print("  注意：只有一个模型可用，交叉验证退化为自检")
                print(f"计划：{len(plan.get('steps', []))} 步 ｜ 来源={plan.get('source')}")
                for step in plan.get("steps", []):
                    print(f"  [{step['step_id']}] {step['action']} ｜ {step['input']}")

            def on_step(step_id, action, model):
                if action == "local":
                    state["stream"] = False
                    return
                print(f"\n[{step_id}] {action}（{model}）：", end="", flush=True)
                state["stream"] = True

            def call(messages, model="auto"):
                if not state["stream"]:
                    return agent._chat_for_plan(messages, model)
                state["stream"] = False  # 只流式本次模型步；后续审议/复算回到静默
                parts = []
                try:
                    for piece in agent.chat_stream(messages, model):
                        print(piece, end="", flush=True)
                        parts.append(piece)
                except KeyboardInterrupt:
                    agent.cancel_current()
                    print("\n[已取消本次生成]")
                    return "".join(parts), "错误：生成已取消"
                if agent.last_stream_error:
                    return None, agent.last_stream_error
                return "".join(parts), None

            out = Orchestrator(agent.config.models, call,
                               guard=agent._guard_precheck,
                               crosscheck_ratio=0,  # 比例实验未证明收益，先不花额外调用
                               local_runner=run_local,
                               usage_getter=lambda: agent.last_usage,
                               plan_cache=plan_cache,
                               memory=TaskMemory(),
                               on_plan=on_plan, on_step=on_step).run(task)
            # 模型步答案已边收边显示；这里只补 local 值与失败步
            for row in out["results"]:
                if row["action"] == "local":
                    print(f"\n[{row['step_id']}] local：{row['answer']}")
                elif row["error"] is not None:
                    print(f"\n[{row['step_id']}] {row['action']}（{row['model']}）：失败：{row['error']}")
            print(f"\n合计模型调用 {out['calls']} 次 ｜ token {out.get('tokens_in', 0)} 进 / "
                  f"{out.get('tokens_out', 0)} 出 ｜ 墙钟 {out.get('seconds', 0)} 秒 ｜ "
                  f"交叉验证 {out['crosschecked']} 次 ｜ 不一致 {out['mismatches']} 处")
            print(("需要你确认：" if out["needs_user"] else "结论：") + out["reason"])
            continue

        # V2 任务1：Hermes 智能路由 — 先分析意图和复杂度，自动选择最优模型
        print("\n  Hermes 正在分析...")
        routing_result = agent.route(user_input)
        for line in routing_result["routing_log"]:
            print(f"  {line}")

        # === 复杂任务自动触发拆解（承诺式：先出计划，再按计划执行）===
        # 为什么先问再拆：拆解建议由 Hermes 判定，但执行权在用户（确认后才开始拆）
        if routing_result["complexity"] == "复杂":
            confirm = input("这个问题较复杂，要先拆解成步骤吗？(y/n) ").strip().lower()
            if confirm == "y":
                run_promise_plan(agent, user_input)
                continue
        
        # 流式调用：先给字，再收尾（2026-12-05）——首块到达即显示，老设备体感更好
        print("\nAI: ", end="", flush=True)
        streamed_length = 0
        try:
            for piece in agent.process_stream(user_input):
                print(piece, end="", flush=True)
                streamed_length += len(piece.split())
        except KeyboardInterrupt:
            # Ctrl+C：通知活动引擎关闭连接，回到主循环，本次回答不写历史
            agent.cancel_current()
            print("\n已取消本次生成")
            continue
        print()  # 流式结束换行
        # 动态休眠用收尾后的词数；取不到就退回流式累计
        length = getattr(agent, "last_response_length", 0) or streamed_length

        # 调用rest方法，传入回答长度用于动态休眠
        agent.rest(length)


# 模块入口：直接以 `python -m yuanheng.cli` 启动时执行主循环
if __name__ == "__main__":
    main()
