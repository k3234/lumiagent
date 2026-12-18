"""yuanheng/model_pool.py — 模型池漏斗（独立模块）

职责：只做"硬约束淘汰 + 软指标排序"，不做意图识别与文本匹配。
从 router.py 拆出，避免路由逻辑与模型池策略互相牵连；
orchestrator 与 CLI /pool 共用同一套口径。
"""

__version__ = "0.2.1"  # 2026-12-17：云端 cost=0 视为未知，避免与免费本地模型并列

# 没填单价不能当成免费：按 0.01 元/1k token 保守估计，避免 DIY 新模型直接排第一
UNKNOWN_COST_PER_1K = 0.01

# 隐私档：数字越小越封闭。未声明 privacy 时按 type 推导（本地→local，云端→cloud_low）
PRIVACY_RANK = {"local": 0, "cloud_low": 1, "cloud_high": 2}

# 数据分级决定"最高能用到哪一档"；未知分级取 0（fail-closed，只准本地）
DATA_CAP = {"secret": 0, "internal": 1, "public": 2}

# 没测过失败率的模型不能当成 0 失败：先按 50% 罚分，避免"没测过 = 最好"
UNMEASURED_FAIL_RATE = 0.5


def privacy_of(model):
    """取模型的隐私档：显式 privacy 优先，否则按 type 推导（宁可判得更严）"""
    declared = model.get("privacy")
    if declared:
        return declared
    return "local" if model.get("type") == "local" else "cloud_low"


def score_model(model, fail_rates=None):
    """软指标打分：分越低越优（成本为主，失败率为辅）

    价格-币种换算不在本模块做：`cost_per_1k` 只当同一口径的内部数值用，
    真实价格与汇率后续由独立的联网模块拉取后再折算。
    """
    fail_rates = fail_rates or {}

    # 实测优先：真实调用统计比手填的 p_fail 可信
    p_fail = fail_rates.get(model.get("name"))
    if p_fail is None:
        p_fail = model.get("p_fail")
    if p_fail is None:
        p_fail = UNMEASURED_FAIL_RATE

    cost = model.get("cost_per_1k")
    if cost is None or (cost == 0 and model.get("type") != "local"):
        # 本地免费是真 0；云端填 0 只说明没计量，按未知单价保守估计
        cost = UNKNOWN_COST_PER_1K
    return cost * 100 + p_fail * 50


def rank_models(models, need_local=False, vram_mb=None, fail_rates=None,
                data_class=None):
    """模型池四层漏斗：硬约束只淘汰，软指标只排序

    第 0 层 数据分级（secret / internal / public）
    第 1 层 数据安全（need_local）
    第 2 层 设备可行（vram_mb，按 80% 预算）
    第 3 层 成本-失败率排序

    Args:
        models: 模型配置列表
        need_local: True 时只保留本地模型（数据不出境）
        vram_mb: 可用显存（MB）；None 表示不启用设备约束
        fail_rates: 实测失败率 {模型名: 0~1}；给了就优先于配置里的 p_fail
        data_class: secret / internal / public；None 表示不启用；未知按 secret
    Returns:
        排好序的模型列表（最优在前）；空列表表示过滤后无可用模型
    """
    pool = list(models)

    # 同名条目只保留第一条：手工复制或重复导入不应重复占位
    seen, unique = set(), []
    for model in pool:
        name = model.get("name")
        if name:
            key = name.lower()
            if key in seen:
                continue
            seen.add(key)
        unique.append(model)
    pool = unique

    # 第 0 层：数据分级（硬过滤）
    # 与第 1 层分工：need_local 是调用方点名"必须本地"；
    # data_class 是按数据敏感度推"最高能到哪一档"，两者可叠加。
    if data_class is not None:
        cap = DATA_CAP.get(data_class, 0)  # 未知分级按最严
        pool = [m for m in pool if PRIVACY_RANK.get(privacy_of(m), 2) <= cap]

    # 第 1 层：数据安全（硬过滤）—— 要求本地时，云端一律出局
    if need_local:
        pool = [m for m in pool if m.get("type") == "local"]

    # 第 2 层：设备可行（硬过滤）—— 只准用 80%，留 20% 给运行时增长
    # 那 20% 不是浪费：KV cache、激活值、CUDA 上下文、显存碎片都会随对话变长而涨，
    # 占满 100% 时会在生成过程中 OOM
    if vram_mb is not None:
        budget = vram_mb * 0.8
        # footprint 缺失或为 0 不能当成"不占显存"：显存闸门下按不可行处理（fail-closed）
        pool = [m for m in pool if 0 < m.get("footprint_mb", 0) <= budget]

    # 第 3 层：软指标排序（只排序不淘汰）
    return sorted(pool, key=lambda m: score_model(m, fail_rates))
