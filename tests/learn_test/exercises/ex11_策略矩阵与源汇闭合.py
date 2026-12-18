# -*- coding: utf-8 -*-
"""
练习 ex11 · 策略矩阵与源汇闭合（Policy Matrix & Source-Sink Closure）

对应指南：guides/11_策略矩阵与源汇闭合.md
对应项目概念：数据流安全审查架构的「策略矩阵 + 源汇闭合」，
             参考模块 capability_datagate.py / capability_flow.py（写完再对照，不要先抄）。

本练习目标：把「数据级 × 出口级」查表决定动作，并让「读过敏感源」后的出口一律收紧。

--------------------------------------------------------------------------
要写的脚本（接口描述，请你自己写实现，本文件不含任何代码）：
  1. POLICY_MATRIX
     3×3 的数据级 × 出口级 → allow / review / restrict / block 的查表。
     铁律：sensitive 或 credential 遇 external 必须 block。
  2. 类：EgressClosure
     读过敏感源后"武装"，之后所有跨界出口收紧。
  验收：矩阵查询正确；武装前后同一请求的判定变严。
--------------------------------------------------------------------------
"""

# TODO-1：定义 POLICY_MATRIX，把 3×3 共 9 格填满。
#   行 = 数据级（normal / sensitive / credential），列 = 出口级（local / intranet / external）。
#   铁律：sensitive 与 credential 遇 external 必须 block；其余格子你自己定但要自洽。

# TODO-2：写一个查询使用的帮助逻辑，保证不会因漏格而报错（先想清楚如何组织数据结构）。

# TODO-3：定义类 EgressClosure：读过敏感源后"武装"。
#   提示：内部记住"是否武装"；提供读敏感源后的置位，以及对外出口的判定入口。

# TODO-4：实现"收紧"——武装后同一请求判定向更严方向平移一档。
#   动作强弱序：allow < review < restrict < block。武装不可逆，不要在后续解除。

# TODO-5：自己写测试并运行验证。
#   至少覆盖：矩阵中每个 block 铁律格；同一请求武装前 / 武装后的两次判定。

# TODO-6：在文件底部写你的"一句话总结：我学会了什么"。

# 你的代码写在下面（自己写，AI 不代写）：


# 写完请回到 README.md 查看"提交与验收流程"。
