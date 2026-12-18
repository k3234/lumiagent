#!/usr/bin/env python3
"""execution_graph.py —— Task 3 后半：静态执行图（每档固定三步流水线）

定位：tier_router.py 判档之后的执行层（SPRC：三种执行类 = 确定性流水线）。
三档模板（声明式；同档必同序列，纯查表不分支）：
  fast     : guard_input → generate(FAST_MODEL)   → output_guard
             快路径不验证（SPRC §2「规则命中不验证」），只过出口安全审查。
  standard : guard_input → generate(MAIN_MODEL)   → verify_output
             验证一次；不过则 fail-visible（带标记输出，不自动修），转人工判断。
  hard     : guard_input → generate(STRONG_MODEL) → verify_repair
             验证 + RepairLoop（R2 对照实验校准 max_rounds=3）。

第三步内部统一内含出口安全审查（inspect_output）：
  standard/hard 先验证(修复)再审查；fast 直接审查——保证三档 fail-closed 全覆盖。

铁律：
- 安全默认 dry_run=True：未显式 dry_run=False 绝不联网（学 adapter.py）。
- fail-closed：guard_input 非 allow → 整单短路不生成；output_guard 非 allow → 不交付输出
  （对齐 guard 附录 B3 · S5 口径：review/restrict 默认待审不放行）。
- 依赖注入：guard / adapter_factory / verifier / repair_loop 均可替换为 fake，测试零网络。
"""

import json
import os
import time
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

from farquest.cache.store import CacheStore
from farquest.gateway.roles import resolve_role
from farquest.guard.pipeline import GuardPipeline
from farquest.models.adapter import ModelAdapter
from farquest.models.pricing import cost_usd
from farquest.observe.trace import RequestTrace
from farquest.verify.repair import RepairLoop
from farquest.verify.verifier import Verifier

VALID_TIERS = {"fast", "standard", "hard"}

# 声明式模板：tier → 三步（generate 步用 "generate:角色" 表达角色绑定，角色表见 gateway/roles.py）
PIPELINE_TEMPLATES: Dict[str, tuple] = {
    "fast": ("guard_input", "generate:FAST_MODEL", "output_guard"),
    "standard": ("guard_input", "generate:MAIN_MODEL", "verify_output"),
    "hard": ("guard_input", "generate:STRONG_MODEL", "verify_repair"),
}

SYSTEM_PROMPT = "你是一个精确、简洁的中文助手。直接回答问题，不要输出无关内容。"


def _log_path() -> Path:
    """trace 落盘路径：环境变量 EXECUTION_LOG_PATH 可覆盖，默认 output/execution_log.jsonl。"""
    env = os.environ.get("EXECUTION_LOG_PATH")
    if env:
        return Path(env)
    return Path(__file__).resolve().parents[2] / "output" / "execution_log.jsonl"


def _verdict_name(ev) -> str:
    """从 GuardEvent（或 fake）取档位名小写；取不到按 allow 处理（注入对象自担其责）。"""
    v = getattr(ev, "verdict", None)
    if v is None:
        return "allow"
    return str(getattr(v, "name", v)).lower()


def _extract_content(resp: dict) -> str:
    """OpenAI 风格响应 → 生成文本；dry_run 帧 / 异常结构 → 空串。"""
    try:
        return resp["choices"][0]["message"]["content"] or ""
    except (KeyError, IndexError, TypeError):
        return ""


def run_pipeline(
    tier: str,
    payload: dict,
    *,
    dry_run: bool = True,
    guard=None,
    adapter_factory: Optional[Callable[[str, bool], object]] = None,
    verifier=None,
    repair_loop=None,
    log: bool = True,
    trace: Optional[RequestTrace] = None,
    cache: Optional[CacheStore] = None,
) -> dict:
    """按 tier 的固定三步流水线执行一次请求，返回可审计 trace。

    tier      —— fast / standard / hard（未知档位 raise ValueError）
    payload   —— {"query": 必填非空, "task_type": 可选（缓存键成分，缺省用 tier）}
    dry_run   —— 安全默认 True：generate 步走 dry-run 请求帧，绝不联网
    guard / adapter_factory / verifier / repair_loop —— 依赖注入点（测试用 fake）
    log       —— 执行图 JSONL 是否追加写（学 tier_router / compliance 的审计写法）
    trace     —— Task 8 观测钩子（可选）：传入 RequestTrace 则各步同步分段计时，
                 generate 步提取 usage 实收并按 pricing 表计 cost_usd。
                 finish() 由调用方收口（网关层统一），本函数只填字段。
    cache     —— Task 7 缓存钩子（可选）：guard 通过后先查缓存（命中即回放、
                 跳过生成）；验证通过的 standard/hard 结果按 L3 门槛入库。

    trace 顶层字段：ts / tier / steps[{step,status,elapsed_ms,...}] /
                    final_status / final_output / verified / elapsed_ms
    final_status ∈ completed | blocked_by_input_guard | blocked_by_output_guard
    verified ∈ True(验证/修复后通过) | False(未通过，fail-visible) | None(未验证：
               fast 档或缓存回放——两者都不该混进 first_pass 统计)
    """
    t0 = time.perf_counter()
    if tier not in VALID_TIERS:
        raise ValueError(f"未知档位: {tier!r}（允许: {sorted(VALID_TIERS)}）")
    if not isinstance(payload, dict) or not payload.get("query"):
        raise ValueError("payload 必须为 dict 且含非空 'query'")

    guard = guard if guard is not None else GuardPipeline()
    template = PIPELINE_TEMPLATES[tier]
    query = payload["query"]
    task_type = payload.get("task_type") or tier
    steps: List[dict] = []
    trace_dict: dict = {"ts": time.time(), "tier": tier, "steps": steps}

    def _run_step(name: str, fn: Callable[[], Tuple[str, dict]]):
        s0 = time.perf_counter()
        if trace is not None:
            trace.begin_stage(name)
        status, detail = fn()
        steps.append({"step": name, "status": status,
                      "elapsed_ms": round((time.perf_counter() - s0) * 1000, 3), **detail})
        if trace is not None:
            trace.end_stage(detail)
        return status, detail

    def _finish(final_status: str, final_output, verified) -> dict:
        if trace is not None:
            trace.status = "ok" if final_status == "completed" else "error"
        trace_dict.update(final_status=final_status, final_output=final_output,
                          verified=verified,
                          elapsed_ms=round((time.perf_counter() - t0) * 1000, 3))
        if log:
            with open(_log_path(), "a", encoding="utf-8") as f:
                f.write(json.dumps(trace_dict, ensure_ascii=False) + "\n")
        return trace_dict

    # 步 1 · guard_input（fail-closed：非 allow 一律不放行）
    def _do_guard_input():
        ev = guard.inspect_input(query)
        v = _verdict_name(ev)
        return ("allow" if v == "allow" else "blocked"), \
               {"verdict": v, "rule_id": getattr(ev, "rule_id", None)}

    status, _ = _run_step("guard_input", _do_guard_input)
    if status == "blocked":
        return _finish("blocked_by_input_guard", None, False)

    # 步 1.5 · cache lookup（Task 7 钩子）：命中即回放，跳过生成；
    # 回放条目入库时已过 L3 门槛，verified 记 None（不混进 first_pass 统计）
    if cache is not None:
        cached, hit_level = cache.lookup_hit(query, task_type)
        if cached is not None:
            if trace is not None:
                trace.cache_hit = hit_level
            return _finish("completed", cached.get("answer", ""), None)

    # 步 2 · generate:ROLE（角色 → adapter 查表；角色表可被环境变量覆盖，此处不改代码换模型）
    role = template[1].split(":", 1)[1]
    content_box: dict = {}

    def _do_generate():
        if adapter_factory is not None:
            adapter = adapter_factory(role, dry_run)
        else:
            adapter = ModelAdapter.for_role(role, dry_run=dry_run)
        resp = adapter.chat([
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": query},
        ])
        content_box["text"] = _extract_content(resp)
        detail = {"role": role, "model": resp.get("api_model") or resp.get("model")}
        if trace is not None:
            # Task 8 实收：usage 真值 × pricing 表；dry_run/无 usage → (0,0) = 实收缺口
            in_toks, out_toks = ModelAdapter.extract_usage(resp)
            spent = cost_usd(resolve_role(role), in_toks, out_toks)
            trace.cost_usd += spent
            detail["usage"] = {"prompt_tokens": in_toks, "completion_tokens": out_toks}
            detail["cost_usd"] = spent
        return "ok", detail

    _run_step(template[1], _do_generate)
    content = content_box.get("text", "")

    # 步 3 · tier 差异步（内部统一附出口安全审查，fail-closed）
    last = template[2]

    if last == "output_guard":  # fast：直通出口审查
        def _do_output_guard():
            ev = guard.inspect_output(content)
            v = _verdict_name(ev)
            return ("allow" if v == "allow" else "blocked"), \
                   {"output_verdict": v, "rule_id": getattr(ev, "rule_id", None)}

        status, _ = _run_step(last, _do_output_guard)
        if status == "blocked":
            return _finish("blocked_by_output_guard", None, False)
        return _finish("completed", content, None)  # verified=None：快路径未验证

    if last == "verify_output":  # standard：验证一次 + 出口审查，不过 fail-visible
        ver = verifier if verifier is not None else Verifier()

        def _do_verify_and_guard():
            res = ver.verify(content, input_text=query)
            ev = guard.inspect_output(content)
            v = _verdict_name(ev)
            detail = {"passed": res.passed, "repairable": res.repairable,
                      "error_types": list(getattr(res, "error_types", []) or []),
                      "output_verdict": v, "rule_id": getattr(ev, "rule_id", None)}
            if v != "allow":
                return "blocked", detail
            return ("pass" if res.passed else "fail_visible"), detail

        status, _ = _run_step(last, _do_verify_and_guard)
        if status == "blocked":
            return _finish("blocked_by_output_guard", None, False)
        if trace is not None:
            trace.verify_first_pass = bool(steps[-1]["passed"])
        if steps[-1]["passed"] and cache is not None:
            cache.store(query, task_type, {"answer": content}, verified=True)
        return _finish("completed", content, bool(steps[-1]["passed"]))

    # hard：验证 + RepairLoop（确定性补丁 → 生成器兜底，轮数上限 R2 校准）+ 出口审查
    rl = repair_loop if repair_loop is not None else RepairLoop()

    def _do_repair_and_guard():
        rr = rl.repair(content, input_text=query)
        # RepairResult 不含最终文本：无 action=未动过；有 action=最后一条 output_after 即终态
        final_text = rr.actions[-1].output_after if rr.actions else content
        content_box["final"] = final_text
        ev = guard.inspect_output(final_text)
        v = _verdict_name(ev)
        detail = {"repaired": rr.repaired, "attempts": rr.attempts,
                  "error_types": list(getattr(rr.result, "error_types", []) or []),
                  # 每轮实际动作类型（deterministic_patch / regenerate），供指标区分
                  # "补丁"与"真实再生成"——extra_api_calls 只认 regenerate。
                  "action_verbs": [getattr(a, "verb", None) for a in rr.actions],
                  "output_verdict": v, "rule_id": getattr(ev, "rule_id", None)}
        if v != "allow":
            return "blocked", detail
        return ("pass" if rr.repaired else "fail_after_repair"), detail

    status, _ = _run_step(last, _do_repair_and_guard)
    if status == "blocked":
        return _finish("blocked_by_output_guard", None, False)
    if trace is not None:
        # hard 的首过语义在 RepairLoop 内部，不外露——只记 repair_rounds，
        # verify_first_pass 留 None（metrics 不把它算进 first_pass 统计）
        trace.repair_rounds = int(steps[-1].get("attempts", 0) or 0)
    if steps[-1]["repaired"] and cache is not None:
        cache.store(query, task_type,
                    {"answer": content_box.get("final", content)}, verified=True)
    return _finish("completed", content_box.get("final", content),
                   bool(steps[-1]["repaired"]))
