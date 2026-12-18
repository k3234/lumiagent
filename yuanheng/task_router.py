"""任务路由器（TaskRouter）：预算感知的拆解 / 分配 / 合并

目标（2026-12-07）：把一个可能超出小模型上下文的大任务，拆成能装进
"模型可用输入预算"的子任务，按能力分配，避免"输入超长 → 模型空跑"，
再按序合并结果，尽量榨干本地小模型的价值。

三条设计约束：
1. 判据先行：可用预算 = context_tokens × safe_input_ratio − reserve_tokens，
   装不下就不派（unassigned），绝不硬塞造成空跑。
2. 硬约束在代码里：结构化输出用 validate_json_output 卡字段，不靠模型自觉。
3. 估算显式化：token 用字符数近似（CHARS_PER_TOKEN），是可测的经验值，不装精确。
"""

import json
import math
import re

__version__ = "0.1.0"  # 2026-12-07：v0 拆解/分配/合并 + JSON 硬约束 + 模拟对比 demo

# 中文经验值：约 1.5 字 / 词元（估算值，非精确分词；安全比例会再留余量）
CHARS_PER_TOKEN = 1.5

# 句末分隔符：按此切句，再按预算装箱
_SENTENCE_END = re.compile(r"(?<=[。！？；\n.!?;])")


def estimate_tokens(text):
    """粗估 token 数：字符数 ÷ CHARS_PER_TOKEN，向上取整（至少 1）"""
    return max(1, math.ceil(len(text) / CHARS_PER_TOKEN))


class ModelCapability:
    """单个模型的能力条件（连模型时读出来，供分配决策用）"""

    def __init__(self, name, context_tokens=8192, quant="unknown",
                 safe_input_ratio=0.5, reserve_tokens=512):
        self.name = name
        self.context_tokens = context_tokens       # 上下文总长度
        self.quant = quant                         # 量化档，如 q4_k_m
        self.safe_input_ratio = safe_input_ratio   # 安全比例：只用一部分上下文
        self.reserve_tokens = reserve_tokens       # 给输出/模板预留的 token

    @classmethod
    def from_model(cls, model):
        """从 models.json 的条目构造；缺失字段用保守默认值"""
        return cls(
            name=model["name"],
            context_tokens=int(model.get("context_tokens", 8192)),
            quant=model.get("quant", "unknown"),
            safe_input_ratio=float(model.get("safe_input_ratio", 0.5)),
            reserve_tokens=int(model.get("reserve_tokens", 512)),
        )

    @property
    def usable_input_tokens(self):
        """可用于输入的 token 预算（安全比例后扣掉输出预留）"""
        return max(1, int(self.context_tokens * self.safe_input_ratio) - self.reserve_tokens)

    @property
    def max_input_chars(self):
        """换算成字符预算，供拆句装箱使用"""
        return int(self.usable_input_tokens * CHARS_PER_TOKEN)

    def fits(self, text):
        """这段文本装得下吗（装不下就别派，避免空跑）"""
        return estimate_tokens(text) <= self.usable_input_tokens


def split_by_budget(text, max_chars):
    """按句子边界把文本切成每段 ≤ max_chars 的块；单句超长则硬切

    保留分隔符，保证不丢内容；硬切只发生在单句本身超过预算时。
    Returns:
        list[str]: 按原顺序排列的文本块
    """
    if max_chars < 1:
        raise ValueError("max_chars 必须 ≥ 1")
    segments = [s for s in _SENTENCE_END.split(text) if s]
    chunks, buf = [], ""
    for seg in segments:
        while len(seg) > max_chars:          # 单句超长：先冲掉缓冲，再硬切成等长块
            if buf:
                chunks.append(buf)
                buf = ""
            chunks.append(seg[:max_chars])
            seg = seg[max_chars:]
        if not seg:
            continue
        need = len(buf) + len(seg) + (1 if buf else 0)   # +1 是拼接用的换行
        if need <= max_chars:
            buf = f"{buf}\n{seg}" if buf else seg
        else:
            chunks.append(buf)
            buf = seg
    if buf:
        chunks.append(buf)
    return chunks


def allocate(chunks, capabilities):
    """把每块分给"能装下且预算最小"的模型（省大模型，优先小模型）

    Returns:
        (plan, unassigned)
        plan:       [{"index", "model", "tokens"}]
        unassigned: [{"index", "tokens", "reason"}]  装不下 → 不派，避免空跑
    """
    ordered = sorted(capabilities, key=lambda c: c.usable_input_tokens)
    plan, unassigned = [], []
    for index, chunk in enumerate(chunks):
        need = estimate_tokens(chunk)
        picked = next((c for c in ordered if c.usable_input_tokens >= need), None)
        if picked is None:
            unassigned.append({"index": index, "tokens": need,
                               "reason": "所有候选模型都装不下"})
        else:
            plan.append({"index": index, "model": picked.name, "tokens": need})
    return plan, unassigned


def merge_results(parts):
    """按 index 升序拼接子结果；空结果跳过（空跑不污染合并文本）"""
    ordered = sorted(parts, key=lambda p: p["index"])
    return "\n".join(str(p["text"]) for p in ordered if p.get("text"))


def validate_json_output(text, required_keys):
    """硬约束：模型输出必须是可以解析、且含指定字段的 JSON 对象

    不满足就抛 ValueError，由上层决定重试或记失败——内容格式不交给模型自觉。
    """
    data = json.loads(text)
    if not isinstance(data, dict):
        raise ValueError("输出不是 JSON 对象")
    missing = [k for k in required_keys if k not in data]
    if missing:
        raise ValueError(f"缺少字段：{missing}")
    return data


# ---------- 对比 demo（python -m yuanheng.task_router） ----------

def _simulate(handler, text):
    """确定性模拟小模型：装不下 → 空跑返回空串；装得下 → 返回长度标记"""
    return "" if not handler.fits(text) else f"<{handler.name}:{len(text)}字>"


def _demo():
    """对比：整段直塞 vs 路由拆解，在小模型上的完成率与空跑率"""
    task = "把这份长材料逐段处理，提炼要点并保留关键数字。\n" * 120
    small = ModelCapability("qwen2.5:3b-q4", context_tokens=2048, quant="q4_k_m",
                            safe_input_ratio=0.5, reserve_tokens=512)
    print(f"任务总长 {len(task)} 字 ≈ {estimate_tokens(task)} tokens")
    print(f"{small.name} 可用输入 {small.usable_input_tokens} tokens "
          f"≈ {small.max_input_chars} 字（{small.quant}）\n")

    # 基线：整段直塞
    base_out = _simulate(small, task)
    print("【基线】整段直塞小模型")
    print(f"  装得下: {small.fits(task)} ｜ 产出: {len(base_out)} 字"
          f" ｜ 空跑: {base_out == ''}")

    # 路由：拆解 → 分配 → 合并
    chunks = split_by_budget(task, small.max_input_chars)
    plan, unassigned = allocate(chunks, [small])
    outs = [{"index": p["index"], "text": _simulate(small, chunks[p["index"]])}
            for p in plan]
    merged = merge_results(outs)
    empty = sum(1 for o in outs if not o["text"])
    print("\n【路由】拆解 → 分配 → 合并")
    print(f"  块数: {len(chunks)} ｜ 已分配: {len(plan)} ｜ 装不下: {len(unassigned)}")
    print(f"  产出: {len(merged)} 字 ｜ 空跑块: {empty}")
    print("\n结论（模拟口径）：路由把'整段空跑'变成'分块全部完成'，"
          "空跑率从 100% 降到 0%；这不等于真模型效果，真机需接 Ollama 复验。")


if __name__ == "__main__":
    _demo()
