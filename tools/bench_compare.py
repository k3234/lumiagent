"""External reference matrix: our measured numbers against public agent baselines.

External numbers come from public posts and are marked as UNVERIFIED; they are used
only as an order-of-magnitude reference, never as proof of our own quality.
"""

import csv

OUT = "experiments/model/hermes_bench_compare.csv"

# Ours: measured in this repo (orchestration probe, 3 tasks, qwen2.5:7b, local CPU).
OURS = {"tasks": 3, "passed": 3, "mean_latency_s": 22.33, "cost_per_task": None}

# External: Microsoft open-source agents and Hermes Index leaderboard. UNVERIFIED.
EXTERNAL = [
    {
        "name": "Microsoft Agent Framework 1.0（Python/.NET）",
        "quality_note": "图工作流 + 多智能体 + 人工介入；未公开统一得分",
        "cost_note": "未公开 $/任务",
        "latency_note": "未公开",
        "verified": "no",
    },
    {
        "name": "Orchard（Microsoft Research）",
        "quality_note": "面向可扩展智能体研究的开源框架（环境服务）",
        "cost_note": "无统一 $/任务 口径",
        "latency_note": "未公开",
        "verified": "no",
    },
    {
        "name": "Freehand (MSRA)",
        "quality_note": "比官方 harness 平均 +5.1% 得分",
        "cost_note": "单任务成本比官方 harness 低 49%",
        "latency_note": "同机复测最快",
        "verified": "no",
    },
    {
        "name": "Hermes Agent + Opus 5.5",
        "quality_note": "63.31 分（Hermes Index 均分）",
        "cost_note": "$4.99/任务",
        "latency_note": "未公开",
        "verified": "no",
    },
    {
        "name": "Hermes Agent + GPT 6.1 Sol",
        "quality_note": "57.09 分",
        "cost_note": "$1.19/任务",
        "latency_note": "未公开",
        "verified": "no",
    },
]


def main():
    rows = []
    rows.append(
        {
            "dimension": "ours_measured",
            "ours": f"{OURS['passed']}/{OURS['tasks']} 契约通过, 平均 {OURS['mean_latency_s']} s",
            "reference": "",
            "gap": "成本口径缺失（无真实 token 计量）",
            "action": "补 token 计量后再比 $/任务",
        }
    )
    for item in EXTERNAL:
        rows.append(
            {
                "dimension": item["name"],
                "ours": f"质量 {OURS['passed']}/{OURS['tasks']}；延迟 {OURS['mean_latency_s']} s；成本未知",
                "reference": f"{item['quality_note']}；{item['cost_note']}；{item['latency_note']}",
                "gap": "无可比得分与 $/任务",
                "action": "先统一指标：得分/任务 与 $/任务",
            }
        )
    rows.append(
        {
            "dimension": "process_reuse_measured",
            "ours": "排版任务：首轮 4 次模型调用 / 18.9 s；次轮 0 次调用 / 0.04 s；两次契约均通过",
            "reference": "自建 plan → execute → judge → reuse 流程（本地 7b）",
            "gap": "样本 1 个任务；跨任务泛化未测",
            "action": "扩到 5 个任务并记录失败率",
        }
    )
    rows.append(
        {
            "dimension": "adoption_check",
            "ours": "缺外界指标（本次补齐为矩阵）",
            "reference": "公开榜单以“得分 + $/任务”双指标发布",
            "gap": "单指标（只看质量或只看延迟）会虚高",
            "action": "双指标同时报，缺一即为未完成",
        }
    )
    with open(OUT, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=["dimension", "ours", "reference", "gap", "action"])
        writer.writeheader()
        writer.writerows(rows)
    for row in rows:
        print(row["dimension"], "|", row["gap"])


if __name__ == "__main__":
    main()
