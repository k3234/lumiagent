"""YuanHengAgent 主类（yuanheng 包模块之一）

职责：组装 ModelConfig + HermesRouter，处理用户输入（调用模型、自检、动态休眠、卸载）
来源：2026-09-27 从 agent_core.py 拆分独立
"""

import json      # 导入JSON模块，用于构造和解析JSON数据
import re        # B方向：正则抽事实
import os        # B方向：损坏文件改名留档
import time      # 导入时间模块，用于sleep延时
import requests  # 导入HTTP请求库，用于调用Ollama API

from yuanheng.config import ModelConfig
from yuanheng.router import HermesRouter
from yuanheng.engines import build_engine
from yuanheng.prompts import clean_output, system_prompt

__version__ = "1.35.0"  # 2026-12-13：埋点改为调用后落盘，补 tokens_in/tokens_out（单条事件不拆）


def _fallback_state(exc):
    """网关不可用时的回落：返回 (数据分级, last_guard 记录)"""
    from yuanheng.guard_policy import on_guard_error
    action = on_guard_error()
    if action == "deny":
        return "deny", {"error": str(exc), "deny": True}
    if action == "secret":
        return "secret", {"error": str(exc), "data_class": "secret"}
    return None, {"error": str(exc)}


class YuanHengAgent:
    """YuanHengAgent类：为老旧设备而生的AI编程调度器"""
    
    def __init__(self):
        """初始化方法：从配置文件加载模型列表，初始化 Hermes 路由引擎"""
        # 2026-12-16：经验库——验收通过的问答复用在先，命中即跳过模型调用
        from yuanheng.experience import ExperienceStore

        self.experience = ExperienceStore()
        # V1.3 新增：加载模型配置
        self.config = ModelConfig("models.json")
        self.model = self.config.current_model
        self.update_api_url()
        # V2 任务1 新增：初始化 Hermes 智能路由引擎
        self.router = HermesRouter(self.config)
        # 记录最近一次路由结果，供 CLI 展示
        self.last_routing = None
        # V2 任务6 6.2：对话历史——问答在 process() 里逐条追加，初始为空
        self.history = []
        # 任务12-A：防爆闸宽度可调（12 条 = 6 轮问答，/history 命令可查看）
        self.max_messages = 12
        # 任务12-D：历史摘要——被防爆闸挤掉的对话压缩后存这里（不占防爆闸额度，/new 时清空）
        self.summary = ""
        # 任务12-B：信号词表——含词记 2 分；2026-11-09 扩词：设备端问题（mem-2，纳入 L0 规则词表）
        self.signal_words = ["记住", "我叫", "我是", "设备", "内存", "卡顿", "硬件"]
        # 任务13 修复（2026-11-08）：自动路由开关——手动 /switch 后关闭，防止 Hermes 每条消息
        # 重新打分把用户手动选的模型覆盖回 deepseek-chat；/auto 或网页设置面板可重新开启
        self.auto_route = True
        # 2026-12-13 用户定方向：路由策略——local_first 本地优先，只在超窗/失败时升云；
        # score_first 保留旧的纯分数行为（真实调用对比时可切回）
        self.routing_policy = os.environ.get("YUANHENG_ROUTING", "local_first").strip().lower()
        # H-M1 方向 A（2026-11-09）：批量压缩——淘汰消息先进待压缩池，攒够字符预算才调一次模型
        self.pending_pool = []          # 待压缩池：攒够再批量压缩，省摘要调用次数
        self.summarize_budget = 200     # 压缩预算（字符）：池子总字符超过它才触发一次批量摘要
        # H-M1 方向 B（2026-11-09）：抽取式事实表——零模型调用的长期记忆（/new 不清，跨会话留存）
        self.long_term_path = "long_term.json"
        self.facts = {}
        self._load_facts()
        # C 方向（2026-11-09）：设备档位——资源感知路由的惩罚力度档位
        # 标准：未加载模型 ×0.6；省资源：×0.4（更不愿意换载，优先已加载模型）
        self.device_mode = "标准"
        self.device_penalties = {"标准": 0.6, "省资源": 0.4}
        # 2026-11-21：p_fail 实测——失败率不能拍脑袋填，靠真实调用记录统计
        self.metrics_path = "metrics.json"
        self.metrics = {}
        # 承诺式自规划的验收尺子：进程内累计模型调用次数（规划 1 次 + 每步 1 次）
        self.call_count = 0
        self.last_usage = {}  # 最近一次调用的 token 用量（云端/本地字段名不同，统一成 prompt/completion）
        self._loaded_cache = {"at": 0.0, "names": []}  # /api/ps 的 5 秒 TTL 缓存
        # 2026-12-06：活动引擎引用与取消标记——供 cancel_current() 从外部打断流式生成
        self._active_engine = None
        self._cancel_requested = False
        self._load_metrics()

    def judge_importance(self, text):
        """任务12-B 分诊打分：含信号词的消息记 2 分（重要），否则 1 分（普通）

        Args:
            text: 用户输入的文本
        Returns:
            int: 2 = 重要，1 = 普通
        """
        for word in self.signal_words:
            if word in text:
                return 2
        return 1

    # ---------- B 方向：抽取式事实表（零模型调用） ----------

    def _load_facts(self):
        """启动时读 long_term.json（不存在则空表起步；损坏则备份后重来，不崩主流程）"""
        try:
            with open(self.long_term_path, "r", encoding="utf-8") as f:
                self.facts = json.load(f)
        except FileNotFoundError:
            self.facts = {}
        except (json.JSONDecodeError, OSError):
            # 文件损坏：改名留档，重新开始（不覆盖原始现场）
            try:
                os.replace(self.long_term_path, self.long_term_path + ".broken")
            except OSError:
                pass
            self.facts = {}

    def _save_facts(self):
        """事实表落盘（小文件整写即可；失败不阻塞对话主流程）"""
        try:
            with open(self.long_term_path, "w", encoding="utf-8") as f:
                json.dump(self.facts, f, ensure_ascii=False, indent=2)
        except OSError:
            pass

    def extract_facts(self, text):
        """B 方向核心：纯正则抽事实，零模型调用（对比生成式摘要每次都要花钱）

        三条规则（D1 起步版）：
          1. "我叫X" / "我是X"（X ≤ 12 字）→ 用户身份=X
          2. "记住：A是B" / "记住A是B" → A=B（显式记忆指令优先）
          3. "A是B"（A 2~6 字，限制长度防误抽长句）→ A=B
        Returns:
            list: 本次新抽到的事实 [(key, value), ...]
        """
        new_facts = []
        # 规则1：自我介绍
        m = re.search(r"我叫([\u4e00-\u9fff\w]{1,12})", text)
        if m:
            new_facts.append(("用户身份", m.group(1)))
        # 规则2：显式"记住 A 是 B"
        for a, b in re.findall(r"记住[:：]?([\u4e00-\u9fff\w]{2,8})是([\u4e00-\u9fff\w，,。 ]{1,30})", text):
            new_facts.append((a.strip(), b.strip(" 。,")))
        # 规则3：一般陈述句（排除已是"记住"开头的那部分——findall 会重复，去重即可）
        for a, b in re.findall(r"([\u4e00-\u9fff\w]{2,6})是([\u4e00-\u9fff\w]{1,20})", text):
            new_facts.append((a, b))
        # 写入并返回新增项（覆盖式：同名 key 后值覆盖前值，最新事实优先）
        added = []
        for k, v in new_facts:
            if self.facts.get(k) != v:
                self.facts[k] = v
                added.append((k, v))
        if added:
            self._save_facts()
        return added

    # ---------- A 方向：批量压缩 ----------

    def flush_pending(self):
        """把待压缩池强制压成摘要（/new 前调用，避免攒着的消息无声丢失）"""
        if not self.pending_pool:
            return
        lost = list(self.pending_pool)
        self.pending_pool = []
        if self.summary:
            lost.insert(0, {"role": "system", "content": f"旧摘要：{self.summary}"})
        new_summary = self.summarize_lost(lost)
        if new_summary:
            self.summary = new_summary

    # ---------- C 方向：资源感知路由 ----------

    def get_loaded_runtime(self):
        """Runtime view of loaded models: name, context window and VRAM per instance.

        `/api/ps` reports the window the running instance really uses, which differs from
        the metadata window in `/api/show`; the router and the status panel both need it.
        """
        now = time.time()
        if now - self._loaded_cache.get("at", 0.0) < 5 and "detail" in self._loaded_cache:
            return self._loaded_cache["detail"]
        detail = []
        try:
            resp = requests.get(self.base_url.rstrip("/") + "/api/ps", timeout=3)
            if resp.status_code == 200:
                for model in resp.json().get("models", []):
                    name = (model.get("name") or "").lower()
                    if not name:
                        continue
                    detail.append({
                        "name": name,
                        "context_length": model.get("context_length"),
                        "size_vram_mb": round((model.get("size_vram") or 0) / 1048576),
                    })
        except Exception:
            detail = []
        self._loaded_cache = {
            "at": now,
            "names": [item["name"] for item in detail],
            "detail": detail,
        }
        return detail

    def get_loaded_models(self):
        """C 方向核心：查 Ollama /api/ps 拿"当前在内存里"的本地模型

        2026-11-22：加 5 秒 TTL 缓存——原本每条消息都打一次 HTTP（实测约 15.6ms），
        而模型加载/卸载不可能在 5 秒内完成，缓存不会让结论失真
        2026-12-13：缓存同时存运行态明细，名字列表由明细派生，只打一次 HTTP

        Returns:
            list[str]: 已加载模型名列表（小写）；Ollama 没启动/查询失败 → 空表（按"都没加载"处理）
        """
        if "detail" in self._loaded_cache and time.time() - self._loaded_cache["at"] < 5:
            return self._loaded_cache["names"]
        return [item["name"] for item in self.get_loaded_runtime()]

    def set_device_mode(self, mode):
        """设备档位切换：标准 / 省资源（省资源 = 未加载模型惩罚更重，更不愿意换载）"""
        if mode not in self.device_penalties:
            return False
        self.device_mode = mode
        return True

    def get_status(self):
        """状态快照：供 CLI /status 与网页 /api/status 展示（"适当的状态进行体验"）"""
        return {
            "model": self.model,
            "auto_route": self.auto_route,
            "routing_policy": getattr(self, "routing_policy", "local_first"),
            "device_mode": self.device_mode,
            "history_len": len(self.history),
            "summary_len": len(self.summary),
            "pending_pool_len": len(self.pending_pool),
            "pending_pool_chars": sum(len(m.get("content", "")) for m in self.pending_pool),
            "facts_count": len(self.facts),
            "loaded_models": self.get_loaded_models(),
            "loaded_runtime": self.get_loaded_runtime(),
            "last_release": getattr(self, "last_release", None),
        }

    def summarize_lost(self, lost_messages):
        """任务12-D：把被防爆闸挤掉的消息交给模型压缩成一条摘要

        Args:
            lost_messages: 即将被裁掉的消息列表 [{"role":..., "content":...}]
        Returns:
            str 或 None：摘要文本；调用失败返回 None（退化为直接丢弃，不阻塞主流程）
        """
        # 把丢失的对话拼成一段文本，一行一条（列表推导式：对每条消息生成"角色：内容"）
        lines = [f"{m['role']}：{m['content']}" for m in lost_messages]
        dialog_text = "\n".join(lines)
        messages = [
            {"role": "system", "content": "把以下对话压缩成100字以内的摘要，保留关键事实和数字，只输出摘要本身。"},
            {"role": "user", "content": dialog_text}
        ]
        # A3：统一走 _call_chat（本地/云端自动分支）；失败返回 None 不阻塞主流程
        answer, err = self._call_chat(messages)
        return answer if err is None else None

    def trim_history(self):
        """任务12-C+D 一体化裁剪：衰减打分 → 低分者进摘要 → 防爆闸硬上限

        判据（roadmap 12-C）：约 18 轮前的旧话按分值自然淘汰，重要话留下
        判据（roadmap 12-D）：淘汰者压成摘要后，早期记忆仍可被模型引用
        H-M1 方向 A（2026-11-09 改）：淘汰者先进待压缩池，攒够 summarize_budget 才调一次模型——
        摘要调用从"每轮可能 1 次"降为"每攒够一批 1 次"（成本 ↓）；/new 时 flush 兜底防丢失
        """
        survivors = []  # 存活者：留下来的消息
        lost = []       # 被淘汰者：先进待压缩池
        total = len(self.history)
        for i, m in enumerate(self.history):
            # 消息年龄（单位：轮）：每 2 条 = 1 轮，i 越小越老
            rounds_old = (total - 1 - i) // 2
            # 衰减打分：重要度 × 0.9^轮龄，低于 0.3 出局
            score = m.get("importance", 1) * (0.9 ** rounds_old)
            if score < 0.3:
                lost.append(m)       # 衰减出局 → 进待压缩池
            else:
                survivors.append(m)  # 存活
        # 防爆闸硬上限：存活者仍超额时，从最老的开始挤（不分重要与否——硬上限就是硬上限）
        while len(survivors) > self.max_messages:
            lost.insert(0, survivors.pop(0))
        # A 方向改动：淘汰者不立即压缩，先进池；攒够预算才批量压一次
        if lost:
            self.pending_pool.extend(lost)
            pool_chars = sum(len(m.get("content", "")) for m in self.pending_pool)
            if pool_chars >= self.summarize_budget:
                # 攒够了：连旧摘要一起批量压（滚动式，摘要永远只有一条）
                batch = list(self.pending_pool)
                self.pending_pool = []
                if self.summary:
                    batch.insert(0, {"role": "system", "content": f"旧摘要：{self.summary}"})
                new_summary = self.summarize_lost(batch)
                if new_summary:
                    self.summary = new_summary
                else:
                    # 压缩失败：消息退回池子等下一轮（不无声丢失）
                    self.pending_pool = lost
        self.history = survivors

    def update_api_url(self):
        """根据当前模型更新 API 地址与协议（local/cloud × ollama/openai）

        api_style 决定协议，而不是 type：Rust/C++ 本地引擎（mistral.rs、llama.cpp server）
        暴露 OpenAI 兼容接口时，type 仍填 local，但 api_style 填 openai。
        """
        model_info = self.config.get_model_info(self.model)
        if model_info:
            self.api_type = model_info.get("type", "local")
            self.api_url = model_info["api_url"]
            self.api_style = model_info.get("api_style") or (
                "ollama" if self.api_type == "local" else "openai")
            if self.api_style == "openai":
                # OpenAI 兼容：api_url 本身就是完整的 chat/completions 地址
                self.chat_url = self.api_url
                self.base_url = self.api_url  # 占位：摘要压缩等旧逻辑引用 base_url
            else:
                # 本地 Ollama：从 generate 地址反推服务根，再拼聊天端点
                self.base_url = self.api_url.rsplit("/api/", 1)[0]
                self.chat_url = self.base_url + "/api/chat"
        else:
            # 模型不在配置中，直接报错而非静默回退到旧地址
            raise ValueError(f"模型 '{self.model}' 不在配置中，请检查 models.json 或执行 /models 查看可用模型")

    # ---------- p_fail 实测：失败计数器 ----------

    def _load_metrics(self):
        """读 metrics.json（结构 {"模型名": {"calls": 次数, "fails": 失败次数}}）；不存在或损坏就当空表"""
        try:
            with open(self.metrics_path, "r", encoding="utf-8") as f:
                self.metrics = json.load(f)
        except (FileNotFoundError, json.JSONDecodeError, OSError):
            self.metrics = {}

    def _save_metrics(self):
        """落盘（失败不阻塞对话主流程）"""
        try:
            with open(self.metrics_path, "w", encoding="utf-8") as f:
                json.dump(self.metrics, f, ensure_ascii=False, indent=2)
        except OSError:
            pass

    def _record_call(self, model_name, ok):
        """记一次调用：次数、失败数、token 用量，以及按该模型单价折成人民币的累计费用"""
        row = self.metrics.setdefault(model_name, {})
        row.setdefault("calls", 0)
        row.setdefault("fails", 0)
        row.setdefault("prompt_tokens", 0)
        row.setdefault("completion_tokens", 0)
        row.setdefault("cost_cny", 0.0)
        row["calls"] += 1
        if not ok:
            row["fails"] += 1
        else:
            prompt_tokens = self.last_usage.get("prompt", 0)
            completion_tokens = self.last_usage.get("completion", 0)
            row["prompt_tokens"] += prompt_tokens
            row["completion_tokens"] += completion_tokens
            row["cost_cny"] += self._cost_cny(model_name, prompt_tokens + completion_tokens)
        self._save_metrics()

    def _cost_cny(self, model_name, tokens):
        """把 token 数按该模型单价折算成人民币；单价缺失或为 0 就是 0（免费/未知）"""
        info = self.config.get_model_info(model_name) or {}
        price = info.get("cost_per_1k", 0) or 0
        if str(info.get("cost_currency", "CNY")).upper() == "USD":
            price *= self.router.USD_TO_CNY
        return price * tokens / 1000

    def get_cost_summary(self):
        """整体费用整合：逐模型的调用/失败/token/费用，外加一行合计

        Returns:
            {"models": {模型名: {...}}, "total": {...}}
        """
        keys = ("calls", "fails", "prompt_tokens", "completion_tokens", "cost_cny")
        total = {k: 0 for k in keys}
        detail = {}
        for name, row in self.metrics.items():
            item = {k: row.get(k, 0) for k in keys}
            detail[name] = item
            for k in keys:
                total[k] += item[k]
        return {"models": detail, "total": total}

    def get_fail_rates(self):
        """实测失败率 {模型名: fails/calls}

        样本门槛 3 次：1 次失败就报 100% 会把漏斗带偏，宁可先不参与打分
        """
        rates = {}
        for name, row in self.metrics.items():
            calls = row.get("calls", 0)
            if calls >= 3:
                rates[name] = row.get("fails", 0) / calls
        return rates

    def _call_chat(self, messages):
        """统一模型调用入口（2026-11-21）：先走原始调用，再记一次成败用于 p_fail 实测"""
        self.call_count += 1
        answer, err = self._call_chat_raw(messages)
        self._record_call(self.model, err is None)
        return answer, err

    def _chat_for_plan(self, messages, model="auto"):
        """计划执行专用调用：指定模型时临时切换后恢复，不污染用户当前选择

        走 _call_chat 而不是 _call_chat_raw，调用次数与失败率照常入账。
        """
        info = None if model in ("auto", "", None) else self.config.get_model_info(model)
        if info is None:
            return self._call_chat(messages)
        saved = (self.model, self.api_type, self.api_style, self.api_url,
                 self.chat_url, self.base_url)
        self.model = info["name"]
        try:
            self.update_api_url()
            return self._call_chat(messages)
        finally:
            (self.model, self.api_type, self.api_style, self.api_url,
             self.chat_url, self.base_url) = saved

    def _reachable_default_model(self, max_age=60):
        """挑一个"够得着"的默认模型：当前模型可达就用它，否则优先可达云端

        探测有 60 秒缓存，避免每条命令都打网络；全不可达时退回当前模型（保持旧行为）。
        """
        now = time.time()
        cached = getattr(self, "_reach_cache", None)
        if cached and now - cached[0] < max_age:
            names = cached[1]
        else:
            try:
                from yuanheng.model_probe import ReachabilityCache
                rows = ReachabilityCache(ttl=max_age).probe(self.config.models)
                names = ReachabilityCache.usable(rows)
            except Exception:
                names = []
            self._reach_cache = (now, names)
        if not names or self.model in names:
            return self.model
        infos = [m for m in self.config.models if m["name"] in names]
        cloud = [m for m in infos if m.get("type") == "cloud"]
        return (cloud or infos)[0]["name"]

    def plan_task(self, task, memory=None):
        """承诺式第一步：过网关后只调一次模型产出计划（不执行）

        规划模型先按可达性挑（当前模型连不上时自动换可达云端），不额外花 token。
        memory 给了就注入最近任务摘要，与 /orchestrate 共用同一账本口径。
        """
        self._guard_precheck(task, task_type="plan")
        from yuanheng.local_ops import describe_ops
        from yuanheng.planner import TaskPlanner
        from yuanheng.task_memory import handoff_block
        model = self._reachable_default_model()
        return TaskPlanner(
            lambda messages, _model: self._chat_for_plan(messages, model)
        ).plan(task, [m["name"] for m in self.config.models], describe_ops(),
               handoff_block(memory, task))

    def execute_plan(self, plan, on_step=None, on_chunk=None):
        """承诺式第二步：按计划逐步执行，每步恰好一次调用；每步前过网关埋点

        plan 里的 model="auto" 统一映射到"可达默认模型"，避免默认模型宕机时整轮失败。
        on_step 给界面打步头；on_chunk 非空时改走流式，边收边把增量交给界面。

        Returns:
            planner.execute 的结果 + agent_calls（本次实际消耗的模型调用数）
        """
        from yuanheng.local_ops import run_local
        from yuanheng.planner import TaskPlanner
        fallback = self._reachable_default_model()

        def call(messages, model="auto"):
            if model in ("auto", "", None):
                model = fallback
            if on_chunk is None:
                return self._chat_for_plan(messages, model)
            parts = []
            for piece in self.chat_stream(messages, model):
                on_chunk(piece)
                parts.append(piece)
            if self.last_stream_error:
                return None, self.last_stream_error
            return "".join(parts), None

        before = self.call_count
        result = TaskPlanner(call).execute(
            plan,
            pre_step=lambda step: self._guard_precheck(step["input"], task_type="plan_step"),
            local_runner=run_local,
            on_step=on_step,
        )
        result["agent_calls"] = self.call_count - before
        return result

    def _call_chat_raw(self, messages):
        """统一模型调用入口：只依赖 Engine 契约，协议细节交给 yuanheng.engines

        Args:
            messages: [{"role":..., "content":...}] 消息组
        Returns:
            (answer_text 或 None, error_msg 或 None)——LBYL 风格，不抛异常崩主流程
        """
        self.last_usage = {}  # 每次调用先清零，避免失败时沿用上一次的用量
        info = self.config.get_model_info(self.model) or {}
        style = getattr(self, "api_style", "ollama")
        api_key = ""
        if style == "openai":
            api_key = self.config.resolve_api_key(info)
            if not api_key and self.api_type == "cloud":
                env_name = info.get("api_key_env", "API_KEY")
                return None, f"错误：云端模型 '{self.model}' 需要 API key，请先设置环境变量 {env_name}"
        engine = build_engine(style, self.model, self.chat_url,
                              options=info.get("options"),
                              keep_alive=info.get("keep_alive"),
                              api_key=api_key,
                              timeout=info.get("timeout") or 60)
        # 保存活动引擎引用，供 cancel_current() 从外部打断；结束在 finally 释放连接
        self._active_engine = engine
        try:
            result = engine.generate(messages)
        finally:
            self._active_engine = None
            engine.close()
        self.last_engine_result = result
        if result.error:
            return None, result.error
        self.last_usage = {"prompt": result.tokens_in, "completion": result.tokens_out}
        return result.text, None

    def cancel_current(self):
        """请求取消当前正在进行的生成：通知活动引擎关闭连接，流式循环尽快返回已收内容

        只能打断流式调用（一次性调用阻塞在 requests.post 里，没有可关闭的响应）。
        Returns:
            bool: True 表示确有活动引擎并被通知；False 表示当前没有生成在跑
        """
        self._cancel_requested = True
        engine = self._active_engine
        if engine is None:
            return False
        try:
            return bool(engine.cancel())
        except Exception:
            return False

    def _may_think(self):
        """判断当前模型是否会先输出思考流（R1 / QwQ / 配置 thinking=true）

        只影响界面是否先给“思考中”提示，不改变答案内容；
        配置读不到时按不思考处理，避免误标。
        """
        try:
            info = self.config.get_model_info(self.model) or {}
        except Exception:
            info = {}
        if info.get("thinking"):
            return True
        name = (self.model or "").lower()
        return any(key in name for key in ("r1", "qwq", "reason", "think"))

    def _call_chat_stream(self, messages):
        """流式调用：逐段 yield 文本；结束后读 last_usage / last_engine_result

        错误不抛异常：读 last_stream_error（None 表示正常结束），
        这样调用方可以先显示已到达的内容，再决定是否回退。
        """
        self.last_usage = {}
        self.last_stream_error = None
        self.thinking_seen = False
        self.call_count += 1  # 流式调用同样计入承诺式预算
        info = self.config.get_model_info(self.model) or {}
        style = getattr(self, "api_style", "ollama")
        api_key = ""
        if style == "openai":
            api_key = self.config.resolve_api_key(info)
            if not api_key and self.api_type == "cloud":
                env_name = info.get("api_key_env", "API_KEY")
                self.last_stream_error = (
                    f"错误：云端模型 '{self.model}' 需要 API key，请先设置环境变量 {env_name}")
                self._record_call(self.model, False)
                return
        engine = build_engine(style, self.model, self.chat_url,
                              options=info.get("options"),
                              keep_alive=info.get("keep_alive"),
                              api_key=api_key,
                              timeout=info.get("timeout") or 60)
        # 活动引擎引用 + 取消标记复位：取消只作用于本次流式，不跨调用残留
        self._active_engine = engine
        self._cancel_requested = False
        try:
            for chunk in engine.generate_stream(messages):
                if getattr(chunk, "thinking", ""):
                    self.thinking_seen = True
                if chunk.delta:
                    yield chunk.delta
                if chunk.result is not None:
                    self.last_engine_result = chunk.result
                    if chunk.result.error:
                        self.last_stream_error = chunk.result.error
                    else:
                        self.last_usage = {"prompt": chunk.result.tokens_in,
                                           "completion": chunk.result.tokens_out}
        finally:
            self._active_engine = None
            engine.close()
        if self._cancel_requested:
            return  # 用户取消：不计成败，免得把取消算进 p_fail 实测
        self._record_call(self.model, self.last_stream_error is None)
    
    def chat_stream(self, messages, model="auto"):
        """按指定模型流式调用：临时切换后恢复，不污染用户当前选择

        结束后 last_stream_error / last_usage 照常可用；model=auto 用当前模型。
        """
        info = None if model in ("auto", "", None) else self.config.get_model_info(model)
        if info is None:
            yield from self._call_chat_stream(messages)
            return
        saved = (self.model, self.api_type, self.api_style, self.api_url,
                 self.chat_url, self.base_url)
        self.model = info["name"]
        try:
            self.update_api_url()
            yield from self._call_chat_stream(messages)
        finally:
            (self.model, self.api_type, self.api_style, self.api_url,
             self.chat_url, self.base_url) = saved

    def _retry_with_fallback(self, messages):
        """2026-11-21：主模型调用失败后的备选重试——只给一次机会，且不锁定自动路由

        为什么不用 switch_model：那个方法会把 auto_route 置 False（那是给用户手动 /switch 的语义），
        这里只是故障兜底，路由开关必须原样保留。

        Returns:
            (answer, model_name) 或 (None, None)：后者表示无可用备选，或备选也失败
        """
        routing = self.last_routing or {}
        fallback = routing.get("fallback_model")
        if not fallback or fallback == self.model:
            return None, None
        primary = self.model
        success, _msg = self.config.switch_model(fallback)
        if not success:
            return None, None
        self.model = self.config.current_model
        self.update_api_url()
        answer, err = self._call_chat(messages)
        if err is not None:
            # 备选也失败：切回原模型，别把会话停在失效模型上
            if self.config.switch_model(primary)[0]:
                self.model = self.config.current_model
                self.update_api_url()
            return None, None
        return answer, self.model

    def switch_model(self, model_name):
        """切换模型（V1.3 新增；任务13 修复：手动切换成功即锁定，关闭自动路由）"""
        success, msg = self.config.switch_model(model_name)
        if success:
            self.model = self.config.current_model
            self.update_api_url()
            self.auto_route = False  # 用户明确选了模型 → Hermes 不再每条消息重新覆盖
        return success, msg

    def set_auto_route(self, on):
        """任务13 修复：开关 Hermes 自动路由（网页设置面板 /api/auto 调用）"""
        self.auto_route = bool(on)
        return self.auto_route
    
    def self_check(self, response: str) -> str:
        """
        回答自检函数（V1.2 新增）
        - 纯规则匹配，不调用模型，零成本
        - 检测空回答、Python2残留语法、术语矛盾等
        - 返回：原始回答 + 可选的自检提示
        """
        warnings = []  # 存储检测到的警告信息

        # 规则1：空回答/过短回答检测 — 去除空白后长度小于5视为异常
        # 注意：用字符长度而非 split() 词数，因为中文句子没有空格分词
        if len(response.strip()) < 5:
            warnings.append("回答为空或过短，模型可能未正确响应")

        # 规则2：Python2 残留语法 — print 缺少括号
        # 检测 "print " 后面不紧跟 "(" 的情况（如 "print hello"）
        if "print " in response and "print (" not in response:
            warnings.append("检测到Python2残留语法（print缺少括号）")

        # 规则3：Python 创建方式常见错误 — 用()创建列表
        if "用()创建列表" in response or "列表用()创建" in response:
            warnings.append("检测到常见错误：Python列表应使用[]创建，不是()")

        # 规则4：术语矛盾检测 — 列表可变性前后矛盾
        if "列表可变" in response and "列表不可变" in response:
            warnings.append("关于列表可变性的表述前后矛盾")

        # 拼接警告信息
        if warnings:
            warning_text = "\n\n自检提示：检测到以下可能问题：\n"
            for i, w in enumerate(warnings, 1):
                warning_text += f"  {i}. {w}\n"
            return response + warning_text
        return response  # 无问题直接返回原始回答

    def is_local_model(self, name):
        """True when the configured model runs on the local/lan host, not in the cloud."""
        info = self.config.get_model_info(name) or {}
        return info.get("type", "local") != "cloud"

    def local_window_tokens(self, name):
        """Runtime context window of a local model; falls back to 4096 when /api/ps has no entry."""
        for item in self.get_loaded_runtime():
            loaded = item.get("name", "")
            if loaded and (name.lower() in loaded or loaded in name.lower()):
                if item.get("context_length"):
                    return int(item["context_length"])
        return 4096

    @staticmethod
    def estimate_tokens(text):
        """Conservative token estimate: one per CJK char plus one per four other chars."""
        cjk = sum(1 for ch in text if "\u4e00" <= ch <= "\u9fff")
        other = len(text) - cjk
        return max(cjk + other // 4, 1)

    def route(self, user_input):
        """
        执行 Hermes 智能路由，返回路由结果并更新当前模型
        若推荐模型不可用，自动切换至备选模型（回退机制）
        C 方向（2026-11-09）：资源感知重排——最终分 S = S_task × R_device，
        本地模型不在内存里就按设备档位打折，老设备尽量不换载
        """
        result = self.router.route(user_input)
        self.last_routing = result

        recommended = result["recommended_model"]
        fallback = result["fallback_model"]

        # C 方向核心：拿"当前驻留内存"的本地模型清单，对每个候选乘 R_device 后重排
        loaded = self.get_loaded_models()
        penalty = self.device_penalties[self.device_mode]
        rescored = []
        for name, score in result.get("all_candidates", []):
            info = self.config.get_model_info(name) or {}
            if info.get("type", "local") == "cloud":
                r = 1.0  # 云端推理不在本机内存，无换载成本
            else:
                # 名称匹配用"前缀包含"：Ollama 返回 "qwen2.5:7b"，配置里可能写全名或带标签
                r = 1.0 if any(name.lower() in lm or lm in name.lower() for lm in loaded) else penalty
            rescored.append((name, score * r))
        if rescored:
            rescored.sort(key=lambda x: x[1], reverse=True)
            recommended = rescored[0][0]
            fallback = rescored[1][0] if len(rescored) > 1 else rescored[0][0]
            result["recommended_model"] = recommended
            result["fallback_model"] = fallback
            result["resource_rescored"] = True
            result["loaded_models"] = loaded
            result["routing_log"].append(
                f"资源感知重排：已加载={loaded or '无'}，档位={self.device_mode}（未加载本地模型 ×{penalty}）"
            )

        # 2026-12-13：本地优先策略——云只在超窗或本地不可用时才排第一
        if self.routing_policy == "local_first" and rescored:
            local = [(name, score) for name, score in rescored if self.is_local_model(name)]
            if local:
                best_local = max(local, key=lambda item: item[1])[0]
                window = self.local_window_tokens(best_local)
                estimate = self.estimate_tokens(user_input)
                if estimate > int(window * 0.8):
                    result["routing_log"].append(
                        f"超窗升云：估计 {estimate} token > 本地窗口 {window}×0.8"
                    )
                else:
                    cloud = [name for name, _ in rescored if not self.is_local_model(name)]
                    recommended = best_local
                    fallback = cloud[0] if cloud else max(local, key=lambda item: item[1])[0]
                    result["recommended_model"] = recommended
                    result["fallback_model"] = fallback
                    result["local_first"] = True
                    result["routing_log"].append(
                        f"本地优先：{best_local}（窗口 {window}，估计 {estimate} token），云端仅作回退"
                    )

        # 如果推荐模型与当前不同，尝试切换
        if recommended and recommended != self.model:
            success, msg = self.switch_model(recommended)
            if not success:
                # 推荐模型切换失败，尝试备选模型
                if fallback and fallback != self.model:
                    self.switch_model(fallback)
                    result["fallback_used"] = True
                    result["routing_log"].append(f"回退机制：推荐模型不可用，已切换至备选模型 '{fallback}'")
                    print(f"  Hermes: 推荐模型 '{recommended}' 不可用，自动回退至 '{fallback}'")
                else:
                    result["routing_log"].append("回退机制：无可用备选模型")

        return result

    def _alloc_kwargs(self, text, task_type="chat"):
        """条件激活决策点：只在 shadow 模式下返回要落盘的字段，不改路由。

        YUANHENG_ALLOC=off（默认）→ 什么都不做，事件流与今天完全一致；
        YUANHENG_ALLOC=shadow → 判定后把 activated_by / activation_mode 写进事件流，
        用真实流量测激活率 a（P0 复核口径）。live 留给 P1，本版本不提供。
        """
        mode = os.environ.get("YUANHENG_ALLOC", "off").strip().lower()
        if mode != "shadow" or task_type != "chat":
            return {}
        try:
            from yuanheng.allocator import decide
            d = decide(text, task_type=task_type)
        except Exception:
            return {}  # 判定失败不影响对话，也不写入半条口径
        return {"activated_by": d.rule_id if d.activated else "",
                "activation_mode": "shadow"}

    def process(self, user_input):
        """处理用户输入：统一走 _call_chat 调用模型（本地/云端自动分支），返回回答和长度"""
        # F 线埋点：对话前过网关；事件等模型返回后补 token 再落盘
        if self._guard_precheck(user_input, record=False,
                                **self._alloc_kwargs(user_input)) == "deny":
            self._flush_guard()
            return "网关不可用，严格模式已拒绝本次对话。", 0
        store = getattr(self, "experience", None)
        cached = store.lookup(user_input, model=self.model) if store is not None else None
        if cached is not None:
            self.history.append({"role": "user", "content": user_input, "importance": 0})
            self.history.append({"role": "assistant", "content": cached["answer"], "importance": 0})
            self._flush_guard()
            return cached["answer"], len(cached["answer"])
        messages = self._build_messages(user_input)
        # A3：统一调用入口（内部按 api_type 分支 + LBYL 错误处理）
        answer_raw, call_err = self._call_chat(messages)
        if call_err is not None:
            # 2026-11-21：主模型调用失败（402 余额不足 / 429 限流 / 连接失败）→ 自动回退一次
            # 证据：2026-11-21 终端实测 deepseek-chat 返回 402，用户只看到报错、完全没有兜底
            primary = self.model
            fb_answer, fb_model = self._retry_with_fallback(messages)
            if fb_answer is None:
                # 没有备选，或备选也失败：返回原始错误，不写历史
                self._flush_guard()
                return call_err, 0
            answer_raw = (
                f"主模型 '{primary}' 调用失败，已自动回退到 '{fb_model}'。\n"
                f"（原因：{call_err}）\n\n{fb_answer}"
            )
        answer = self._finalize(user_input, answer_raw)
        self._flush_guard()
        return answer

    def _build_messages(self, user_input):
        """组装本次请求的消息：历史 + 摘要 + 事实表 + 无记忆声明"""
        messages = self.history + [{"role": "user", "content": user_input}]
        # 任务12-D：有历史摘要时插在最前面（不占防爆闸额度；history 为空也能靠它记住旧对话）
        if self.summary:
            messages.insert(0, {"role": "system", "content": f"【此前对话摘要】{self.summary}"})
        # B 方向（2026-11-09）：长期事实表注入——零模型调用攒下的关键事实直接给模型看（不占防爆闸）
        if self.facts:
            fact_lines = [f"{k} = {v}" for k, v in list(self.facts.items())[:20]]  # 最多 20 条防爆闸式上限
            messages.insert(0, {"role": "system", "content": "【长期记忆（事实表）】\n" + "\n".join(fact_lines)})
        if self.history == []:
            messages.insert(0, {"role": "system", "content": "你没有与该用户的对话记忆。若用户询问之前对话中的信息，请如实回答不知道，禁止编造。"})
        # 内核级系统提示词：一条短约束，保证输出简短准确；环境变量可整体替换
        base = system_prompt()
        if base:
            messages.insert(0, {"role": "system", "content": base})
        return messages

    def _finalize(self, user_input, answer_raw):
        """落历史 + 抽事实 + 裁剪 + 自检；一次性与流式共用"""
        answer_raw = clean_output(answer_raw)
        imp = self.judge_importance(user_input)
        # B 方向：本条消息抽事实（纯正则零成本；抽到了顺手提示用户记忆已更新）
        added = self.extract_facts(user_input)
        if added:
            answer_raw += "\n\n已记入长期记忆：" + "；".join(f"{k}={v}" for k, v in added)
        self.history.append({"role": "user", "content": user_input, "importance": imp})
        self.history.append({"role": "assistant", "content": answer_raw, "importance": imp})
        # 一体化裁剪（任务12-C+D）：衰减打分 → 低分者进摘要 → 防爆闸硬上限
        self.trim_history()
        # V1.2 新增：回答自检
        answer = self.self_check(answer_raw)
        # 2026-12-16：验收通过的回答写入经验库，供下次同题复用（跳过模型调用）
        if answer_raw.strip():
            store = getattr(self, "experience", None)
            if store is not None:
                store.record(user_input, answer, True, model=self.model)
        # 估算回答长度（词数），用于动态休眠
        self.last_response_length = len(answer.split())
        return answer, self.last_response_length

    def process_stream(self, user_input):
        """流式处理：逐段 yield 文本；结束后历史/自检照常落盘

        与 process 的唯一差别是“先给字，再收尾”。中途失败时：
        已到达的内容保留，错误与回退结果追加在后面显示。
        """
        self._guard_precheck(user_input, record=False, **self._alloc_kwargs(user_input))
        self.last_response_length = 0  # 失败时不能沿用上一轮长度去决定休眠
        if self.last_guard.get("deny"):
            self._flush_guard()
            yield "网关不可用，严格模式已拒绝本次对话。"
            return
        messages = self._build_messages(user_input)
        parts = []
        # 推理类模型会先思考再答：先给一句可读提示，避免界面长时间空白（思考内容不进答案）
        if self._may_think():
            yield "（思考中…）\n"
        for delta in self._call_chat_stream(messages):
            parts.append(delta)
            yield delta
        if getattr(self, "_cancel_requested", False):
            # 用户取消：不触发回退、不写历史、不记成功，只给一句收尾提示
            self._flush_guard()
            yield "\n[已取消本次生成]"
            return
        answer_raw = "".join(parts)
        if self.last_stream_error:
            primary = self.model
            fb_answer, fb_model = self._retry_with_fallback(messages)
            if fb_answer is None:
                notice = f"\n[{self.last_stream_error}]"
                self._flush_guard()
                yield notice
                return
            notice = (f"\n[主模型 '{primary}' 调用失败，已回退到 '{fb_model}'；"
                      f"原因：{self.last_stream_error}]\n")
            yield notice
            answer_raw = notice + fb_answer
        self._finalize(user_input, answer_raw)
        self._flush_guard()

    def _guard_precheck(self, user_input, task_type="chat",
                        activated_by="", activation_mode="", record=True):
        """F 线埋点：对话前先过网关；record=True 当场落盘，False 留到调用后补 token。

        网关不可用（缺依赖/抛错）时静默跳过——埋点不能成为可用性的单点故障。
        返回路由用的数据分级 secret/internal/public；跳过时返回 None。
        activated_by / activation_mode 由条件激活决策点给出，只在 shadow 模式下非空。
        record=False 时由调用方在模型返回后调 _flush_guard()，把同一条事件补齐
        tokens_in/tokens_out 再写：一条请求只留一条事件，不拆成两条。
        """
        try:
            from farquest.guard.pipeline import build_pipeline
        except Exception as exc:
            dc, self.last_guard = _fallback_state(exc)
            return dc
        try:
            pipe = getattr(self, "_guard_pipeline", None)
            if pipe is None:
                pipe = build_pipeline()
                self._guard_pipeline = pipe
            t0 = time.time()
            res = pipe.check(user_input)
            latency_ms = (time.time() - t0) * 1000
            from yuanheng.guard_bridge import data_class_for
            dc = data_class_for(res.decision.name,
                                getattr(self, "declared_data_class", "public"))
            self.last_guard = {
                "verdict": res.decision.name,
                "data_class": dc,
                "blocked_at": res.blocked_at.name if res.blocked_at else None,
            }
        except Exception as exc:
            dc, self.last_guard = _fallback_state(exc)
            return dc
        if record:
            self._write_guard_event(res, latency_ms, dc, task_type,
                                    activated_by, activation_mode)
        else:
            self._pending_guard = (res, latency_ms, dc, task_type,
                                   activated_by, activation_mode)
        return dc

    def _write_guard_event(self, res, latency_ms, dc, task_type,
                           activated_by, activation_mode,
                           tokens_in=0, tokens_out=0):
        """写一条事件；任何落盘失败都吞掉，埋点不能成为对话的单点故障。"""
        try:
            from farquest.fevents import log_event
            log_event(res, mode=getattr(self, "guard_mode", "basic"),
                      task_type=task_type, latency_ms=round(latency_ms, 2),
                      source="real", data_class=dc,
                      model=getattr(self, "model", ""),
                      tokens_in=tokens_in, tokens_out=tokens_out,
                      activated_by=activated_by, activation_mode=activation_mode)
        except Exception:
            pass

    def _flush_guard(self):
        """把 record=False 暂存的事件补上本次 token 后落盘；没有暂存就什么都不做。"""
        pending = getattr(self, "_pending_guard", None)
        if not pending:
            return
        self._pending_guard = None
        usage = getattr(self, "last_usage", {}) or {}
        self._write_guard_event(*pending,
                                tokens_in=int(usage.get("prompt", 0) or 0),
                                tokens_out=int(usage.get("completion", 0) or 0))

    def _guard_fallback(self, exc):
        """网关不可用：strict→拒绝，balanced→按 secret 只准本地，open→放行"""
        dc, self.last_guard = _fallback_state(exc)
        return dc

    def unload_model(self):
        """卸载模型：释放内存，让老旧设备喘息（云端与外部引擎不在本机内存，直接跳过）"""
        if self.api_type == "cloud" or getattr(self, "api_style", "ollama") != "ollama":
            return
        try:
            # 调用Ollama API卸载模型（keep_alive=0 表示回答后立即从内存卸载，但保留模型文件）
            unload_payload = {"model": self.model, "keep_alive": 0}
            requests.post(self.api_url, json=unload_payload, timeout=5)
        except Exception:
            # 卸载失败不影响主流程（可能是模型已自动卸载）
            pass
        # 再把本进程自己的堆/工作集尽量还给系统（三平台各有原生调用，失败不阻断）
        try:
            from yuanheng.memrelease import release

            self.last_release = release()
        except Exception:
            self.last_release = (False, "", "内存归还模块不可用")
    
    def rest(self, response_length):
        """回答后处置：温启动窗口（保留）或释放内存（卸载）+ 动态休息"""
        from yuanheng.device_profile import detect, retention_plan

        try:
            available = int(detect().get("ram_available_mb") or 0)
        except Exception:
            available = 0
        first_ms = getattr(getattr(self, "last_engine_result", None),
                           "first_token_ms", 0) or 0
        try:
            footprint = int((self.config.get_model_info(self.model) or {})
                            .get("footprint_mb", 0) or 0)
        except Exception:
            footprint = 0
        plan = retention_plan(response_length, available, footprint, first_ms)
        print(f"\n{plan['reason']}，休息 {plan['sleep_s']} 秒...")
        if plan["action"] == "unload":
            self.unload_model()  # 从内存卸载模型，保留文件
        time.sleep(plan["sleep_s"])
        if plan["action"] == "unload":
            print("模型已卸载，内存已释放 — 你的设备辛苦了")
        else:
            print("模型保留在内存，下一句可热启动")

    def execute_steps(self, steps, rest_mode):
        """逐步执行计划步骤（V2 5.3 新增：用户确认完整版）

        引擎层方法：不关心调用方是 CLI 还是未来的桌面端，
        谁拿到步骤清单，谁就能驱动执行。

        Args:
            steps: plan() 返回的步骤清单 [{"step_id": 1, "description": "..."}]
            rest_mode: 休眠模式 — "per_step" 每步休眠 / "unified" 跑完统一休眠

        Returns:
            list: 每步执行结果 [{"step_id":..., "answer":..., "length":...}]
        """
        results = []
        for i, step in enumerate(steps, 1):
            step_id = step.get("step_id", "未知")
            desc = step.get("description", "未知")
            print(f"[{i}/{len(steps)}] 正在执行第 {step_id} 步：{desc}")
            answer, length = self.process(desc)
            print(f"回答：{answer}，长度：{length}")
            result = {"step_id": step_id, "answer": answer, "length": length}
            results.append(result)
            if rest_mode == "per_step":
                self.rest(length)
        if rest_mode == "unified":
            # 统一休眠：整轮总回答量求和，换算成 rest() 认识的工作量刻度
            total_length = sum(r["length"] for r in results)
            self.rest(total_length)
        return results
