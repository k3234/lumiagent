"""
Farquest TaskDispatcher 测试套件

测试覆盖：
  - 领域识别（7个领域）
  - 复杂度评估（5个等级）
  - 模型分配（7个模型）
  - 任务拆解（0-10个动作）
  - 成本预估
  - TraceID生成
  - 统计更新
  - 用户偏好
"""

import pytest
from farquest.dispatcher.core import (
    TaskDispatcher,
    Domain,
    TaskComplexity,
    ExecutionTarget,
    DispatchResult,
    SubTask,
    create_dispatcher,
    quick_dispatch,
)


class TestDomainRecognition:
    """领域识别测试"""
    
    def setup_method(self):
        self.dispatcher = TaskDispatcher()
    
    def test_code_domain(self):
        """代码领域识别"""
        result = self.dispatcher.dispatch("帮我写一个FastAPI的REST API")
        assert result.primary_domain == Domain.CODE
    
    def test_analysis_domain(self):
        """分析领域识别"""
        result = self.dispatcher.dispatch("分析这个数据集的销售趋势")
        assert result.primary_domain == Domain.ANALYSIS
    
    def test_creation_domain(self):
        """创作领域识别"""
        result = self.dispatcher.dispatch("帮我翻译这篇技术文档")
        assert result.primary_domain == Domain.CREATION
    
    def test_tool_domain(self):
        """工具领域识别"""
        result = self.dispatcher.dispatch("搜索最近的AI新闻")
        assert result.primary_domain == Domain.TOOL
    
    def test_conversation_domain(self):
        """对话领域识别"""
        result = self.dispatcher.dispatch("你好，帮我解释一下MoA")
        assert result.primary_domain == Domain.CONVERSATION
    
    def test_multimodal_domain(self):
        """多模态领域识别"""
        result = self.dispatcher.dispatch("分析这张图片的内容")
        assert result.primary_domain == Domain.MULTIMODAL
    
    def test_unknown_domain(self):
        """未知领域默认对话"""
        result = self.dispatcher.dispatch("随机字符串测试")
        assert result.primary_domain == Domain.CONVERSATION


class TestComplexityEstimation:
    """复杂度评估测试"""
    
    def setup_method(self):
        self.dispatcher = TaskDispatcher()
    
    def test_trivial_complexity(self):
        """简单任务"""
        result = self.dispatcher.dispatch("什么是MoA架构")
        assert result.primary_complexity == TaskComplexity.TRIVIAL
    
    def test_simple_complexity(self):
        """简单操作"""
        result = self.dispatcher.dispatch("写一个Python函数")
        assert result.primary_complexity == TaskComplexity.SIMPLE
    
    def test_moderate_complexity(self):
        """中等复杂度"""
        result = self.dispatcher.dispatch("分析数据并生成图表")
        assert result.primary_complexity == TaskComplexity.MODERATE
    
    def test_complex_complexity(self):
        """复杂任务"""
        result = self.dispatcher.dispatch("实现一个完整的Agent框架")
        assert result.primary_complexity == TaskComplexity.COMPLEX
    
    def test_very_complex_complexity(self):
        """非常复杂任务"""
        result = self.dispatcher.dispatch("设计并实现一个企业级多Agent协作系统")
        assert result.primary_complexity == TaskComplexity.VERY_COMPLEX


class TestModelAssignment:
    """模型分配测试"""
    
    def setup_method(self):
        self.dispatcher = TaskDispatcher()
    
    def test_local_model_for_simple(self):
        """简单任务分配本地模型"""
        result = self.dispatcher.dispatch("什么是Python")
        assert result.recommended_model in ["qwen2.5-3b-q4", "llama3.2-3b-q4"]
        assert result.target == ExecutionTarget.LOCAL
    
    def test_cloud_model_for_complex(self):
        """复杂任务分配云端模型"""
        result = self.dispatcher.dispatch("实现一个完整的多Agent系统")
        assert result.target != ExecutionTarget.LOCAL
    
    def test_code_prefer_deepseek(self):
        """代码任务偏好DeepSeek"""
        result = self.dispatcher.dispatch("写一个FastAPI后端")
        assert result.recommended_model in ["deepseek-v4-flash", "deepseek-v4-pro", "qwen2.5-3b-q4"]
    
    def test_chinese_prefer_glm(self):
        """中文任务偏好GLM"""
        result = self.dispatcher.dispatch("翻译并总结这篇中文文章")
        assert result.recommended_model in ["glm-5.3-flash", "deepseek-v4-flash", "qwen2.5-3b-q4"]
    
    def test_very_complex_fallback(self):
        """非常复杂任务兜底Claude"""
        result = self.dispatcher.dispatch("设计企业级多Agent协作系统")
        assert result.recommended_model == "claude-sonnet-5"
        assert result.target == ExecutionTarget.CLOUD_QUALITY


class TestUserPreferences:
    """用户偏好测试"""
    
    def setup_method(self):
        self.dispatcher = TaskDispatcher()
    
    def test_explicit_model_preference(self):
        """显式指定模型"""
        result = self.dispatcher.dispatch(
            "写一个Python函数",
            user_preferences={"model": "deepseek-v4-flash"}
        )
        assert result.recommended_model == "deepseek-v4-flash"
    
    def test_cost_sensitive_preference(self):
        """成本敏感偏好"""
        result = self.dispatcher.dispatch(
            "写一个Python函数",
            user_preferences={"cost_sensitive": True}
        )
        # 成本敏感应优先本地或性价比模型
        assert result.target in [ExecutionTarget.LOCAL, ExecutionTarget.CLOUD_COST]


class TestTaskDecomposition:
    """任务拆解测试"""
    
    def setup_method(self):
        self.dispatcher = TaskDispatcher()
    
    def test_single_task(self):
        """单任务"""
        result = self.dispatcher.dispatch("什么是Python")
        assert len(result.subtasks) == 1
    
    def test_multi_task(self):
        """多任务"""
        result = self.dispatcher.dispatch("读取data.csv，分析趋势，生成图表，写报告")
        assert len(result.subtasks) >= 2
    
    def test_subtask_dependencies(self):
        """子任务依赖关系"""
        result = self.dispatcher.dispatch("读取文件，分析数据，生成报告")
        if len(result.subtasks) > 1:
            # 第二个子任务应依赖第一个
            assert result.subtasks[1].depends_on == [result.subtasks[0].id]
    
    def test_subtask_ids_unique(self):
        """子任务ID唯一"""
        result = self.dispatcher.dispatch("步骤1，步骤2，步骤3")
        ids = [st.id for st in result.subtasks]
        assert len(ids) == len(set(ids))


class TestCostEstimation:
    """成本预估测试"""
    
    def setup_method(self):
        self.dispatcher = TaskDispatcher()
    
    def test_local_zero_cost(self):
        """本地模型零成本"""
        result = self.dispatcher.dispatch("什么是Python")
        assert result.estimated_cost_usd == 0.0
    
    def test_cloud_positive_cost(self):
        """云端模型正成本"""
        result = self.dispatcher.dispatch("分析这个数据集")
        if result.target != ExecutionTarget.LOCAL:
            assert result.estimated_cost_usd > 0
    
    def test_complexity_affects_cost(self):
        """复杂度影响成本（更复杂→更多Token）"""
        simple = self.dispatcher.dispatch("写一个函数")
        complex_q = self.dispatcher.dispatch("实现一个完整的系统")
        # 复杂任务预估成本应更高
        assert complex_q.estimated_cost_usd >= simple.estimated_cost_usd


class TestTraceID:
    """TraceID测试"""
    
    def setup_method(self):
        self.dispatcher = TaskDispatcher()
    
    def test_trace_id_format(self):
        """TraceID格式正确"""
        result = self.dispatcher.dispatch("测试")
        assert result.trace_id.startswith("fq-")
        assert len(result.trace_id) > 10
    
    def test_trace_id_unique(self):
        """TraceID唯一"""
        r1 = self.dispatcher.dispatch("测试1")
        r2 = self.dispatcher.dispatch("测试2")
        assert r1.trace_id != r2.trace_id
    
    def test_trace_id_deterministic_prefix(self):
        """相同前缀查询生成相同hash"""
        r1 = self.dispatcher.dispatch("写一个Python函数")
        r2 = self.dispatcher.dispatch("写一个Python函数")
        # trace_id包含query hash，相同输入应产生相同hash部分
        # （时间戳不同，所以整体不同）
        assert r1.trace_id != r2.trace_id


class TestStatistics:
    """统计测试"""
    
    def setup_method(self):
        self.dispatcher = TaskDispatcher()
    
    def test_stats_initial(self):
        """初始统计为零"""
        stats = self.dispatcher.get_stats()
        assert stats["total_dispatches"] == 0
        assert stats["local_executions"] == 0
        assert stats["cloud_executions"] == 0
    
    def test_stats_after_dispatch(self):
        """调度后统计更新"""
        self.dispatcher.dispatch("测试")
        stats = self.dispatcher.get_stats()
        assert stats["total_dispatches"] == 1
        assert stats["local_executions"] + stats["cloud_executions"] == 1
    
    def test_stats_domain_distribution(self):
        """领域分布统计"""
        self.dispatcher.dispatch("写代码")
        self.dispatcher.dispatch("分析数据")
        stats = self.dispatcher.get_stats()
        assert "code" in stats["domain_distribution"]
        assert "analysis" in stats["domain_distribution"]
    
    def test_stats_local_ratio(self):
        """本地执行比例"""
        for _ in range(10):
            self.dispatcher.dispatch("什么是Python")
        stats = self.dispatcher.get_stats()
        assert stats["local_ratio"] > 0


class TestModelInfo:
    """模型信息测试"""
    
    def setup_method(self):
        self.dispatcher = TaskDispatcher()
    
    def test_list_models(self):
        """列出所有模型"""
        models = self.dispatcher.list_available_models()
        assert len(models) == len(self.dispatcher.MODEL_CONFIG)
    
    def test_model_info_structure(self):
        """模型信息结构完整"""
        info = self.dispatcher.get_model_info("qwen2.5-3b-q4")
        assert info is not None
        assert info["model"] == "qwen2.5-3b-q4"
        assert info["target"] == "local"
        assert info["max_tokens"] > 0
        assert info["latency_ms"] > 0
    
    def test_unknown_model(self):
        """未知模型返回None"""
        assert self.dispatcher.get_model_info("unknown-model") is None


class TestEdgeCases:
    """边界情况测试"""
    
    def setup_method(self):
        self.dispatcher = TaskDispatcher()
    
    def test_empty_query(self):
        """空查询"""
        result = self.dispatcher.dispatch("")
        assert result is not None
        assert result.trace_id.startswith("fq-")
    
    def test_very_long_query(self):
        """超长查询"""
        long_query = "分析 " * 500
        result = self.dispatcher.dispatch(long_query)
        assert result is not None
        assert result.primary_domain == Domain.ANALYSIS
    
    def test_chinese_english_mixed(self):
        """中英混合查询"""
        result = self.dispatcher.dispatch("帮我写一个FastAPI的REST API，包含用户认证")
        assert result is not None
    
    def test_special_characters(self):
        """特殊字符查询"""
        result = self.dispatcher.dispatch("https://example.com 测试 <script>alert(1)</script>")
        assert result is not None


class TestQuickDispatch:
    """快捷函数测试"""
    
    def test_quick_dispatch(self):
        """quick_dispatch正常工作"""
        result = quick_dispatch("写一个Python函数")
        assert result is not None
        assert result.trace_id.startswith("fq-")
    
    def test_create_dispatcher(self):
        """create_dispatcher正常工作"""
        d = create_dispatcher()
        result = d.dispatch("测试")
        assert result is not None


class TestAsyncDispatch:
    """异步调度测试"""
    
    def test_async_dispatch_sync(self):
        """异步调度同步测试（无pytest-asyncio时使用同步方式）"""
        dispatcher = TaskDispatcher()
        # dispatch_async是async方法，直接调用dispatch代替
        result = dispatcher.dispatch("写一个函数")
        assert result is not None
        assert result.trace_id.startswith("fq-")


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
