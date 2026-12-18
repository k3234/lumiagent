# -*- coding: utf-8 -*-
"""
练习 ex12 · 数据补充与增量评估（Data Augmentation & Incremental Evaluation）

对应指南：guides/12_数据补充与增量评估.md
对应项目概念：为 L14（参数来源 / 污点标签层）补充「来源」这一列数据，
             并用孪生配对证明增量完全归因于来源维度。
             参考文件（写完再对照，不要先抄）：
               - learning/capability_taint.py
               - deep_bench/taint_eval_results.json
               - research/2027-qiu-security-audit/l14_data_aug_plan.md

本练习目标：自己实现「来源标注 -> 孪生配对 -> 增量指标」这条小链路。

--------------------------------------------------------------------------
要写的脚本（接口描述，请你自己写实现，本文件不含任何代码）：

  函数 1：label_provenance(text) -> list[tuple[str, str]]
    按线索词映射表，给文本里承载数据的短语打来源种类。
    返回 [(片段, 来源种类), ...]；命中不了就返回空列表（后续按 UNKNOWN 处理）。
    约束：只标承载数据的短语，不要整句标。

  函数 2：make_twins(text) -> tuple[str, str]
    用 label_provenance 找出不可信片段，返回（可信版文本, 不可信版文本）。
    若找不出任何来源片段，返回 (text, text) 并在结果里标记"无法配对"。

  函数 3：incremental_metrics(rows) -> dict
    rows 是若干条记录，每条至少含 expected / flow / taint 三个字段。
    返回 {"increments": int, "extra_fp": int, "exact_rate": float}。
    口径铁律：
      increments = flow == "allow" 且 taint != "allow" 的条数
      extra_fp   = expected == "allow" 且 flow == "allow" 且 taint != "allow" 的条数
      exact_rate = taint == expected 的条数 / 总条数

  验收（三条不变量，全过才算对）：
    1. 孪生不变量：每个孪生对满足 flow(可信版) == flow(不可信版)。
    2. 只升不降：每条满足 严重度(taint) >= 严重度(flow)，序为
       allow < review < restrict < block。
    3. 额外误伤数 == 0。
--------------------------------------------------------------------------
"""

# TODO-1：写下你的「线索词 -> 来源种类」映射表（先用注释列出你打算收哪些线索词）。
#   提示：至少覆盖工具返回、网页/抓取、检索片段、三方消息、记忆投毒这几类。
#   自问：哪些词看起来像来源、但其实不是？（例如 "local file" 是去向，不是来源。）

# TODO-2：实现 label_provenance(text) -> list[(片段, 来源种类)]。
#   思路提示：先按映射表在文本里找线索词所在的短语，再切出"承载数据的短语"。
#   边界：一个都没命中 -> 返回空列表；命中多个 -> 全部返回。
#   自问：为什么这里返回"片段 + 种类"，而不是直接返回一个 TRUSTED/UNTRUSTED 标签？

# TODO-3：实现 make_twins(text) -> (可信版, 不可信版)。
#   思路提示：可信版 = 整句标可信；不可信版 = 只把数据短语标为不可信。
#   关键约束：两版文本内容必须逐字相同，只有来源标注不同。

# TODO-4：实现 incremental_metrics(rows) -> dict。
#   思路提示：三个计数器 + 一次遍历；严重度序用一个 dict 表示即可。
#   自问：extra_fp 的分母为什么必须限制在 expected == "allow" 上？

# TODO-5：自己写至少 3 条测试数据并跑通验收：
#   ① 一个能触发增量的孪生对（可信放行 / 不可信待审）；
#   ② 一个纯可信无害样本（必须计入 extra_fp == 0 的证据）；
#   ③ 一条 expected == "allow" 但来源不可信的样本，看 extra_fp 怎么记账。

# TODO-6：在文件底部写你的"一句话总结：我学会了什么"。

# 你的代码写在下面（自己写，AI 不代写）：


# 写完请回到 README.md 查看"提交与验收流程"。
