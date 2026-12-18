# -*- coding: utf-8 -*-
"""
练习 ex10 · 数据与出口分级（Data & Egress Classification）

对应指南：guides/10_数据与出口分级.md
对应项目概念：数据流安全审查架构中的「数据门」，
             参考模块 capability_datagate.py（写完再对照，不要先抄）。

本练习目标：给"什么数据"和"往哪去"各打一个标签，作为策略矩阵的输入。

--------------------------------------------------------------------------
要写的脚本（接口描述，请你自己写实现，本文件不含任何代码）：
  函数 1：classify_data(tokens) -> str
    返回 normal / sensitive / credential 三档之一。
  函数 2：classify_egress(tokens) -> str
    返回 local / intranet / external 三档之一。
  验收：含 credential / token 判为 credential；含 remote / http 判为 external。
--------------------------------------------------------------------------
"""

# TODO-1：先列出两个关键词表（数据侧 / 出口侧），并在注释里说明各档的代表词。
#   数据侧示例：credential / token 之类；出口侧示例：remote / http 之类。

# TODO-2：实现 classify_data(tokens)，返回 normal / sensitive / credential。
#   先统一小写再比对，避免大小写漏判。

# TODO-3：实现 classify_egress(tokens)，返回 local / intranet / external。

# TODO-4：定优先级——一个输入可能同时命中多档，先想清楚谁优先。
#   本练习约定：数据按「最敏感优先」，出口按「最外优先」。什么都没命中则返回默认档。

# TODO-5：自己写测试并运行验证。
#   至少覆盖：含 token 的输入、含 http 的输入、以及同时含 token 和 http 的输入。

# TODO-6：在文件底部写你的"一句话总结：我学会了什么"。

# 你的代码写在下面（自己写，AI 不代写）：


# 写完请回到 README.md 查看"提交与验收流程"。
