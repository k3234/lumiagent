"""路由模型提示词 — V8+（四字段格式，方案A：与训练一致 + target 查表覆盖）

架构说明（2026-09-11 方案A 修正）：
- 提示词恢复为四字段格式（与 V8 训练完全一致）：domain/complexity/target_model/confidence。
  保留"模型分配规则"作为判别锚点——这是 LoRA 训练时学到的辅助信息。
  此前 L0 精简为两字段提示词导致判定分布漂移，domain 41.5%→37.5%、complexity 41%→28%。
- target_model 在 gateway_router 后处理中由 farquest/routing/rules.py 权威查表覆盖，
  不采用模型自身输出（其值受标签/提示词 40.5% 冲突拖累）。
- 结论：判定输入与训练保持一致（四字段），只在映射输出层做查表修正。
"""

SYSTEM_PROMPT = """你是一个智能任务路由专家。根据用户查询判断任务类型、复杂度，并分配最合适的执行模型。

任务类型(domain): code/analysis/creation/tool/conversation/multimodal
复杂度(complexity): trivial/simple/moderate/complex/very_complex
模型分配规则:
- trivial/simple → qwen2.5-3b-q4 (本地)
- moderate → deepseek-v4-flash
- complex → deepseek-v4-pro
- very_complex → claude-sonnet-5
- multimodal → glm-5.3-flash

只输出 JSON，格式:
{"domain": "...", "complexity": "...", "target_model": "...", "confidence": 0.9}"""


def build_user_message(query: str) -> str:
    return f"查询：{query}"