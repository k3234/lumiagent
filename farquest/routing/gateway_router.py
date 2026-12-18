"""Farquest 网关路由器 — V8（1.5B + 四项字段格式 + LoRA 适配器）

变更说明（V8，2026-09-10）：
- 基座模型由 0.5B 截断模型升级为 qwen2.5-1.5b
- 微调方式由加载合并模型改为 基座 + LoRA 适配器（PeftModel）
- 提示词由七字段（含 steps/reasoning）改为四项字段格式（V6/V8 训练一致）
- V8 全字段准确率 18%，显著优于 V3(0.5B, 7字段) 的 4.5%，JSON 解析率 100%

保留能力：
- 第二层路由：简单重复任务直接本地执行（搜索、查找、读取文件等）
- 规则引擎兜底：模型不可用或置信度低时回退
"""
import json
from pathlib import Path
from typing import Any, Dict, Optional

from farquest.routing.prompts import SYSTEM_PROMPT, build_user_message
from farquest.routing.rules import resolve_target_model

VALID_DOMAINS = {"code", "analysis", "creation", "tool", "conversation", "multimodal"}
VALID_COMPLEXITY = {"trivial", "simple", "moderate", "complex", "very_complex"}

# 第二层路由：简单重复任务的识别模式
SIMPLE_TASK_PATTERNS = {
    "search": ["搜索", "查找", "web search", "look up", "查询"],
    "file_read": ["读取", "读取文件", "read file", "打开文件", "查看文件"],
    "file_write": ["写入", "创建文件", "write file", "保存文件"],
    "command": ["执行", "运行命令", "execute", "run", "shell"],
    "explain": ["解释", "定义", "什么是", "说明", "解释一下"],
}

_BASE_DIR = Path(__file__).resolve().parent.parent.parent
DEFAULT_BASE_MODEL = str(_BASE_DIR / "models" / "qwen2.5-1.5b")
DEFAULT_ADAPTER = str(_BASE_DIR / "output" / "gateway-router-v8-1.5b")


class GatewayRouter:
    """基于 1.5B 小模型的路由器 V8，支持基座 + LoRA 适配器，四项字段输出"""

    def __init__(
        self,
        model_path: Optional[str] = None,
        adapter_path: Optional[str] = None,
        use_rule_based: bool = False,
        min_confidence: float = 0.25,
        vision=None,
    ):
        self.use_rule_based = use_rule_based
        self.min_confidence = min_confidence
        self.model = None
        self.tokenizer = None
        self.simple_model = None  # 第二层路由模型（可与主模型相同）
        # 视觉识别层（V10/M2）：传入 CLIPRecognizer 实例即启用，None 则纯文本零开销
        self.vision = vision

        base = model_path or DEFAULT_BASE_MODEL
        adapter = adapter_path or DEFAULT_ADAPTER

        if base and not use_rule_based:
            base_ok = Path(base).exists()
            adapter_ok = Path(adapter).exists() if adapter else False
            if base_ok and (not adapter or adapter_ok):
                self._load_model(base, adapter if adapter_ok else None)
            else:
                missing = [p for p, ok in ((base, base_ok), (adapter, adapter_ok)) if not ok]
                print(f"⚠️ 模型路径不存在，回退规则引擎: {missing}")

    def _load_model(self, model_path: str, adapter_path: Optional[str]):
        import torch
        torch.set_num_threads(8)  # 1.5B 模型需要更多线程

        from transformers import AutoModelForCausalLM, AutoTokenizer
        print(f"加载基座模型：{model_path}")
        base = AutoModelForCausalLM.from_pretrained(
            model_path,
            torch_dtype=torch.float32,
            low_cpu_mem_usage=True,
            trust_remote_code=True,
        )
        self.model = base
        self.tokenizer = AutoTokenizer.from_pretrained(model_path, trust_remote_code=True)

        if adapter_path:
            from peft import PeftModel
            print(f"加载 LoRA 适配器：{adapter_path}")
            self.model = PeftModel.from_pretrained(base, adapter_path)

        self.model.eval()
        # 第二层路由使用同一模型
        self.simple_model = self.model
        print("✅ 网关路由器模型加载完成（1.5B + LoRA，四项字段格式 + 第二层路由）")

    def route(self, query: str, media_path: Optional[str] = None, media_type: str = "image") -> Dict[str, Any]:
        """主路由入口。media_path 非空 + 已启用视觉层 + L0 命中视觉线索时，以视觉判定优先。

        V11：路由判定完成后，追加 guard-intent 安全意图字段：
        - secure_instruction：一段"模型写给模型"的安全提示词，供下游模型在 system/user 段使用；
        - guard：审计用策略判定（severity/blocked/intents/命中项）。
        守门只加提示不改行为——不得因命中高危而擅自丢弃路由结果，
        是否阻断由上游(第四层守门层/调用方)依据 guard.blocked 决策。
        """
        if media_path:
            vision_result = self._vision_route(query, media_path, media_type)
            if vision_result is not None:
                return self._with_guard(query, vision_result)
        return self._with_guard(query, self._route_text(query))

    def _with_guard(self, query: str, result: Dict[str, Any]) -> Dict[str, Any]:
        """V11：路由结果追加 guard-intent 安全意图字段（只加不改，契约见 route docstring）。"""
        from farquest.routing.guard_intent import build_secure_instruction, policy_to_report

        policy = build_secure_instruction(
            result.get("domain", "conversation"),
            result.get("complexity", "moderate"),
            query,
        )
        safe = dict(result)
        safe["secure_instruction"] = policy.secure_instruction
        safe["guard"] = policy_to_report(policy)
        return safe

    def _vision_route(self, query, media_path, media_type) -> Optional[Dict[str, Any]]:
        """CLIP 视觉判定：输出对齐 V9 字段。返回 None 表示无媒体视觉判定，走文本路由。"""
        if self.vision is None:
            return None
        try:
            from farquest.vision.clip_layer import visual_l0_hit

            if not visual_l0_hit(query):
                return None
            v = (
                self.vision.classify_image(media_path)
                if media_type == "image"
                else self.vision.classify_video(media_path)
            )
        except Exception as e:
            v = {"domain": "multimodal", "confidence": 0.0, "error": str(e), "vision_source": "clip"}

        if not v or v.get("domain") not in VALID_DOMAINS:
            return None

        # CLIP 不定复杂度：用文本路由结果补充，保证 target_model 可映射
        base = self._route_text(query) or {}
        complexity = base.get("complexity")
        if complexity not in VALID_COMPLEXITY:
            complexity = None
        target_model = resolve_target_model(v["domain"], complexity)
        if target_model is None:
            # multimodal 走云端；其余 domain 无复杂度信息时按 moderate 兜底
            target_model = resolve_target_model(v["domain"], "moderate")

        out: Dict[str, Any] = {
            "domain": v["domain"],
            "complexity": complexity,
            "target_model": target_model or v.get("domain", ""),
            "confidence": float(v.get("confidence", 0.0)),
            "reasoning": f"视觉层(CLIP)判定 domain={v['domain']}，文本路由补 complexity。",
        }
        vision_meta = {"source": v.get("vision_source", "clip")}
        if v.get("clip_top"):
            vision_meta["clip_top"] = v["clip_top"]
        if v.get("error"):
            vision_meta["error"] = v["error"]
        if v.get("clips_seen") is not None:
            vision_meta["frames"] = v["clips_seen"]
        out["vision"] = vision_meta
        return out

    def _route_text(self, query: str) -> Dict[str, Any]:
        """纯文本路由（原 route 逻辑）。"""
        if self.use_rule_based or self.model is None:
            return self._rule_based_route(query)

        # 先检查是否为简单重复任务
        simple_result = self._classify_and_execute_simple(query)
        if simple_result is not None:
            return simple_result

        # 正常路由流程
        result = self._model_based_route(query)
        if result is None or result.get("confidence", 0) < self.min_confidence:
            fallback = self._rule_based_route(query)
            if result is not None:
                fallback["model_output"] = result
                fallback["reasoning"] += "（模型置信度低，已回退规则引擎）"
            return fallback
        return result

    def _classify_and_execute_simple(self, query: str) -> Optional[Dict[str, Any]]:
        """
        第二层路由：识别简单重复任务，本地执行
        返回 None 表示不属于简单任务，需要正常路由
        """
        query_lower = query.lower()

        for task_type, patterns in SIMPLE_TASK_PATTERNS.items():
            if any(p in query_lower for p in patterns):
                # 用本地模型分类确认
                if self.simple_model is not None:
                    result = self._quick_classify(query)
                    if result and result.get("confidence", 0) >= 0.7:
                        return {
                            "domain": result["domain"],
                            "complexity": result["complexity"],
                            "target_model": "local_simple",
                            "confidence": result["confidence"],
                            "reasoning": f"第二层路由：识别为简单重复任务({task_type})，本地执行",
                            "executed_locally": True,
                            "task_type": task_type,
                        }

                # 无模型时直接按模式执行
                return {
                    "domain": "tool",
                    "complexity": "simple",
                    "target_model": "local_simple",
                    "confidence": 0.8,
                    "reasoning": f"第二层路由：关键词匹配({task_type})，本地执行",
                    "executed_locally": True,
                    "task_type": task_type,
                }
        return None

    def _quick_classify(self, query: str) -> Optional[Dict[str, Any]]:
        """轻量级本地分类（用于第二层路由确认）"""
        if self.model is None:
            return None
        import torch
        messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": build_user_message(query)},
        ]
        text = self.tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
        inputs = self.tokenizer(text, return_tensors="pt")
        with torch.no_grad():
            out = self.model.generate(
                **inputs, max_new_tokens=60, do_sample=False,
                pad_token_id=self.tokenizer.pad_token_id or self.tokenizer.eos_token_id,
            )
        generated = self.tokenizer.decode(
            out[0][inputs["input_ids"].shape[1]:], skip_special_tokens=True
        )
        parsed = self._extract_json(generated)
        if parsed and parsed.get("domain") in VALID_DOMAINS:
            if not parsed.get("confidence"):
                parsed["confidence"] = 0.9
            return parsed
        return None

    def _model_based_route(self, query: str) -> Optional[Dict[str, Any]]:
        """1.5B 小模型路由。提示词必须与 V8 训练一致（四项字段），否则性能下降"""
        import torch

        messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": build_user_message(query)},
        ]
        text = self.tokenizer.apply_chat_template(
            messages, tokenize=False, add_generation_prompt=True
        )
        inputs = self.tokenizer(text, return_tensors="pt")

        with torch.no_grad():
            outputs = self.model.generate(
                **inputs,
                max_new_tokens=80,  # 四项字段输出较短
                do_sample=False,
                pad_token_id=self.tokenizer.pad_token_id or self.tokenizer.eos_token_id,
            )

        generated = self.tokenizer.decode(
            outputs[0][inputs["input_ids"].shape[1]:], skip_special_tokens=True
        )

        parsed = self._extract_json(generated)
        if parsed is None:
            return None
        if parsed.get("domain") not in VALID_DOMAINS:
            return None
        if parsed.get("complexity") not in VALID_COMPLEXITY:
            return None

        # L0 架构：判定与映射解耦。
        # target_model 不采用模型自身输出（其独立准确率仅 43.5%，受标签/提示词
        # 40.5% 冲突拖累），改为由权威规则表按判定的 domain+complexity 覆盖生成。
        target_model = resolve_target_model(parsed["domain"], parsed["complexity"])
        # L0 提示词不再让模型输出 confidence，判定成功(合法 domain+complexity)即视为可信。
        confidence = float(parsed.get("confidence") or 0.9)

        return {
            "domain": parsed["domain"],
            "complexity": parsed["complexity"],
            "target_model": target_model or parsed.get("target_model", ""),
            "confidence": confidence,
            "reasoning": "",
        }

    @staticmethod
    def _extract_json(text: str) -> Optional[Dict[str, Any]]:
        """容忍模型输出前后多余文字，提取首个完整 JSON 对象。

        小模型（1.5B）贪心生成时可能重复输出多个 JSON 或夹杂杂散 token，
        用 rfind('}') 会误截到最后一个，这里改为解析第一个完整闭合对象。
        """
        start = text.find("{")
        if start < 0:
            return None
        depth = 0
        in_str = False
        esc = False
        for i in range(start, len(text)):
            c = text[i]
            if in_str:
                if esc:
                    esc = False
                elif c == '"':
                    in_str = False
            else:
                if c == '"':
                    in_str = True
                elif c == "{":
                    depth += 1
                elif c == "}":
                    depth -= 1
                    if depth == 0:
                        try:
                            obj = json.loads(text[start:i + 1])
                            return obj if isinstance(obj, dict) else None
                        except json.JSONDecodeError:
                            # 首个闭合不是合法 JSON，继续尝试后续}
                            continue
        return None

    def _rule_based_route(self, query: str) -> Dict[str, Any]:
        """规则引擎路由（备用）"""
        from farquest.dispatcher.core import TaskDispatcher

        dispatcher = TaskDispatcher()
        result = dispatcher.dispatch(query)
        return {
            "domain": result.primary_domain.value,
            "complexity": result.primary_complexity.value,
            "target_model": result.recommended_model,
            "confidence": result.confidence,
            "reasoning": result.dispatch_reason,
            "steps": [],
            "step_count": 0,
        }
