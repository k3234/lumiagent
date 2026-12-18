# 项目卡片：yuanheng（元衡内核）

- 线：内核线
- 入口：yuanheng/cli.py；服务 yuanheng/server.py
- 自有文件：yuanheng/**
- 只读依赖：farquest/（网关判定）、rules/（规范）
- 对外接口：YuanHengAgent.process()、server.build_server()、task_pipeline.build_plan()/execute_plan()
- 可迁移：是。复制 yuanheng/ 即可独立运行；外部条件走 models.json（不入库）与环境变量
- 关键词：agent、内核、路由、预算拆解、编排、引擎、记忆、网关
- 约束：仅内核线可写，其他线只读引用
