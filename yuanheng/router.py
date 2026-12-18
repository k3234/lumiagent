"""HermesRouter 智能路由引擎（yuanheng 包模块之一）

职责：意图识别、复杂度评估、模型匹配、回退机制
来源：2026-09-27 从 agent_core.py 拆分独立（V2 任务1）
"""
import re  # 导入正则表达式模块，用于文本模式匹配

from yuanheng.model_pool import (
    DATA_CAP as _DATA_CAP,
    PRIVACY_RANK as _PRIVACY_RANK,
    privacy_of as _privacy_of,
    rank_models as _rank_models,
)

__version__ = "1.2.4"  # 2026-12-17：短应答判简单；复杂任务按体量给本地大模型加分


class HermesRouter:
    """Hermes 智能路由引擎（V2 任务1 + 任务4）
    - 意图识别：分析用户输入，判断任务类型（用正则表达式）
    - 复杂度评估：根据输入长度和关键词判断任务难度
    - 模型匹配（任务4）：用 bigram 交集把"用户问题"与每个模型的"擅长描述"打分，取最优
    - 回退机制：首选模型不可用时自动切换备选
    """

    # 历史遗留：仅 /cost 展示用；价格与汇率后续由独立联网模块负责，模型池不再使用
    USD_TO_CNY = 7.2

    # 隐私档：数字越小越封闭。未声明 privacy 时按 type 推导（local→local，云端→cloud_low）
    PRIVACY_RANK = _PRIVACY_RANK
    # 数据分级决定"最高能用到哪一档"；未知分级取 0（fail-closed，只准本地）
    DATA_CAP = _DATA_CAP

    # 意图类型正则表达式（用 re 编译，匹配更高效）
    INTENT_PATTERNS = {
        "代码生成": re.compile(
            r"(帮我写|帮我实现|帮我写一个|帮我写个|写一个|写个|怎么写|代码怎么写|"
            r"如何写|开发一个|写代码|写函数|写方法|写类|写接口|写脚本|"
            r"用\w+实现|用\w+编写|用\w+写|用\w+开发|实现\w+|编写\w+|"
            r"bug|错误|调试|修复|爬虫|算法|排序|链表|树|图)",
            re.IGNORECASE
        ),
        "知识问答": re.compile(
            r"什么|解释|说明|定义|含义|概念|原理|为什么|怎么|如何|区别|差异|"
            r"对比|比较|列举|介绍|概述|描述|请问|知道|理解|有哪些",
            re.IGNORECASE
        ),
        "闲聊": re.compile(
            r"(你好|hello|hi|嗨|在吗|你是谁|你叫什么|聊聊天|聊天|陪我|无聊|"
            r"有趣|哈哈|谢谢|感谢|好的|明白|了解|嗯|哦|是啊|是的|不错|真好|"
            r"棒|厉害|不错啊|挺好的)",
            re.IGNORECASE
        ),
        "架构设计": re.compile(
            r"架构|设计|系统|模块|结构|框架|方案|重构|优化|设计模式|MVC|分层|"
            r"组件|服务|微服务|数据库设计|接口设计|系统设计|搭建",
            re.IGNORECASE
        ),
    }

    # 复杂度正则表达式（命中即提升复杂度）
    COMPLEXITY_COMPLEX = re.compile(
        r"(设计一套完整的|设计一个完整|实现一个完整|从头到尾|全链路|端到端|"
        r"完整.*架构|完整.*系统|完整.*方案|全面.*设计|搭建.*系统|规划.*方案)"
    )

    # 短应答豁免：没有任务动词的短输入（如「只回覆 OK」）不该按「中等」派云端
    HARD_TASK = re.compile(
        r"(写|实现|修复|修改|重构|查|搜索|检索|设计|架构|测试|验证|断言|"
        r"函数|脚本|接口|模块|演示|排版)",
        re.IGNORECASE
    )

    def __init__(self, model_config):
        """
        初始化路由引擎
        :param model_config: ModelConfig 实例，提供模型列表
        """
        self.config = model_config

    def identify_intent(self, user_input: str) -> str:
        """
        意图识别：使用正则表达式分析用户输入，判断任务类型
        返回：意图类型字符串（代码生成/知识问答/闲聊/架构设计）
        """
        # 用正则匹配，每个意图得分为命中的匹配数量
        scores = {}
        for intent, pattern in self.INTENT_PATTERNS.items():
            matches = pattern.findall(user_input)
            scores[intent] = len(matches)

        # 返回得分最高的意图；若全部为0则默认"知识问答"
        best_intent = max(scores, key=scores.get)
        if scores[best_intent] == 0:
            return "知识问答"
        return best_intent

    def assess_complexity(self, user_input: str) -> str:
        """
        复杂度评估：使用正则表达式判断任务难度
        返回：复杂度等级字符串（简单/中等/复杂）
        """
        # 用正则匹配复杂度关键词
        complex_match = self.COMPLEXITY_COMPLEX.search(user_input)

        # 简单意图的正则（命中且输入短 → 简单）
        simple_pattern = re.compile(
            r"(你好|嗨|谢谢|感谢|好的|明白|了解|嗯|哦|什么是|解释|说明|定义|概念|原理|"
            r"是什么|有哪些|介绍|描述|怎么写)",
            re.IGNORECASE
        )
        simple_match = simple_pattern.search(user_input)
        input_len = len(user_input)

        # 复杂度判定规则：
        # 1. 命中复杂正则 → 复杂
        # 2. 命中简单正则 且 输入短（<30字） → 简单
        # 3. 其他 → 中等
        if complex_match:
            return "复杂"
        if simple_match and input_len < 30:
            return "简单"
        # 短输入且无任务动词：「只回覆 OK」这类确认句不该付云端的钱
        if input_len <= 10 and not self.HARD_TASK.search(user_input):
            return "简单"
        return "中等"

    def _to_bigrams(self, text: str) -> set:
        """
        把文本转成字符 bigram 集合（V2 任务4 工具函数）
        为什么用 bigram：中文没有空格分词，"相邻两字"是无需任何分词库的最小"词"近似
        例："帮我写爬虫" → {"帮我", "我写", "写爬", "爬虫"}
        """

        cleaned = re.sub(r"[^\w\u4e00-\u9fff]", "", text.lower())
        return set(cleaned[i:i+2] for i in range(len(cleaned) - 1))

    def description_score(self, user_input: str, description: str) -> int:
        """
        描述匹配分：用户问题与模型描述的 bigram 交集大小
        交集越大 → 该模型的描述越贴合用户的实际用词
        """

        return len(self._to_bigrams(user_input) & self._to_bigrams(description))

    def match_model(self, user_input: str, complexity: str) -> dict:
        """
        模型匹配（V2 任务4：基于描述的打分调度）
        锚点从"意图 → 硬编码关键词表"改为"用户问题 × 模型描述"
        返回：{'recommended': 模型名, 'fallback': 模型名, 'score': 匹配度, 'all_candidates': [...]}
        """
        candidates = []  # 存储 (模型名, 匹配得分, 模型字典)

        for model in self.config.models:
            name = model["name"]
            description = model.get("description", "")
            model_type = model.get("type", "unknown")
            score = self.description_score(user_input, description) * 3
            if model_type == "local":
                if complexity == "简单":
                    score += 2
                elif complexity == "复杂" and model.get("footprint_mb", 0) >= 2000:
                    # 复杂任务不许落到 1.5B 级小模型：体量 ≥2GB 的本地模型先加分
                    score += 3
            elif model_type == "cloud" and complexity in ["中等", "复杂"]:
                score += 2

            candidates.append((name, score, model))

        # 按得分降序排列
        candidates.sort(key=lambda x: x[1], reverse=True)

        if not candidates:
            # 模型库为空，返回None
            return {"recommended": None, "fallback": None, "score": 0}

        recommended = candidates[0]
        fallback = candidates[1] if len(candidates) > 1 else candidates[0]

        return {
            "recommended": recommended[0],
            "fallback": fallback[0],
            "score": recommended[1],
            "all_candidates": [(c[0], c[1]) for c in candidates],
        }

    def rank_models(self, need_local=False, vram_mb=None, fail_rates=None,
                    data_class=None):
        """模型池四层漏斗（第 0 层 2026-11-26 加）：硬约束只淘汰，软指标只排序

        与 match_model 的区别：match_model 按"擅长描述"的 bigram 交集打分；
        本方法先按硬约束砍掉不可用的模型，再在剩下的里面按成本/失败率排序。
        两者互不影响，route() 仍走 match_model。

        Args:
            data_class: 数据分级 secret / internal / public；None 表示不启用（向后兼容）。
                        未知分级按 secret 处理（fail-closed）
            need_local: True 时只保留本地模型（数据不出境）
            vram_mb: 可用显存（MB）；None 表示不启用设备约束
            fail_rates: 实测失败率 {模型名: 0~1}；给了就优先于配置里的 p_fail
        Returns:
            排好序的模型列表（最优在前）；空列表表示过滤后无可用模型
        """
        return _rank_models(
            self.config.models,
            need_local=need_local,
            vram_mb=vram_mb,
            fail_rates=fail_rates,
            data_class=data_class,
        )

    @staticmethod
    def _privacy_of(model: dict) -> str:
        """取模型的隐私档（委托 model_pool.privacy_of）"""
        return _privacy_of(model)

    def route(self, user_input: str) -> dict:
        """
        完整路由流程：意图识别 → 复杂度评估 → 模型匹配
        返回路由结果字典：
        {
            'intent': 意图类型,
            'complexity': 复杂度等级,
            'recommended_model': 推荐模型名,
            'fallback_model': 备选模型名,
            'routing_log': 路由日志（调试用）
        }
        """
        # Step 1: 意图识别
        intent = self.identify_intent(user_input)

        # Step 2: 复杂度评估
        complexity = self.assess_complexity(user_input)

        # Step 3: 模型匹配（V2 任务4：传入原始问题，用描述匹配打分）
        match_result = self.match_model(user_input, complexity)

        # 构建路由日志
        routing_log = [
            f"输入: {user_input[:50]}{'...' if len(user_input) > 50 else ''}",
            f"意图: {intent}",
            f"复杂度: {complexity}",
            f"推荐模型: {match_result['recommended']} (得分: {match_result['score']})",
            f"备选模型: {match_result['fallback']}",
        ]

        return {
            "intent": intent,
            "complexity": complexity,
            "recommended_model": match_result["recommended"],
            "fallback_model": match_result["fallback"],
            "all_candidates": match_result.get("all_candidates", []),  # C 方向：透传候选分，供资源感知重排
            "routing_log": routing_log,
        }
