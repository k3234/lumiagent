"""yuanheng/orchestrator.py — 第二功能：多模型编排

第一功能（单一模型执行）不变：process() / plan_task() + execute_plan()。
第二功能在本模块，加三件事：

1. 准入：先做连接测试，只让「可达 + 已配 key」的模型进候选
2. 分工：planner 出计划 → worker 逐步执行 → reviewer 审议；本地模型优先当 worker
3. 不确定就回抛：步骤失败 / 交叉验证不一致 / 审议不确认，才向用户提问

调用预算（硬上限 max_calls，默认 12）：
  规划 1 + 每步 1 + 交叉验证 ≤ quota + 审议 1~2
  超上限立即停并交用户，不偷偷续跑。

性价比方向：crosscheck_ratio 越小越省；quota 只抽查 code 步，不搞全量双跑。
"""

from __future__ import annotations

import ast
import json
import re
import time

from yuanheng.guard_policy import on_guard_error
from yuanheng.model_probe import ReachabilityCache
from yuanheng.model_pool import DATA_CAP
from yuanheng.planner import TaskPlanner
from yuanheng.task_memory import task_id as memory_task_id

__version__ = "0.11.0"  # 2026-12-06：完成摘要承载任务与产物，供 handoff 真正续做


_CODE_HINT = re.compile(r"写|实现|函数|代码|脚本|程序|python|def\s|class\s|bug|修复", re.I)


def _normalize(text):
    """交叉验证比对口径：抽代码块 → 去注释 → 去空行 → 折叠空白 → 小写

    只挡"明显分叉"，不做语义等价判断；去注释是为了避免两份实现只因注释不同就误报。
    """
    text = text or ""
    blocks = re.findall(r"```(?:[A-Za-z0-9_+-]*)\n([\s\S]*?)```", text)
    if blocks:
        text = "\n".join(blocks)
    lines = []
    for line in text.splitlines():
        line = re.sub(r"#.*$", "", line)
        if line.strip():
            lines.append(line.strip())
    return re.sub(r"\s+", " ", " ".join(lines)).lower()


def _syntax_check(answer):
    """本地语法检查：只解析、不执行产物中的 Python 代码块

    返回 (通过?, 错误描述)。非 Python 代码块跳过——语言不确定时宁可放过，
    也不把 Markdown 片段误判成语法错误；所有 Python 代码块都为空也算无效。
    """
    blocks = 0
    non_empty = 0
    for lang, code in re.findall(r"```([A-Za-z0-9_+-]*)\n([\s\S]*?)```", answer or ""):
        if lang.lower() not in ("", "py", "python"):
            continue
        blocks += 1
        try:
            tree = ast.parse(code)
        except SyntaxError as exc:
            return False, f"第 {exc.lineno} 行：{exc.msg}"
        if tree.body:
            non_empty += 1
    if blocks and not non_empty:
        return False, "代码块为空"
    return True, ""


class Orchestrator:
    """多模型编排器：连接测试 → 规划 → 执行 → 抽查 → 审议 → 用户"""

    def __init__(self, models, call, probe=None, crosscheck_ratio=0.3, max_calls=12,
                 guard=None, local_runner=None, usage_getter=None, plan_cache=None,
                 memory=None, on_plan=None, on_step=None):
        """
        Args:
            models: models.json 的模型字典列表
            call: (messages, model) -> (answer, err)
            probe: () -> 可达性行列表；None 时用内置 ReachabilityCache
            crosscheck_ratio: 抽查比例（只对 code 步生效，0 = 关闭双跑）
            max_calls: 模型调用硬上限
            guard: (text, task_type) -> Any；元衡用它逐步过网关埋点，抛错不阻断
            memory: TaskMemory 实例；None 时不记账
            on_plan: (rows, roles, plan, degraded) -> None；计划就绪后、执行前回调（供界面显示）
            on_step: (step_id, action, model) -> None；每步执行前回调（供界面打头并开流式）
        """
        self.models = list(models)
        self.call = call
        self.crosscheck_ratio = max(0.0, float(crosscheck_ratio))
        self.max_calls = max(1, int(max_calls))
        self.guard = guard
        self.local_runner = local_runner
        self.usage_getter = usage_getter
        self.plan_cache = plan_cache  # dict 时复用计划：比例实验固定计划，只变一个变量
        self.memory = memory
        self.on_plan = on_plan
        self.on_step = on_step
        self._task_id = ""
        self._cache = ReachabilityCache()
        self._probe = probe
        self.data_class = None  # 由网关判定回填：secret 时只准本地模型参与

    def _notify(self, hook, *args):
        """界面回调失败只影响显示，不阻断编排"""
        if hook is None:
            return
        try:
            hook(*args)
        except Exception:
            pass

    def _gate(self, text, task_type):
        """过网关并返回数据分级；失败按 guard_policy 分层处理，不再静默放行

        strict → "deny"（拒绝本次编排）；balanced → "secret"（只准本地）；
        open → None（保持旧的放行行为）。
        """
        action = on_guard_error()
        fallback = "deny" if action == "deny" else ("secret" if action == "secret" else None)
        if self.guard is None:
            # 未配置网关不算“故障”：只有 strict 要求必须有网关
            return "deny" if action == "deny" else None
        try:
            return self.guard(text, task_type)
        except Exception:
            return fallback

    # ---------- 准入与分工 ----------

    def _allowed(self, infos):
        """按数据分级过滤模型：secret→只本地；internal→本地+云端；public→不限"""
        if self.data_class == "deny":
            return []
        if self.data_class not in DATA_CAP:
            return list(infos)
        cap = DATA_CAP[self.data_class]
        kept = []
        for m in infos:
            rank = 0 if m.get("type") != "cloud" else 1
            if rank <= cap:
                kept.append(m)
        return kept

    def _rows(self):
        rows = self._probe() if self._probe else self._cache.probe(self.models)
        allowed = {m["name"] for m in self._allowed(self.models)}
        return [r for r in rows if r["name"] in allowed]

    def _roles(self, names):
        infos = [m for m in self._allowed(self.models) if m["name"] in names]
        cloud = [m for m in infos if m.get("type") == "cloud"]
        local = [m for m in infos if m.get("type") != "cloud"]
        planner = (cloud or infos)[0]  # 规划优先给云端大模型
        worker = (local or cloud or infos)[0]  # 执行优先本地（省钱、数据不出机）
        reviewer = next((m for m in infos if m["name"] != worker["name"]), planner)
        return planner, worker, reviewer

    # ---------- 单次模型调用的事务 ----------

    def _ask_review(self, task, context, reviewer_name):
        """让审议模型判「能否交付」；解析失败按不确认处理（fail-closed）"""
        messages = [
            {"role": "system", "content": (
                "你是审议员。只输出 JSON："
                '{"confirmed": true 或 false, "reason": "一句话"}。'
                "confirmed=true 表示当前结果可交付、无需再问用户。"
            )},
            {"role": "user", "content": f"总任务：{task}\n待审议：{context}"},
        ]
        answer, err = self._invoke(messages, reviewer_name)
        if err is not None:
            return False, f"审议调用失败：{err}"
        try:
            raw = re.search(r"\{[\s\S]*\}", answer or "").group()
            data = json.loads(raw)
            return bool(data.get("confirmed")), str(data.get("reason", ""))[:200]
        except Exception:
            return False, "审议结果无法解析"

    def _review_mismatch(self, task, context, reviewer_name):
        """交叉验证不一致时的一次审议：先判功能等价，再判能否交付（仍只花 1 次调用）"""
        messages = [
            {"role": "system", "content": (
                "你是结果审议员。A、B 是同一任务的两次产出。"
                "先判断两者功能是否等价（不看风格、变量名、注释）；"
                "若不等价，再判断当前结果能否直接交付。只输出 JSON："
                '{"equivalent": true 或 false, "confirmed": true 或 false, '
                '"reason": "一句话"}。equivalent=true 时 confirmed 必须为 true。'
            )},
            {"role": "user", "content": f"总任务：{task}\n{context}"},
        ]
        answer, err = self._invoke(messages, reviewer_name)
        if err is not None:
            return False, False, f"审议调用失败：{err}"
        try:
            data = json.loads(re.search(r"\{[\s\S]*\}", answer or "").group())
            return (bool(data.get("equivalent")), bool(data.get("confirmed")),
                    str(data.get("reason", ""))[:200])
        except Exception:
            return False, False, "审议结果无法解析"

    def _spend(self, model_name, elapsed):
        """按模型记账：调用次数 / token / 秒；供后续性价比统计（不在这里算价格）"""
        usage = {}
        if self.usage_getter is not None:
            try:
                usage = self.usage_getter() or {}
            except Exception:
                usage = {}  # 统计失败不影响主流程
        tin = int(usage.get("prompt", 0) or 0)
        tout = int(usage.get("completion", 0) or 0)
        self._tokens[0] += tin
        self._tokens[1] += tout
        row = self._model_usage.setdefault(
            model_name, {"calls": 0, "tokens_in": 0, "tokens_out": 0, "seconds": 0.0})
        row["calls"] += 1
        row["tokens_in"] += tin
        row["tokens_out"] += tout
        row["seconds"] = round(row["seconds"] + elapsed, 3)

    def _invoke(self, messages, model_name):
        """统一模型调用入口：先计时，再按模型记账"""
        started = time.perf_counter()
        answer, err = self.call(messages, model_name)
        self._spend(model_name, time.perf_counter() - started)
        return answer, err

    # ---------- 任务记忆 ----------

    def _model_type(self, name):
        for model in self.models:
            if model.get("name") == name:
                return model.get("type", "cloud")
        return "cloud"

    def _mem(self, step_id, action, role, model_name, status="ok", error=None,
             before=None, elapsed=0.0, branch=None, input_digest="", output_digest=""):
        """记一步账；记忆写失败只影响观测，不阻断编排"""
        if self.memory is None:
            return
        try:
            tokens_in = self._tokens[0] - (before[0] if before else self._tokens[0])
            tokens_out = self._tokens[1] - (before[1] if before else self._tokens[1])
            self.memory.record(
                self._task_id, step_id, action, role,
                "local" if role == "local" else self._model_type(model_name),
                status=status, error=error, tokens_in=tokens_in, tokens_out=tokens_out,
                seconds=elapsed, input_digest=input_digest, output_digest=output_digest,
                branch=branch)
        except Exception:
            pass

    def _handoff_block(self, task):
        """最近完成任务摘要 → 规划上下文（与单模型 /plan 共用同一实现）"""
        from yuanheng.task_memory import handoff_block

        return handoff_block(self.memory, task)

    @staticmethod
    def _build_summary(task, results, reason):
        """完成摘要：任务名 + 结论 + 前两条产物摘要（不调模型，零成本）

        只写“计划按承诺执行完毕”没有续做价值；这里把可续做的信息带上。
        """
        outputs = []
        for row in results:
            text = row.get("answer")
            if not text:
                continue
            snippet = " ".join(str(text).split())[:80]
            if snippet:
                outputs.append(snippet)
        head = f"任务：{' '.join(str(task).split())[:60]}"
        body = f"结果：{reason}"
        if outputs:
            body += "；产物：" + " / ".join(outputs[:2])
        return f"{head}；{body}"[:300]

    # ---------- 主流程 ----------

    def run(self, task):
        started = time.perf_counter()
        self._tokens = [0, 0]  # [输入, 输出]
        self._model_usage = {}  # 分模型：calls / tokens_in / tokens_out / seconds
        self._task_id = memory_task_id(task)

        self.data_class = self._gate(task, "orchestrate")
        if self.data_class == "deny":
            return {
                "needs_user": True,
                "reason": "网关不可用，严格模式已拒绝本次编排",
                "reachability": [], "roles": {}, "plan": None, "degraded": True,
                "results": [], "calls": 0, "crosschecked": 0, "mismatches": 0,
                "local_steps": 0, "tokens_in": 0, "tokens_out": 0,
                "seconds": round(time.perf_counter() - started, 2),
                "equivalent_diffs": 0, "model_usage": {},
            }
        rows = self._rows()
        names = ReachabilityCache.usable(rows)
        if not names:
            if self.memory is not None:
                try:
                    self.memory.finish(self._task_id, "没有可达且已配置 key 的模型")
                except Exception:
                    pass
            return {
                "needs_user": True,
                "reason": "没有可达且已配置 key 的模型",
                "reachability": rows, "roles": {}, "plan": None, "degraded": True,
                "results": [], "calls": 0, "crosschecked": 0, "mismatches": 0,
                "local_steps": 0, "tokens_in": 0, "tokens_out": 0,
                "seconds": round(time.perf_counter() - started, 2),
                "equivalent_diffs": 0, "model_usage": {},
            }

        planner, worker, reviewer = self._roles(names)
        roles = {"planner": planner["name"], "worker": worker["name"],
                 "reviewer": reviewer["name"]}
        degraded = len(names) < 2  # 只有一个模型可用时，交叉验证退化为自检
        calls = 0
        results = []
        context = []
        crosschecked = 0
        mismatches = 0
        equivalent_diffs = 0

        def snapshot(extra):
            base = {"reachability": rows, "roles": roles, "plan": plan,
                    "results": results, "calls": calls, "degraded": degraded,
                    "crosschecked": crosschecked, "mismatches": mismatches,
                    "local_steps": sum(1 for r in results if r["action"] == "local"),
                    "tokens_in": self._tokens[0], "tokens_out": self._tokens[1],
                    "seconds": round(time.perf_counter() - started, 2),
                    "equivalent_diffs": equivalent_diffs,
                    "model_usage": self._model_usage}
            base.update(extra)
            return base

        def done(extra):
            """所有出口统一走这里：完成才写摘要；未完成的留给 pending / handoff 跳过"""
            payload = snapshot(extra)
            if self.memory is not None and not payload.get("needs_user"):
                try:
                    self.memory.finish(self._task_id,
                                       self._build_summary(task, results, payload["reason"]))
                except Exception:
                    pass
            return payload

        # 1) 规划：1 次调用，走承诺式契约（带上本地可代劳的动作清单）
        #    给了 plan_cache 时同一任务复用计划：比例实验里计划固定，只变 crosscheck_ratio
        history_block = self._handoff_block(task)
        cache_key = (task, planner["name"], history_block)
        plan_started = time.perf_counter()
        plan_before = list(self._tokens)
        cached = self.plan_cache.get(cache_key) if self.plan_cache is not None else None
        if cached and cached.get("steps") and not cached.get("error"):
            plan = dict(cached)
            plan["source"] = "cache"
        else:
            from yuanheng.local_ops import describe_ops
            plan = TaskPlanner(
                lambda messages, _model: self._invoke(messages, planner["name"])
            ).plan(task, names, describe_ops(), history_block)
            calls += 1
            if self.plan_cache is not None and plan.get("steps") and not plan.get("error"):
                self.plan_cache[cache_key] = plan
        steps = plan.get("steps", [])
        self._mem(0, "plan", "planner", planner["name"],
                  status="error" if plan.get("error") else "ok", error=plan.get("error"),
                  before=plan_before, elapsed=time.perf_counter() - plan_started,
                  branch=plan.get("source", "model"), input_digest=task,
                  output_digest=",".join(step["action"] for step in steps))

        # 计划就绪：先让界面把连接测试/分工/计划显示出来，再开始执行
        self._notify(self.on_plan, rows, roles, plan, degraded)

        # 规划失败不是直接放弃：先让审议模型判可否按单步执行
        if plan.get("error"):
            if calls >= self.max_calls:
                return done({"needs_user": True,
                             "reason": f"规划失败且已达调用上限 {self.max_calls}，"
                                       f"未做审议：{plan['error']}"})
            ok, why = self._ask_review(
                task, f"规划失败：{plan['error']}。备选方案：按单步直接执行。", reviewer["name"])
            calls += 1
            if not ok:
                return done({"needs_user": True,
                                 "reason": f"规划失败且审议不通过：{why}"})

        # 只有一个模型时，复算等于自问自答：模型输出天然有随机性，必然误报分叉。
        # 降级模式直接关闭抽查（省调用，也避免把无意义差异升级成用户确认）。
        quota = 0
        if not degraded and self.crosscheck_ratio > 0:
            quota = int(len(steps) * self.crosscheck_ratio + 0.999)

        # 2) 执行：review 步交给 planner，其余交给 worker
        for step in steps:
            if calls >= self.max_calls:
                return done({"needs_user": True,
                                 "reason": f"达到调用上限 {self.max_calls}，停止并交用户决定"})
            step_class = self._gate(step["input"], "orchestrate_step")
            if step_class == "deny":
                return done({"needs_user": True,
                             "reason": "网关不可用，严格模式已停止执行"})

            # local 步：确定性代码直接做，0 次模型调用（省钱、数据不出机）
            if step["action"] == "local":
                self._notify(self.on_step, step["step_id"], "local", "local")
                local_started = time.perf_counter()
                try:
                    if self.local_runner is None:
                        raise ValueError("未配置本地执行器")
                    value = self.local_runner(step["input"])
                except Exception as exc:
                    self._mem(step["step_id"], "local", "local", "local", status="error",
                              error=str(exc), elapsed=time.perf_counter() - local_started,
                              branch="local", input_digest=step["input"])
                    return done({"needs_user": True,
                                     "reason": f"第{step['step_id']}步本地执行失败：{exc}"})
                self._mem(step["step_id"], "local", "local", "local",
                          elapsed=time.perf_counter() - local_started, branch="local",
                          input_digest=step["input"], output_digest=str(value))
                results.append({"step_id": step["step_id"], "action": "local",
                                "model": "local", "answer": value, "error": None})
                context.append(f"第{step['step_id']}步（local）：{str(value)[:500]}")
                continue

            model = planner["name"] if step["action"] == "review" else worker["name"]
            messages = [
                {"role": "system", "content": TaskPlanner._step_system(task, context)},
                {"role": "user", "content": step["input"]},
            ]
            step_started = time.perf_counter()
            step_before = list(self._tokens)
            self._notify(self.on_step, step["step_id"], step["action"], model)
            answer, err = self._invoke(messages, model)
            calls += 1
            self._mem(step["step_id"], step["action"],
                      "planner" if step["action"] == "review" else "worker", model,
                      status="error" if err is not None else "ok", error=err,
                      before=step_before, elapsed=time.perf_counter() - step_started,
                      branch="review" if step["action"] == "review" else "step",
                      input_digest=step["input"], output_digest=str(answer))
            if err is not None:
                results.append({"step_id": step["step_id"], "action": step["action"],
                                "model": model, "answer": None, "error": err})
                if calls >= self.max_calls:
                    return done({"needs_user": True,
                                 "reason": f"第{step['step_id']}步失败；已达调用上限 "
                                           f"{self.max_calls}，未做审议：{err}"})
                ok, why = self._ask_review(
                    task, f"第{step['step_id']}步调用失败：{err}；该步输入：{step['input']}",
                    reviewer["name"])
                calls += 1
                return done({"needs_user": not ok,
                                 "reason": f"第{step['step_id']}步失败；审议：{why}"})

            results.append({"step_id": step["step_id"], "action": step["action"],
                            "model": model, "answer": answer, "error": None})
            context.append(f"第{step['step_id']}步（{step['action']}）：{str(answer)[:500]}")

            # 3) 交叉验证：抽查"code 动作 / 产物含代码块 / 步骤说明像代码任务"的步
            #    （规划器常把写代码标成 answer；只看产物格式会随模型输出漂移而漏抽）
            is_code = (step["action"] == "code" or "```" in str(answer or "")
                       or bool(_CODE_HINT.search(str(step.get("input", "")))))

            # 先做本地语法检查：格式都没过就没必要再花调用交叉验证
            if is_code:
                syntax_ok, defect = _syntax_check(answer)
                if not syntax_ok:
                    return done({"needs_user": True,
                                     "reason": f"第{step['step_id']}步产物语法错误"
                                               f"（本地检查，0 次调用）：{defect}"})

            if is_code and crosschecked < quota and calls < self.max_calls:
                others = [n for n in names if n != model]
                if others:
                    second = others[0]
                    check_started = time.perf_counter()
                    check_before = list(self._tokens)
                    answer2, err2 = self._invoke(messages, second)
                    calls += 1
                    crosschecked += 1
                    self._mem(step["step_id"], step["action"], "reviewer", second,
                              status="error" if err2 is not None else "ok", error=err2,
                              before=check_before, elapsed=time.perf_counter() - check_started,
                              branch="crosscheck", input_digest=step["input"],
                              output_digest=str(answer2))
                    if err2 is not None or _normalize(answer2) != _normalize(answer):
                        mismatches += 1
                        if calls >= self.max_calls:
                            return done({"needs_user": True,
                                         "reason": f"第{step['step_id']}步交叉验证不一致，"
                                                   f"且已达调用上限 {self.max_calls}，未做审议"})
                        equivalent, ok, why = self._review_mismatch(
                            task,
                            (f"第{step['step_id']}步两个模型结果不一致。"
                             f"A({model})：{str(answer)[:300]}；B({second})：{str(answer2)[:300]}"),
                            reviewer["name"])
                        calls += 1
                        if equivalent:
                            equivalent_diffs += 1  # 文本不同但功能等价：不算失败
                        elif not ok:
                            return done({"needs_user": True,
                                             "reason": f"交叉验证不一致且审议不通过：{why}"})

        # 4) 全步完成：有自查不一致但审议放行，也要如实告诉用户
        reason = "计划按承诺执行完毕"
        if degraded:
            reason += "（单模型降级：已跳过交叉验证）"
        if equivalent_diffs:
            reason += f"（{equivalent_diffs} 处文本不同但判定功能等价）"
        if mismatches:
            reason += f"（{mismatches} 处交叉验证不一致，已由审议放行）"
        return done({"needs_user": False, "reason": reason})

    # ---------- 比例实验入口 ----------

    def sweep_ratio(self, task, ratios):
        """跑不同 crosscheck_ratio，记录调用数与是否需用户介入（供性价比实验）"""
        rows = []
        original = self.crosscheck_ratio
        try:
            for ratio in ratios:
                self.crosscheck_ratio = ratio
                out = self.run(task)
                rows.append({
                    "ratio": ratio,
                    "calls": out["calls"],
                    "crosschecked": out["crosschecked"],
                    "mismatches": out["mismatches"],
                    "needs_user": out["needs_user"],
                    "steps": len(out["plan"].get("steps", [])) if out["plan"] else 0,
                    "actions": ",".join(s["action"] for s in out["plan"].get("steps", []))
                    if out["plan"] else "",
                    "local_steps": out.get("local_steps", 0),
                    "reason": out["reason"],
                })
        finally:
            self.crosscheck_ratio = original
        return rows
