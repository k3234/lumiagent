"""yuanheng/planner.py — 承诺式自规划（promise-style self-planning）

契约：
  第一步只调用一次模型产出 JSON 计划；之后每步恰好调用一次模型，执行中不得改计划。
  调用上限 = 1 + 步数；execute() 返回实际调用次数，用来和"自由发挥"对比。

计划结构（Schema）：
  {
    "task": "用户的整句话任务",
    "steps": [
      {"step_id": 1, "action": "answer", "model": "auto", "input": "这一步要模型做什么"}
    ]
  }

字段：
  step_id  执行顺序，解析时按数组顺序重排，不信模型自己的编号
  action   answer（直接产出/生成代码）｜ code（编写或修改代码）｜ review（检查前面产物）
  model    "auto" = 沿用当前模型；也可写模型列表里的名字
  input    能独立交给模型执行的一句话

三层防御（沿用原口诀）：
  提示词是希望（build_prompt 声明格式）
  正则是保证（parse_plan 刮 JSON 并逐字段校验）
  默认值是兜底（default_plan 单步，不重试第二次调用）
"""

import json
import re

__version__ = "2.3.0"  # 2026-12-06：execute 新增 on_step 回调，支持逐步显示/流式

ACTIONS = ("answer", "code", "review", "local")
MAX_STEPS = 6          # 硬上限：防模型把计划写成流水账，也防调用数失控
CONTEXT_LIMIT = 500    # 单步产物进上下文的截断长度，避免后续步骤提示词膨胀


class TaskPlanner:
    """任务规划器：一次规划、按计划执行，调用次数可预算"""

    def __init__(self, call):
        """
        Args:
            call: 模型调用函数 (messages, model) -> (answer, err)
                  model 为 "auto" 时表示用调用方的当前模型
        """
        self.call = call

    # ---------- 规划 ----------

    def build_prompt(self, task, model_names=(), local_help="", history=""):
        """构造拆解提示词：只要求一份 JSON，计划输出后不再重规划

        history: 此前任务摘要（只续上下文，不得照抄或重复已完成的事）
        """
        names = "、".join(model_names) if model_names else "auto"
        history_block = ""
        if history:
            history_block = (
                "\n此前的任务摘要（仅供延续上下文，不要照抄，也不要重复已完成的事）：\n"
                f"{history}\n"
            )
        local_block = ""
        if local_help:
            local_block = (
                "\n可用的本地零模型操作（能代劳就必须用 local，不要浪费模型调用）：\n"
                f"{local_help}\n"
                "local 步的 input 写成 `操作名:参数`。\n"
            )
        return (
            f"请把任务拆解成不超过 {MAX_STEPS} 步，只输出一个 JSON 对象，不要输出解释。\n\n"
            f"任务：{task}\n"
            f"{history_block}"
            f"可用模型：{names}（填 auto 表示沿用当前模型）\n"
            "动作只能取：answer（直接回答或生成代码）、"
            "code（编写/修改代码）、review（检查前面产物）、"
            "local（交给本地确定性代码，不调模型）\n"
            f"{local_block}\n"
            "输出格式：\n"
            '{"task": "<原任务>", "steps": ['
            '{"step_id": 1, "action": "answer", "model": "auto", '
            '"input": "<这一步要模型做什么>"}]}\n\n'
            "要求：\n"
            "1. input 必须能单独交给模型执行，写清参数与要交付的东西\n"
            "2. 能一步做完就不要再拆，步数越少越好\n"
            "3. 计划一旦输出就按它执行，不会中途重规划，所以步骤要写全"
        )

    @staticmethod
    def _extract_json(text):
        """从模型回答里刮出第一个 JSON 对象（后面跟说明也截止在对象末尾）

        兼容小模型常见坏格式：action/model 的值漏引号（`"action": answer`）。
        """
        text = text or ""
        start = text.find("{")
        if start < 0:
            raise ValueError("回答里没有 JSON 对象")
        decoder = json.JSONDecoder()
        try:
            return decoder.raw_decode(text[start:])[0]
        except json.JSONDecodeError:
            repaired = re.sub(
                r'("(?:action|model)"\s*:\s*)([A-Za-z_][A-Za-z0-9_]*)(\s*[,}])',
                r'\1"\2"\3',
                text[start:],
            )
            return decoder.raw_decode(repaired)[0]

    def parse_plan(self, text, task):
        """把模型回答解析成合法计划；任何字段不合法都抛 ValueError 交给兜底"""
        data = self._extract_json(text)
        raw_steps = data.get("steps")
        if not isinstance(raw_steps, list) or not raw_steps:
            raise ValueError("steps 缺失或为空")

        steps = []
        for idx, raw in enumerate(raw_steps[:MAX_STEPS], 1):
            if not isinstance(raw, dict):
                raise ValueError(f"第 {idx} 步不是对象")
            step_input = str(raw.get("input", "")).strip()
            if not step_input:
                raise ValueError(f"第 {idx} 步缺少 input")
            action = str(raw.get("action", "answer")).strip().lower()
            if action not in ACTIONS:
                # 动作不认识就按"直接交活"处理，不让整份计划作废（仍只调一次规划）
                action = "answer"
            steps.append({
                "step_id": idx,
                "action": action,
                "model": str(raw.get("model") or "auto").strip(),
                "input": step_input,
            })
        return {
            "task": task,
            "steps": steps,
            "source": "model",
            "truncated": len(raw_steps) > MAX_STEPS,
        }

    @staticmethod
    def default_plan(task):
        """兜底计划：一步直接完成，形状与正常计划一致"""
        return {
            "task": task,
            "steps": [{"step_id": 1, "action": "answer", "model": "auto", "input": task}],
            "source": "default",
            "truncated": False,
        }

    def plan(self, task, model_names=(), local_help="", history=""):
        """只调用一次模型拿计划；失败退化为单步，不再调第二次（调用可预算）"""
        messages = [
            {"role": "system", "content": "你是任务规划器。只输出 JSON，不解释、不寒暄。"},
            {"role": "user", "content": self.build_prompt(task, model_names, local_help,
                                                          history)},
        ]
        answer, err = self.call(messages, "auto")
        if err is not None:
            plan = self.default_plan(task)
            plan["error"] = err
            return plan
        try:
            return self.parse_plan(answer, task)
        except (ValueError, json.JSONDecodeError) as exc:
            plan = self.default_plan(task)
            plan["error"] = f"计划解析失败：{exc}"
            return plan

    # ---------- 执行 ----------

    @staticmethod
    def _step_system(task, done):
        """单步系统提示：总任务 + 已完成产物摘要 + 执行纪律"""
        lines = [f"【总任务】{task}"]
        if done:
            lines.append("【已完成步骤】\n" + "\n".join(done))
        lines.append("【执行纪律】只完成当前这一步，不要重述计划，不要提前做后续步骤。")
        return "\n".join(lines)

    def execute(self, plan, call=None, pre_step=None, local_runner=None, on_step=None):
        """按承诺执行：local 步零调用，其余每步恰好一次模型调用；失败即停。

        Args:
            plan: plan() 的产物
            call: 覆盖构造时的调用函数（测试注入用），签名同 self.call
            pre_step: 每步调用前的钩子（元衡用它过网关埋点）；钩子抛错不阻断
            local_runner: 执行 local 步的函数（input -> 文本）；None 表示禁用本地步
            on_step: (step_id, action, model) -> None；每步执行前回调，供界面打头
        Returns:
            {"results": [...], "calls": 实际模型调用数,
             "stopped_at": 失败步号或 None, "error": 错误信息或 None}
        """
        fn = call or self.call
        task = plan.get("task", "")
        done = []
        results = []
        calls = 0
        for step in plan.get("steps", []):
            if on_step is not None:
                try:
                    on_step(step["step_id"], step.get("action", "answer"),
                            step.get("model", "auto"))
                except Exception:
                    pass  # 界面回调失败不阻断执行
            if pre_step is not None:
                try:
                    pre_step(step)
                except Exception:
                    pass  # 埋点/审查失败不得阻断执行

            if step.get("action") == "local":
                try:
                    if local_runner is None:
                        raise ValueError("未配置本地执行器")
                    value = local_runner(step["input"])
                except Exception as exc:
                    return {"results": results, "calls": calls,
                            "stopped_at": step["step_id"], "error": f"本地步骤失败：{exc}"}
                results.append({"step_id": step["step_id"], "action": "local",
                                "answer": value})
                done.append(f"第{step['step_id']}步（local）：{str(value)[:CONTEXT_LIMIT]}")
                continue

            messages = [
                {"role": "system", "content": self._step_system(task, done)},
                {"role": "user", "content": step["input"]},
            ]
            try:
                answer, err = fn(messages, step.get("model", "auto"))
            except Exception as exc:  # 调用方没包异常时兜底成错误，不让整轮崩
                answer, err = None, str(exc)
            calls += 1
            if err is not None:
                return {"results": results, "calls": calls,
                        "stopped_at": step["step_id"], "error": err}
            results.append({"step_id": step["step_id"],
                            "action": step["action"], "answer": answer})
            done.append(f"第{step['step_id']}步（{step['action']}）：{str(answer)[:CONTEXT_LIMIT]}")
        return {"results": results, "calls": calls, "stopped_at": None, "error": None}
