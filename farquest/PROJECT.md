# 项目卡片：farquest（网关判定链）

- 线：G / F 线
- 入口：farquest/mcp_server.py；统一入口 GuardPipeline.check()
- 自有文件：farquest/**
- 只读依赖：rules/training-constitution.md
- 对外接口：check(request, context) -> Verdict；MCP tools guard_check / guard_stats / guard_mark
- 可迁移：是。纯标准库实现，无第三方依赖
- 关键词：网关、护栏、判定、MCP、脱敏、事件流、审计
- 约束：仅 G / F 线可写
