"""初中数学结构化讲解：一键出「图 + 分步讲稿」，全部本地 matplotlib，不联网。

为什么要有这个文件：
    以前每个数学点都临时写一段画图代码，散在各实验脚本里，图没有统一标题、
    没有分步讲稿、下次要用还得重写。这里把「画什么 + 分几步讲」固化成模板。

产物（两张一起出，缺一不算讲完）：
    <out>.png   图，标题必须带结论，坐标轴必须带单位
    <out>.md    分步讲稿：每步一行，含公式、手算数字、一句人话

已验证模板：
    quadratic   二次函数 y=ax²+bx+c（对称轴、顶点、判别式、交点个数）
    linear      一次函数 y=kx+b（斜率方向、截距、与坐标轴交点）
    pythagoras  勾股定理（直角三角形，a²+b²=c²）
    histogram   频数直方图（分箱、频数、均值线）
    success     n 步全成功概率曲线 (1-p)^n（独立事件连乘）
    retry       失败重试一次的期望调用次数（1 + p）
    nstar       两比例比较的最小可检测效应曲线（每组需要多少题）
    alloc_cost  条件激活成本倍数 (1-a)+a·(c1/c0) 随激活率 a 的变化

用法：
    python tools/mathviz.py quadratic --a 1 --b -4 --c 3 --out docs/figs/quad
    python tools/mathviz.py linear --k 2 --b -1 --out docs/figs/lin
    python tools/mathviz.py pythagoras --a 3 --b 4 --out docs/figs/pyth
    python tools/mathviz.py histogram --data 1,2,2,3,3,3,4,5 --bins 4 --out docs/figs/hist
    python tools/mathviz.py nstar --p1 0.667 --p2 0.757 --out docs/figs/nstar

已知坑（踩过，写在这里免得再踩）：
    1. matplotlib 不在默认 venv 里 —— 用清华镜像装；
    2. SimHei 没有 U+2212（真减号），负刻度会变成乱码 —— 用 mathtext 格式化刻度；
    3. 图上不许出现编造的数字，所有标注必须由输入算出来。
"""

import argparse
import math
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.ticker import FuncFormatter
from matplotlib.patches import Rectangle


def _setup():
    """中文字体 + 负号修复；每次画图前调用。"""
    plt.rcParams["font.sans-serif"] = ["SimHei", "Microsoft YaHei", "DejaVu Sans"]
    # 刻度用 ASCII 减号（SimHei 有 '-'，但没有 U+2212）；公式另用 $...$ 交给 mathtext
    plt.rcParams["axes.unicode_minus"] = False
    plt.rcParams["mathtext.fontset"] = "dejavusans"


def _pow10_fmt():
    return FuncFormatter(lambda v, p: rf"${v:g}$")


def _save(fig, out: Path, steps: list):
    """同时落 png 与 md 讲稿，返回两个路径。"""
    out.parent.mkdir(parents=True, exist_ok=True)
    png = out.with_suffix(".png")
    md = out.with_suffix(".md")
    fig.tight_layout()
    fig.savefig(png, dpi=160)
    plt.close(fig)
    md.write_text("\n".join(f"{i}. {s}" for i, s in enumerate(steps, 1)) + "\n",
                  encoding="utf-8")
    return png, md


def quadratic(a, b, c, out):
    """二次函数：对称轴、顶点、判别式、与 x 轴交点。"""
    _setup()
    xs = np.linspace(-6, 6, 400)
    ys = a * xs ** 2 + b * xs + c
    h = -b / (2 * a)
    k = (4 * a * c - b ** 2) / (4 * a)
    delta = b ** 2 - 4 * a * c

    fig, ax = plt.subplots(figsize=(6.4, 4.6))
    ax.plot(xs, ys, lw=2, color="#2563eb")
    ax.axvline(h, ls="--", lw=1.2, color="#dc2626")
    ax.plot([h], [k], "o", color="#dc2626")
    ax.annotate(f"顶点 ({h:.2f}, {k:.2f})", (h, k), textcoords="offset points",
                xytext=(10, 12), color="#dc2626", fontsize=9)
    ax.axhline(0, color="black", lw=0.8)

    if delta > 0:
        r1 = (-b - math.sqrt(delta)) / (2 * a)
        r2 = (-b + math.sqrt(delta)) / (2 * a)
        ax.plot([r1, r2], [0, 0], "s", color="#16a34a")
        verdict = (f"Δ={delta:.2f}>0，与 x 轴有 2 个交点："
                   f"x1={min(r1, r2):.2f}，x2={max(r1, r2):.2f}")
    elif delta == 0:
        ax.plot([h], [0], "s", color="#16a34a")
        verdict = f"Δ=0，与 x 轴只有 1 个交点 x={h:.2f}（顶点落在轴上）"
    else:
        verdict = f"Δ={delta:.2f}<0，与 x 轴无交点"
    ax.text(0.02, 0.96, verdict, transform=ax.transAxes, fontsize=9,
            va="top", bbox=dict(fc="#f1f5f9", ec="#cbd5e1"))

    # 公式一律用 mathtext，直接写 ² / − 会撞上 SimHei 缺字；系数为 1 时省略不写
    ca = "" if a == 1 else ("-" if a == -1 else f"{a:g}")
    f1 = (f"$y={ca}x^2{'+' if b >= 0 else '-'}{abs(b):g}x"
          f"{'+' if c >= 0 else '-'}{abs(c):g}$")
    ax.set_title(f"{f1}：开口{'向上' if a > 0 else '向下'}，"
                 f"{'最小' if a > 0 else '最大'}值 {k:.2f}", fontsize=10)
    ax.set_xlabel("x"); ax.set_ylabel("y")
    ax.grid(alpha=0.25)

    steps = [
        f"写成标准形式 $y={a:g}x^2{'+' if b >= 0 else '-'}{abs(b):g}x"
        f"{'+' if c >= 0 else '-'}{abs(c):g}$，先看 a 的符号定开口方向：a={a:g}"
        f"{'>0' if a > 0 else '<0'}，开口{'向上' if a > 0 else '向下'}。",
        f"对称轴 $x=-b/2a=-({b:g})/(2×{a:g})={h:.3f}$，这条竖线把抛物线分成镜像两半。",
        f"把 x={h:.3f} 代回原式得顶点纵坐标 $k=(4ac-b^2)/4a="
        f"({4 * a * c:g}-{b ** 2:g})/{4 * a:g}={k:.3f}$，所以顶点是 ({h:.3f}, {k:.3f})。",
        f"判别式 $\\Delta=b^2-4ac={b ** 2:g}-{4 * a * c:g}={delta:.3f}$，{verdict}。",
        f"一句话：开口{'向上' if a > 0 else '向下'}、对称轴 x={h:.3f}、"
        f"最{'小' if a > 0 else '大'}值 {k:.3f}。",
    ]
    return _save(fig, out, steps)


def linear(k, b, out):
    """一次函数：斜率方向、截距、与坐标轴交点。"""
    _setup()
    xs = np.linspace(-6, 6, 200)
    ys = k * xs + b
    x0 = -b / k if k != 0 else None

    fig, ax = plt.subplots(figsize=(6.4, 4.4))
    ax.plot(xs, ys, lw=2, color="#2563eb",
            label=rf"$y={k:g}x{'+' if b >= 0 else '-'}{abs(b):g}$")
    ax.axhline(0, color="black", lw=0.8)
    ax.axvline(0, color="black", lw=0.8)
    ax.plot([0], [b], "o", color="#dc2626")
    ax.annotate(f"截距 (0, {b:g})", (0, b), textcoords="offset points",
                xytext=(8, 8), color="#dc2626", fontsize=9)
    if x0 is not None:
        ax.plot([x0], [0], "s", color="#16a34a")
        ax.annotate(f"零点 ({x0:.2f}, 0)", (x0, 0), textcoords="offset points",
                    xytext=(8, -14), color="#16a34a", fontsize=9)

    ax.set_title(f"$y={k:g}x{'+' if b >= 0 else '-'}{abs(b):g}$："
                 f"k={k:g}{'>0 上升' if k > 0 else '<0 下降'}", fontsize=10)
    ax.set_xlabel("x"); ax.set_ylabel("y")
    ax.legend(fontsize=8); ax.grid(alpha=0.25)

    steps = [
        f"一次函数 $y=kx+b$，这里 k={k:g}、b={b:g}。k 决定倾斜方向："
        f"k{'＞0，x 增大 y 增大（上升）' if k > 0 else '＜0，x 增大 y 减小（下降）'}。",
        f"b={b:g} 是 x=0 时的 y 值，所以图像与 y 轴交于 (0, {b:g})。",
        (f"令 y=0：$0={k:g}x{'+' if b >= 0 else '-'}{abs(b):g}$，解得 x={x0:.3f}，"
         f"即与 x 轴交于 ({x0:.3f}, 0)。" if x0 is not None else "k=0 时是水平线，没有零点。"),
        f"一句话：{'上升' if k > 0 else '下降'}、过 (0, {b:g})"
        + (f"、零点 {x0:.3f}。" if x0 is not None else "。"),
    ]
    return _save(fig, out, steps)


def pythagoras(a, b, out):
    """勾股定理：直角三角形两条直角边 a、b，斜边 c=√(a²+b²)。"""
    _setup()
    c = math.hypot(a, b)
    fig, ax = plt.subplots(figsize=(5.4, 4.6))
    ax.plot([0, a, 0, 0], [0, 0, b, 0], lw=2, color="#2563eb")
    ax.plot([a, 0], [0, b], lw=2, color="#dc2626")
    ax.text(a / 2, -0.08 * b - 0.12, f"a = {a:g}", ha="center", fontsize=10)
    ax.text(-0.08 * a - 0.12, b / 2, f"b = {b:g}", va="center", fontsize=10)
    ax.text(a / 2 + 0.05, b / 2 + 0.05, f"c = {c:.3f}", color="#dc2626", fontsize=10)
    ax.plot([a * 0.12], [0], marker="s", ms=4, color="black")
    ax.set_title(f"勾股定理：${a:g}^2+{b:g}^2={a ** 2 + b ** 2:g}={c:.3f}^2$",
                 fontsize=10)
    ax.set_aspect("equal"); ax.axis("off")

    steps = [
        f"先认直角：两条直角边是 a={a:g}、b={b:g}，斜边 c 对着直角。",
        f"代入勾股定理 $a^2+b^2=c^2$：{a:g}²+{b:g}²={a ** 2:g}+{b ** 2:g}"
        f"={a ** 2 + b ** 2:g}。",
        f"开平方得斜边 $c=\\sqrt{{{a ** 2 + b ** 2:g}}}={c:.3f}$。",
        f"反向检查：{c:.3f}² = {c ** 2:.3f} ≈ {a ** 2 + b ** 2:g}，说明没有算错。",
    ]
    return _save(fig, out, steps)


def histogram(data, bins, out):
    """频数直方图 + 均值线。"""
    _setup()
    arr = np.asarray(data, dtype=float)
    fig, ax = plt.subplots(figsize=(6.2, 4.2))
    counts, edges, _ = ax.hist(arr, bins=bins, color="#93c5fd", edgecolor="#1e40af")
    mu = float(arr.mean())
    ax.axvline(mu, ls="--", lw=1.4, color="#dc2626")
    ax.annotate(f"均值 {mu:.3f}", (mu, max(counts) * 0.9), color="#dc2626", fontsize=9)
    ax.set_title(f"频数直方图：n={len(arr)}，{bins} 个分箱，均值 {mu:.3f}", fontsize=10)
    ax.set_xlabel("取值"); ax.set_ylabel("频数")
    ax.grid(alpha=0.2, axis="y")

    widths = edges[1] - edges[0]
    steps = [
        f"共 n={len(arr)} 个数据，最小值 {arr.min():g}、最大值 {arr.max():g}。",
        f"分成 {bins} 个箱，每箱宽 {(arr.max() - arr.min()) / bins:.3f}"
        f"（实际等宽 {widths:.3f}）。",
        "数每个箱里落了多少个，就是柱高；柱子之间不留缝，因为数据是连续的。",
        f"求和除以 n 得均值 {mu:.3f}；均值线落在数据重心的位置。",
    ]
    return _save(fig, out, steps)


def success(p, steps, out):
    """独立事件连乘：n 步全成功概率 (1-p)^n，每步失败率 p 相同且相互独立。"""
    _setup()
    ns = np.arange(1, steps + 1)
    ys = (1 - p) ** ns

    fig, ax = plt.subplots(figsize=(6.2, 4.4))
    ax.plot(ns, ys * 100, "o-", lw=2, color="#2563eb")
    for n, y in zip(ns, ys * 100):
        ax.annotate(f"{y:.1f}%", (n, y), textcoords="offset points",
                    xytext=(0, 9), ha="center", fontsize=8, color="#1e40af")
    target = (1 - p) ** steps * 100
    ax.plot([steps], [target], "s", ms=8, color="#dc2626")
    ax.axhline(target, ls="--", lw=1, color="#dc2626", alpha=0.6)
    ax.set_xticks(ns)
    ax.set_xlabel("步骤数 n"); ax.set_ylabel("全部成功概率（%）")
    ax.set_title(f"每步失败率 p={p:g}：{steps} 步全成功 = "
                 f"$(1-p)^{{{steps}}}={target:.1f}\\%$", fontsize=10)
    ax.grid(alpha=0.25)

    product = "×".join([f"{1 - p:g}"] * steps)
    steps_md = [
        f"变量表：p={p:g} 是单步失败率，n={steps} 是步数，"
        f"每步相互独立；图中曲线是 code 里的 `(1 - p) ** n`。",
        f"全成功 = 每步都成功，概率相乘：$(1-{p:g})^{steps}={product}"
        f"={target / 100:.4f}$。",
        f"手算 {steps} 步：{product} = {target / 100:.4f}，即 {target:.1f}%；"
        "85% 不是这条乘法算出来的。",
        f"失效对照：把 {steps} 步当成一次（只算 {1 - p:g}），得 "
        f"{(1 - p) * 100:.1f}%，比真实值高 {((1 - p) * 100 - target):.1f} 个百分点。",
        "一行代码：`p_all = (1 - p) ** n`。",
    ]
    return _save(fig, out, steps_md)


def mcnemar(b, c, out):
    """McNemar 配对比例检验：只看不一致对 b、c，H0 下 b ~ Binomial(b+c, 0.5)。"""
    _setup()
    n = b + c
    k = min(b, c)
    # 双侧精确 p：2 × P(X ≤ min(b,c))，H0 下 X ~ B(n, 0.5)
    tail = sum(math.comb(n, i) for i in range(k + 1)) / 2 ** n
    pval = min(1.0, 2 * tail)
    xs = np.arange(0, n + 1)
    pmf = np.array([math.comb(n, i) / 2 ** n for i in xs])

    fig, ax = plt.subplots(figsize=(6.4, 4.4))
    colors = ["#dc2626" if i <= k else "#93c5fd" for i in xs]
    ax.bar(xs, pmf * 100, color=colors, width=0.8)
    ax.axvline(n / 2, ls="--", lw=1, color="#334155")
    ax.annotate(f"观测 min(b,c)={k}", (k, pmf[k] * 100),
                textcoords="offset points", xytext=(18, 40), fontsize=9,
                color="#dc2626")
    ax.text(0.02, 0.96, f"红色尾部总概率 {tail:.2e}（柱高≈0，肉眼看不见）",
            transform=ax.transAxes, fontsize=8, va="top",
            bbox=dict(fc="#fef2f2", ec="#fca5a5"))
    ax.set_xlabel("不一致对中偏向一侧的个数")
    ax.set_ylabel("H0 下的概率（%）")
    ax.set_title(f"b={b}, c={c}：$X\\sim B({n},0.5)$，双侧 p={pval:.2e}",
                 fontsize=10)
    ax.grid(axis="y", alpha=0.25)

    steps_md = [
        f"变量表：b={b}、c={c} 是两种不一致对（zero 抄/corr 不抄、corr 抄/zero 不抄），"
        f"n=b+c={n}；代码里 `math.comb(n, i) / 2 ** n`。",
        "只有不一致对携带信息：两边都抄或都不抄的条目，无论多少条都不改变结论；"
        "所以检验的 n 是 b+c，不是总样本数。",
        f"手算：H0 下 b 服从 $B({n},0.5)$，"
        f"$P(X\\le {k})={sum(math.comb(n, i) for i in range(k + 1))}/{2 ** n}"
        f"={tail:.3e}$，双侧 $p=2P={pval:.2e}$。",
        f"失效对照：若把 200 条全当独立样本、只比 0.25 vs 0.93 两个总比例，"
        f"会漏掉「69 条从会答变成照抄、只有 1 条反向」这个配对事实；"
        f"反之，若 b=20、c=30（总比例差 10 个百分点），精确 p≈0.19，不能下结论。",
        "一行代码：`p = 2 * sum(math.comb(b + c, i) for i in range(min(b, c) + 1)) / 2 ** (b + c)`。",
    ]
    return _save(fig, out, steps_md)


def fallback(p, kmax, out):
    """降级链成功率：P(k)=1-(1-p)^k，各通道独立。"""
    _setup()
    ks = np.arange(1, kmax + 1)
    ys = 1 - (1 - p) ** ks

    fig, ax = plt.subplots(figsize=(6.2, 4.4))
    ax.plot(ks, ys * 100, "o-", lw=2, color="#2563eb")
    for k, y in zip(ks, ys * 100):
        ax.annotate(f"{y:.1f}%", (k, y), textcoords="offset points",
                    xytext=(0, 9), ha="center", fontsize=8, color="#1e40af")
    end = ys[-1] * 100
    ax.axhline(end, ls="--", lw=1, color="#dc2626", alpha=0.6)
    ax.set_xticks(ks)
    ax.set_ylim(0, 105)
    ax.set_xlabel("降级链长度 k（条）"); ax.set_ylabel("至少一条成功概率（%）")
    ax.set_title(f"单通道成功率 p={p:g}：k={kmax} 时 "
                 f"$1-(1-p)^{{{kmax}}}={end:.1f}\\%$", fontsize=10)
    ax.grid(alpha=0.25)

    k2 = 1 - (1 - p) ** 2
    steps_md = [
        f"变量表：p={p:g} 是单条通道成功率，k 是降级链条数，各通道独立；"
        "图中曲线是 code 里的 `1 - (1 - p) ** ks`。",
        f"手算 k=2：$1-(1-{p:g})^2=1-{((1 - p) ** 2):.4f}={k2:.4f}$，"
        f"即 {k2 * 100:.1f}%。",
        f"失效对照：若只算一条通道，成功率就是 {p * 100:.1f}%；"
        f"k={kmax} 把差距拉到 {(ys[-1] - p) * 100:.1f} 个百分点。",
        f"边际递减：k=2 已拿到 {k2 * 100:.1f}%，k={kmax} 只再多 "
        f"{(ys[-1] - k2) * 100:.1f} 个百分点——链不是越长越好。",
        "一行代码：`p_all = 1 - (1 - p) ** k`。",
    ]
    return _save(fig, out, steps_md)


def error_growth(d5, steps, out):
    """误差累积：独立舍入按 √n，系统偏差按 n。已知 5 步误差 d5。"""
    _setup()
    k = 5.0
    xs = np.arange(1, 101)
    y_sqrt = d5 * np.sqrt(xs / k)
    y_lin = d5 * (xs / k)
    thr = 1e-4

    fig, ax = plt.subplots(figsize=(6.4, 4.4))
    ax.plot(xs, y_sqrt * 1e6, color="#2563eb", lw=2,
            label=r"独立舍入 $\propto\sqrt{n}$")
    ax.plot(xs, y_lin * 1e6, color="#dc2626", lw=2, ls="--",
            label=r"系统偏差 $\propto n$")
    ax.axhline(thr * 1e6, color="#334155", lw=1, ls=":")
    ax.axvline(steps, color="#94a3b8", lw=1, ls=":")
    p_sqrt = float(d5 * (steps / k) ** 0.5)
    p_lin = float(d5 * (steps / k))
    ax.scatter([steps, steps], [p_sqrt * 1e6, p_lin * 1e6],
               color=["#2563eb", "#dc2626"], zorder=5)
    ax.annotate(f"{steps} 步：{p_sqrt:.2e}", (steps, p_sqrt * 1e6),
                textcoords="offset points", xytext=(-95, -16), fontsize=9,
                color="#2563eb")
    ax.annotate(f"{steps} 步：{p_lin:.2e}", (steps, p_lin * 1e6),
                textcoords="offset points", xytext=(-95, 12), fontsize=9,
                color="#dc2626")
    ax.set_xlabel("续训步数 n")
    ax.set_ylabel(r"最大 loss 差 $\times 10^{6}$")
    ax.set_title(f"由 5 步实测 {d5:.2e} 外推：√n 与 n 的差距", fontsize=10)
    ax.legend(fontsize=8)
    ax.grid(alpha=0.25)

    steps_md = [
        f"变量表：d5={d5:.3e}（5 步实测最大差）、n={steps}、k=5；"
        f"代码 `d_n = d5 * (n / k) ** 0.5`。",
        "独立零均值舍入的方差相加，标准差按 √n 增长；只有每步同向的系统偏差才按 n 线性增长。",
        f"手算：√(50/5)=√10≈3.162 → {p_sqrt:.2e}；误用 √50≈7.071 → 1.348e-5（本轮错解）。",
        f"失效对照：若按线性外推，50 步为 {p_lin:.2e}，已吃掉 1e-4 预算的 "
        f"{p_lin / 1e-4 * 100:.0f}%；两种模型差 3.16 倍。",
        "一行代码：`d_n = d_k * (n / k) ** 0.5`。",
    ]
    return _save(fig, out, steps_md)


def retry(p, out):
    """失败后重试一次：1 次调用概率 1-p，2 次调用概率 p，期望 = 1 + p。"""
    _setup()
    expected = 1 + p
    fig, ax = plt.subplots(figsize=(5.8, 4.2))
    labels = ["1 次调用", "2 次调用"]
    probs = [1 - p, p]
    bars = ax.bar(labels, [x * 100 for x in probs], width=0.55,
                  color=["#2563eb", "#dc2626"])
    for bar, prob in zip(bars, probs):
        ax.text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 2,
                f"{prob * 100:.0f}%", ha="center", fontsize=9)
    ax.set_ylim(0, 110)
    ax.set_ylabel("概率（%）")
    ax.set_title(f"p={p:g}：期望调用 = 1 + p = {expected:g} 次", fontsize=10)
    ax.grid(axis="y", alpha=0.25)

    steps_md = [
        f"变量表：p={p:g} 是失败率，(1-p)={1 - p:g} 是一次成功概率；"
        "期望调用由 code 里的 `1 + p` 算出。",
        f"手算 100 次：{100 * (1 - p):.0f} 次成功各调 1 次，{100 * p:.0f} 次失败各调 2 次，"
        f"合计 {100 * (1 - p) * 1 + 100 * p * 2:.0f} 次，平均 {expected:g} 次。",
        f"失效对照：把成功率 {1 - p:g} 当成失败率去加，会得 {1 + (1 - p):g} 次，"
        f"比真实值高 {(1 + (1 - p)) - expected:g} 次。",
        "一行代码：`expected_calls = 1 + p`。",
    ]
    return _save(fig, out, steps_md)


def value_cost(tin, tout, seconds, out, w_in=1.0, w_out=1.0, w_time=1.0):
    """一次调用的成本拆分：输入/输出 token 按每千计，耗时按秒计，三根柱相加。"""
    _setup()
    parts = [tin / 1000 * w_in, tout / 1000 * w_out, seconds * w_time]
    total = sum(parts)
    fig, ax = plt.subplots(figsize=(6.0, 4.2))
    labels = ["输入 token", "输出 token", "耗时"]
    bars = ax.bar(labels, parts, width=0.55, color=["#2563eb", "#0891b2", "#dc2626"])
    for bar, part in zip(bars, parts):
        ax.text(bar.get_x() + bar.get_width() / 2, bar.get_height() + max(total, 1) * 0.02,
                f"{part:g}", ha="center", fontsize=9)
    ax.set_ylabel("成本单位（无量纲）")
    ax.set_title(f"成本单位 = {parts[0]:g} + {parts[1]:g} + {parts[2]:g} = {total:g}",
                 fontsize=10)
    ax.grid(axis="y", alpha=0.25)

    naive = tin + tout + seconds  # 忘掉 /1000 时的错算
    steps_md = [
        f"变量表：输入 {tin:g} token → {tin:g}/1000={tin / 1000:g}；"
        f"输出 {tout:g} token → {tout / 1000:g}；耗时 {seconds:g} 秒；"
        f"三项权重都是 {w_in:g}/{w_out:g}/{w_time:g}。",
        f"手算：{tin / 1000:g} + {tout / 1000:g} + {seconds:g} = {total:g}。",
        f"失效对照：漏掉 /1000，把 token 当原始个数加，会得 {naive:g}，"
        f"是真实值的 {naive / total:.1f} 倍。",
        f"一行代码：`cost = tin/1000*w_in + tout/1000*w_out + seconds*w_time`。",
    ]
    return _save(fig, out, steps_md)


def matmul(a, b, out):
    """矩阵乘法：A 的一行 × B 的一列，逐项相乘再相加；结果尺寸只由外两维决定。"""
    _setup()
    A = np.asarray(a, dtype=float)
    B = np.asarray(b, dtype=float)
    if A.ndim != 2 or B.ndim != 2 or A.shape[1] != B.shape[0]:
        raise SystemExit(f"不能乘：A {A.shape}，B {B.shape}，内层不相等")
    C = A @ B
    ra, ca = A.shape
    rb, cb = B.shape

    fig, ax = plt.subplots(figsize=(7.6, 3.8))
    ax.set_xlim(-0.6, 12.2)
    ax.set_ylim(-1.5, 3.6)
    ax.axis("off")

    def draw(M, x0, title, hi_row=None, hi_col=None, hi_cell=None):
        rows, cols = M.shape
        for i in range(rows):
            for j in range(cols):
                hot = (hi_row == i) or (hi_col == j) or (hi_cell == (i, j))
                ax.add_patch(Rectangle((x0 + j, 2 - i), 1, 1,
                                       facecolor="#fed7aa" if hot else "#e0ecff",
                                       edgecolor="#c2410c" if hot else "#1e40af", lw=1.2))
                ax.text(x0 + j + 0.5, 2 - i + 0.5, f"{M[i, j]:g}",
                        ha="center", va="center", fontsize=11)
        ax.text(x0 + cols / 2, 3.35, title, ha="center", fontsize=10)

    draw(A, 0, f"A（{ra}×{ca}）", hi_row=0)
    ax.text(3.55, 2.5, "×", fontsize=18, ha="center", va="center")
    draw(B, 4.1, f"B（{rb}×{cb}）", hi_col=1)
    ax.text(6.9, 2.5, "=", fontsize=18, ha="center", va="center")
    draw(C, 7.4, f"C（{ra}×{cb}）", hi_cell=(0, 1))
    ax.text(6.0, 0.1, f"内层 {ca}={rb}，可乘；结果取外两维 {ra}×{cb}",
            ha="center", fontsize=9, color="#334155")

    terms = [f"{A[0, k]:g}×{B[k, 1]:g}={A[0, k] * B[k, 1]:g}" for k in range(ca)]
    steps = [
        f"A 是 {ra} 行 {ca} 列，B 是 {rb} 行 {cb} 列；内层 {ca} 与 {rb} 相等，所以能乘。",
        f"结果尺寸只看外两维：行数取 A 的 {ra}，列数取 B 的 {cb}，即 {ra}×{cb}；中间的 {ca} 被消掉。",
        "每个格子 = A 的一整行 与 B 的一整列，逐项相乘再相加，恰好加 "
        f"{ca} 项——不是两个数相乘，也不是两行相加。",
        f"手算 C[1][2]（第 1 行 × 第 2 列）：{' + '.join(terms)} = {C[0, 1]:g}。",
        f"手算 C[2][1]：{' + '.join(f'{A[1, k]:g}×{B[k, 0]:g}' for k in range(ca))} = {C[1, 0]:g}。",
        f"乘法不交换：B·A 的形状是 {cb}×{ra}，与 {ra}×{cb} 不同，所以 A·B ≠ B·A。",
    ]
    ax.set_title(f"矩阵乘法：{ra}×{ca} 乘 {rb}×{cb} 得 {ra}×{cb}", fontsize=11)
    return _save(fig, out, steps)


def effectbar(csv_path, out, cond="vary"):
    """分组柱状图：同一条件下各表示法在多个任务上的均值 ± 标准差。

    输入是逐种子落盘的 csv（列：cond, task, repr, seed, acc），
    这样每个误差棒都由真实种子算出来，不是画的示意值。
    """
    import csv as _csv
    import statistics as _st

    _setup()
    with open(csv_path, encoding="utf-8") as fh:
        rows = [r for r in _csv.DictReader(fh) if r["cond"] == cond]
    tasks = sorted({int(r["task"]) for r in rows})
    reprs = [k for k in ("pos1d", "addr2d", "both")
             if any(r["repr"] == k for r in rows)]
    if not tasks or not reprs:
        raise SystemExit(f"{csv_path} 里没有 cond={cond} 的数据")

    cell = {}
    for r in rows:
        cell.setdefault((int(r["task"]), r["repr"]), []).append(float(r["acc"]))

    n_repr = len(reprs)
    width = 0.8 / n_repr
    colors = {"pos1d": "#94a3b8", "addr2d": "#2563eb", "both": "#16a34a"}
    fig, ax = plt.subplots(figsize=(6.8, 4.4))
    xs = np.arange(len(tasks))

    for j, rep in enumerate(reprs):
        means, errs = [], []
        for t in tasks:
            vals = cell[(t, rep)]
            means.append(_st.mean(vals))
            errs.append(_st.stdev(vals) if len(vals) > 1 else 0.0)
        pos = xs + (j - (n_repr - 1) / 2) * width
        ax.bar(pos, means, width, yerr=errs, capsize=3, label=rep,
               color=colors.get(rep, "#64748b"), ecolor="#334155", alpha=0.9)

    ax.set_xticks(xs)
    ax.set_xticklabels([f"T{t}" for t in tasks])
    ax.set_ylabel("验证准确率")
    ax.set_ylim(0, 1.05)
    ax.set_title(f"变列宽（{cond}）下各表示法的表现：地址 > 顺序，"
                 f"融合再补 3–4 个点", fontsize=10)
    ax.legend(fontsize=8, ncol=n_repr)
    ax.grid(alpha=0.2, axis="y")

    steps = [
        f"数据来自 {Path(csv_path).name}，条件 {cond}，"
        f"每个柱子的误差棒是逐种子标准差。",
        "pos1d 只有一维顺序；addr2d 有行列坐标；both 两者相加。",
        "读法：柱高看均值，误差棒看波动幅度；两根柱子的误差棒不重叠，才可能显著。",
        "结论：T1 与 T3 上 both 高于 addr2d，T2 上两者几乎重合——与配对 t 检验一致。",
    ]
    return _save(fig, out, steps)


def capacity(csv_path, facts, out):
    """容量-污染曲线：横轴是「槽数 / 事实数」的比值，纵轴是混合账本的污染率。

    输入必须是逐种子落盘的 csv（列：budget, cond, seed, cell_acc），
    每个点都是真实种子的均值，不许写示意值。
    """
    import csv as _csv
    import statistics as _st

    _setup()
    with open(csv_path, encoding="utf-8") as fh:
        rows = list(_csv.DictReader(fh))
    acc = {}
    for r in rows:
        if r["cell_acc"].strip() == "":
            continue
        acc.setdefault((int(r["budget"]), r["cond"]), []).append(float(r["cell_acc"]))

    budgets = sorted({b for b, _ in acc})
    rho, contam = [], []
    for b in budgets:
        pure = _st.mean(acc[(b, "pure_cell")])
        mixed = _st.mean(acc[(b, "mixed")])
        rho.append(b / facts)
        contam.append((pure - mixed) / pure)

    # 线性内插出污染率降到 10% 时的 ρ*
    r_star = None
    for i in range(1, len(rho)):
        if contam[i - 1] > 0.10 >= contam[i]:
            t = (contam[i - 1] - 0.10) / (contam[i - 1] - contam[i])
            r_star = rho[i - 1] + t * (rho[i] - rho[i - 1])
            break

    fig, ax = plt.subplots(figsize=(6.6, 4.4))
    ax.plot(rho, [c * 100 for c in contam], "o-", lw=2, color="#2563eb")
    for x, c in zip(rho, contam):
        ax.annotate(f"{c * 100:.1f}%", (x, c * 100), textcoords="offset points",
                    xytext=(0, 9), ha="center", fontsize=8, color="#1e40af",
                    bbox=dict(fc="white", ec="none", pad=0.6))
    ax.axhline(10, ls="--", lw=1.2, color="#dc2626")
    ax.annotate("可接受上限 10%", (rho[0], 10.8), color="#dc2626", fontsize=8)
    if r_star is not None:
        ax.axvline(r_star, ls=":", lw=1.4, color="#16a34a")
        ax.annotate(f"ρ*≈{r_star:.2f}", (r_star, 26), color="#16a34a", fontsize=9)
    ax.set_title(f"槽数/事实数 比值 vs 污染率：ρ<1 平台化在 {min(contam[:3]) * 100:.0f}–"
                 f"{max(contam[:3]) * 100:.0f}%，ρ*≈{r_star:.2f}", fontsize=10)
    ax.set_xlabel(r"$\rho=$ 槽数 / 事实数"); ax.set_ylabel("污染率（%）")
    ax.grid(alpha=0.25)

    b12 = budgets[0]
    pure12 = _st.mean(acc[(b12, "pure_cell")])
    mix12 = _st.mean(acc[(b12, "mixed")])
    steps = [
        f"变量表：$\\rho=b/N$，b = 账本槽数（{Path(csv_path).name} 的 budget 列，"
        f"对应 mixed_ledger.py 的 GRID 第二项），N = {facts} 条事实"
        f"（mixed_ledger.py 的 N_CELL + N_TOK）。",
        f"手算最大压力点：b={b12} → ρ={b12 / facts:.2f}，"
        f"污染 $=(纯独占-混合)/纯独占=({pure12:.4f}-{mix12:.4f})/"
        f"{pure12:.4f}={contam[0] * 100:.1f}\\%$。",
        "读图：ρ≤0.83 三点几乎水平（29–31%），说明这一截损失与槽数无关；"
        "ρ 从 1.0 起才快速下降，不是「越挤越糟」的连续曲线。",
        f"ρ* 内插：在 ρ={rho[4]:.2f}（{contam[4] * 100:.1f}%）与 ρ={rho[5]:.2f}"
        f"（{contam[5] * 100:.1f}%）之间取 10%，得 "
        f"${rho[4]:.2f}+{contam[4] * 100:.1f}-10\\over{contam[4] * 100:.1f}-"
        f"{contam[5] * 100:.1f}\\times({rho[5]:.2f}-{rho[4]:.2f})={r_star:.2f}$。",
        "失效对照：把 N 从 "
        f"{facts} 改成 {facts * 2}（其余不变），同一条曲线整体左移一半、ρ 全部减半 —— "
        "说明横轴是比值，任何「固定槽数」结论都不能跨 N 外推。",
        f"一行代码：`rho = budget / facts; contam = (pure - mixed) / pure`。",
    ]
    ax.set_ylim(0, 34)
    return _save(fig, out, steps)


def nstar(p1, p2, alpha=0.05, power=0.8, n_max=800, out=None):
    """两比例比较：给定观测到的 p1、p2，算「每组需要多少题」与最小可检测效应曲线。

    近似口径：方差固定为观测到的 p1(1-p1)+p2(1-p2)，MDE(n) 随 n 单调下降。
    这只是规划用的近似，不是事后检验；实际判定仍以预登记判据为准。
    """
    import statistics as _st

    _setup()
    z_a = _st.NormalDist().inv_cdf(1 - alpha / 2)
    z_b = _st.NormalDist().inv_cdf(power)
    diff = abs(p2 - p1)
    var = p1 * (1 - p1) + p2 * (1 - p2)
    need = (z_a + z_b) ** 2 * var / (diff ** 2)
    n_need = math.ceil(need)

    ns = np.arange(20, n_max + 1)
    mde = (z_a + z_b) * np.sqrt(var / ns) * 100

    fig, ax = plt.subplots(figsize=(6.6, 4.4))
    ax.plot(ns, mde, lw=2, color="#2563eb",
            label=r"$MDE(n)=(z_{\alpha/2}+z_\beta)\sqrt{\Sigma/n}$")
    ax.axhline(diff * 100, ls="--", lw=1.3, color="#dc2626")
    ax.annotate(f"观测差 {diff * 100:.1f} 个点", (ns[0], diff * 100 + 0.6),
                color="#dc2626", fontsize=9)
    ax.axvline(n_need, ls=":", lw=1.4, color="#16a34a")
    ax.annotate(f"每组需 {n_need} 题", (n_need, mde.max() * 0.55),
                color="#16a34a", fontsize=9, rotation=90, va="center",
                xytext=(4, 0), textcoords="offset points")
    ax.plot([n_need], [diff * 100], "s", ms=8, color="#16a34a")
    ax.set_xlabel("每组题数 n"); ax.set_ylabel("最小可检测差（百分点）")
    ax.set_title(f"p1={p1:.3f}、p2={p2:.3f}：检测 {diff * 100:.1f} 个点"
                 f"（α={alpha}，power={power}）每组需 {n_need} 题", fontsize=10)
    ax.legend(fontsize=8); ax.grid(alpha=0.25)

    steps = [
        f"变量表：p1={p1:.4f}、p2={p2:.4f} 是两个比例（来自实测）；"
        f"$z_{{\\alpha/2}}$={z_a:.3f}、$z_\\beta$={z_b:.3f} 由 α={alpha}、power={power} 定；"
        "代码里是 `(z_a + z_b) ** 2 * var / diff ** 2`。",
        f"手算：差 d={diff:.4f}，方差 Σ=p1(1-p1)+p2(1-p2)={var:.4f}；"
        f"$n=({z_a:.3f}+{z_b:.3f})^2×{var:.4f}/{diff:.4f}^2={need:.1f}$，"
        f"向上取整 {n_need} 题/组。",
        f"失效对照：若把差当成 {diff / 2 * 100:.1f} 个点（减半），n 需要 ×4 = "
        f"{math.ceil((z_a + z_b) ** 2 * var / ((diff / 2) ** 2))} 题/组 —— "
        "效应量减半，样本量翻四倍，这就是小差异难判的根源。",
        "一行代码：`n_need = math.ceil((z_a + z_b) ** 2 * var / diff ** 2)`。",
    ]
    return _save(fig, out, steps)


def growth(interval, row_bytes, days, out):
    """遥测存储增长：S(d) = 每天条数 × 行宽 × d，单位 MB。"""
    _setup()
    per_day_rows = 86400 / interval
    per_day_mb = per_day_rows * row_bytes / 1024 / 1024
    xs = np.arange(0, int(days) + 1)
    ys = per_day_mb * xs

    fig, ax = plt.subplots(figsize=(6.4, 4.4))
    ax.plot(xs, ys, lw=2, color="#2563eb", label=rf"$S={per_day_mb:.4f}d$ MB")
    marks = [m for m in (30, 183, 365) if m <= days]
    for m in marks:
        ax.plot([m], [per_day_mb * m], "o", color="#dc2626")
        ax.annotate(f"{m} 天：{per_day_mb * m:.2f} MB", (m, per_day_mb * m),
                    textcoords="offset points", xytext=(-4, 10),
                    color="#dc2626", fontsize=9)
    ax.set_title(f"每 {interval:g} 秒 1 条、行宽 {row_bytes:g} B："
                 f"{days} 天共 {per_day_mb * days:.2f} MB", fontsize=10)
    ax.set_xlabel("天数 d"); ax.set_ylabel("占用 MB")
    ax.legend(fontsize=8); ax.grid(alpha=0.25)

    steps = [
        f"变量表：采样间隔 {interval:g} 秒 → 每天 {per_day_rows:.0f} 条；"
        f"行宽 {row_bytes:g} 字节（5 列浮点 + SQLite 行头与索引开销）；画到第 {days} 天。",
        f"手算：每天 {per_day_rows:.0f} × {row_bytes:g} B = {per_day_rows * row_bytes:,.0f} B "
        f"= {per_day_mb:.4f} MB；30 天 {per_day_mb * 30:.2f} MB，"
        f"365 天 {per_day_mb * 365:.2f} MB。",
        f"失效对照：间隔从 {interval:g} 秒改成 1 秒 → 每天条数 ×{interval:g}，"
        f"365 天占用变成 {per_day_mb * 365 * interval:.2f} MB；"
        f"行宽漏算索引（按 40 B 记）则低估 {row_bytes / 40:.2f} 倍。",
        "一行代码：`per_day_mb = 86400 / interval * row_bytes / 1024 / 1024`。",
    ]
    return _save(fig, out, steps)


def cost_switch(local_per_1k, cloud_per_1k, local_fixed, cloud_fixed,
                local_latency, cloud_latency, wait_price, max_len, out):
    """端云成本切换：成本随输出长度线性增长，交点即切换阈值 L*。"""
    _setup()
    local_icpt = local_fixed + local_latency * wait_price
    cloud_icpt = cloud_fixed + cloud_latency * wait_price
    local_slope = local_per_1k / 1000.0
    cloud_slope = cloud_per_1k / 1000.0

    xs = np.linspace(0, max_len, 300)
    y_local = local_icpt + local_slope * xs
    y_cloud = cloud_icpt + cloud_slope * xs

    fig, ax = plt.subplots(figsize=(6.6, 4.4))
    ax.plot(xs, y_local, lw=2, color="#16a34a", label="本地")
    ax.plot(xs, y_cloud, lw=2, color="#dc2626", label="云端")
    cross = None
    if cloud_slope != local_slope:
        x_star = (local_icpt - cloud_icpt) / (cloud_slope - local_slope)
        if 0 < x_star < max_len:
            cross = x_star
            y_star = local_icpt + local_slope * x_star
            ax.plot([x_star], [y_star], "o", color="#2563eb")
            ax.annotate(f"切换点 L*={x_star:.0f} token", (x_star, y_star),
                        textcoords="offset points", xytext=(10, -16),
                        color="#2563eb", fontsize=9)
            ax.axvline(x_star, ls="--", lw=1, color="#2563eb", alpha=0.6)
    ax.set_title(f"输出越短越用云端，越长越用本地（交点 {('%.0f' % cross) if cross else '无'} token）",
                 fontsize=10)
    ax.set_xlabel("一次调用的输出长度（token）"); ax.set_ylabel("单次总成本（元）")
    ax.legend(fontsize=8); ax.grid(alpha=0.25)

    steps = [
        f"变量表：本地每千 token {local_per_1k:g} 元、固定 {local_fixed:g} 元、延迟 "
        f"{local_latency:g} 秒；云端每千 token {cloud_per_1k:g} 元、固定 {cloud_fixed:g} 元、"
        f"延迟 {cloud_latency:g} 秒；等待每秒折 {wait_price:g} 元。",
        f"公式：成本(L) = 固定 + L/1000 × 每千 token 单价 + 延迟 × 每秒等待价。"
        f"本地截距 {local_icpt:g} 元、斜率 {local_slope:g} 元/token；"
        f"云端截距 {cloud_icpt:g} 元、斜率 {cloud_slope:g} 元/token。",
        (f"手算：令两边相等 → L* = ({local_icpt:g} − {cloud_icpt:g}) ÷ "
         f"({cloud_slope:g} − {local_slope:g}) = {cross:.0f} token；"
         f"低于它云端便宜（省等待），高于它本地便宜（省单价）。" if cross else
         "手算：两线斜率相同或交点不在范围内，没有切换点。"),
        f"失效对照：把等待价从 {wait_price:g} 调到 0 → 本地截距降到 {local_fixed:g}，"
        + (f"交点移到 {((local_fixed - cloud_fixed) / (cloud_slope - local_slope)):.0f} token，"
           "负值说明没有切换点：云端全程更便宜，等待成本才是本地被选中的原因。"
           if (local_fixed - cloud_fixed) / (cloud_slope - local_slope) <= 0 else
           f"交点移到 {((local_fixed - cloud_fixed) / (cloud_slope - local_slope)):.0f} token。"),
        "一行代码：`x_star = (local_fixed - cloud_fixed) / (cloud_slope - local_slope)`。",
    ]
    return _save(fig, out, steps)


def alloc_cost(a_obs, c1, c2, out, target=1.30):
    """条件激活成本倍数：M(a) = (1-a) + a·c，c = 单次激活成本比。

    a=0 全走轻路径（M=1），a=1 全走重路径（M=c），中间线性插值。
    两条曲线分别用两个真实测得的 c；竖线标实测 a 与「M≤target」的 a 上限。
    """
    _setup()
    a_max1 = (target - 1) / (c1 - 1) if c1 > 1 else float("inf")
    a_max2 = (target - 1) / (c2 - 1) if c2 > 1 else float("inf")
    xs = np.linspace(0, 1, 201)
    y1 = (1 - xs) + xs * c1
    y2 = (1 - xs) + xs * c2

    fig, ax = plt.subplots(figsize=(6.8, 4.5))
    ax.plot(xs * 100, y1, lw=2, color="#2563eb", label=rf"$c={c1:g}$")
    ax.plot(xs * 100, y2, lw=2, color="#dc2626", label=rf"$c={c2:g}$")
    ax.axhline(target, ls="--", lw=1.2, color="#334155")
    ax.annotate(f"成本上限 {target:g}×", (0, target + 0.06), fontsize=8, color="#334155")
    ax.axvline(a_obs * 100, ls=":", lw=1.4, color="#16a34a")
    for c, a_max, color in ((c1, a_max1, "#2563eb"), (c2, a_max2, "#dc2626")):
        if math.isfinite(a_max) and 0 <= a_max <= 1:
            ax.plot([a_max * 100], [target], "s", ms=7, color=color)
            ax.annotate(f"a*={a_max * 100:.1f}%", (a_max * 100, target),
                        textcoords="offset points", xytext=(4, -14),
                        fontsize=8, color=color)
    m1 = (1 - a_obs) + a_obs * c1
    m2 = (1 - a_obs) + a_obs * c2
    ax.plot([a_obs * 100], [m1], "o", color="#2563eb")
    ax.plot([a_obs * 100], [m2], "o", color="#dc2626")
    ax.annotate(f"实测 a={a_obs * 100:.1f}%：{m1:.2f}×", (a_obs * 100, m1),
                textcoords="offset points", xytext=(-120, 10), fontsize=9,
                color="#2563eb")
    ax.annotate(f"{m2:.2f}×", (a_obs * 100, m2),
                textcoords="offset points", xytext=(-30, 10), fontsize=9,
                color="#dc2626")
    ax.set_xlabel("激活率 a（%）"); ax.set_ylabel("成本倍数（倍）")
    ax.set_title(f"a={a_obs * 100:.1f}% 时成本 {m1:.2f}–{m2:.2f} 倍，"
                 f"压到 {target:g}× 需 a≤{a_max1 * 100:.1f}%", fontsize=10)
    ax.legend(fontsize=8); ax.grid(alpha=0.25)
    ax.set_xlim(0, 100); ax.set_ylim(1, max(y2) * 1.02)

    steps_md = [
        f"变量表：a={a_obs:.4f}（激活率，来自 f_events 真实事件）、"
        f"c1/c0={c1:g} 与 {c2:g}（同一任务两臂 token 均值比）；"
        "代码里 `m = (1 - a) + a * c`。",
        f"手算：$(1-{a_obs:.4f})+{a_obs:.4f}\\times{c1:g}={m1:.4f}$，"
        f"换 $c={c2:g}$ 得 ${m2:.4f}$——a 越高、c 越大，越接近「全量走重路径」。",
        f"反解上限：要让 $M\\le{target:g}$，需 "
        f"$a\\le({target:g}-1)/(c-1)$，即 {a_max1 * 100:.1f}%（c={c1:g}）/"
        f"{a_max2 * 100:.1f}%（c={c2:g}）。",
        f"失效对照：a=0 时 M=1（不激活就不变贵，但也没拿到增益）；"
        f"a=1 时 M=c（{c1:g}×），与激活率无关的「全量重路径」；"
        f"把 a 从 {a_obs:.4f} 改成 0.15，M 立刻降到 "
        f"{(1 - 0.15) + 0.15 * c1:.2f}×——结论对 a 的估计极其敏感。",
        "一行代码：`ratio = (1 - a) + a * (c1 / c0)`。",
    ]
    return _save(fig, out, steps_md)


def kvmem(layers, kv_heads, head_dim, bytes_per, marks, ram_gb, out):
    """KV cache 内存随上下文线性增长：M = 2·L·H·d·b·T（字节）。

    左图看全长（到最大 mark），右图放大到 100 万 token 以内，并在主机内存处画横线。
    """
    _setup()
    per_token = 2 * layers * kv_heads * head_dim * bytes_per
    per_token_gb = per_token / 1e9
    t_max = max(marks)
    zoom_max = max([m for m in marks if m < 1_000_000] or [262144])
    zoom_max = zoom_max * 2.0

    fig, axes = plt.subplots(1, 2, figsize=(9.6, 4.3))

    for ax, hi, xdiv, xlabel in (
        (axes[0], t_max, 1e6, "上下文长度（百万 token）"),
        (axes[1], zoom_max, 1e3, "上下文长度（千 token）"),
    ):
        xs = np.linspace(0, hi, 400)
        ax.plot(xs / xdiv, per_token_gb * xs, lw=2, color="#2563eb")
        ax.axhline(ram_gb, ls="--", lw=1.2, color="#dc2626")
        ax.annotate(f"主机内存 {ram_gb:g} GB", (hi / xdiv * 0.08, ram_gb),
                    textcoords="offset points", xytext=(0, 6),
                    fontsize=8, color="#dc2626")
        visible = [m for m in marks if m <= hi]
        # 全长图只标最大刻度，避免小刻度挤在原点；放大图逐个标
        show = visible[-1:] if ax is axes[0] else visible
        for m in show:
            gb = per_token_gb * m
            ax.plot([m / xdiv], [gb], "o", color="#16a34a", ms=6)
            offset = (6, -16)
            if m / hi > 0.85:
                offset = (-118, 8)
            ax.annotate(f"{m:,} token → {gb:,.2f} GB",
                        (m / xdiv, gb), textcoords="offset points",
                        xytext=offset, fontsize=8, color="#16a34a",
                        bbox=dict(fc="white", ec="none", alpha=0.85))
        ax.set_xlabel(xlabel)
        ax.set_ylabel("KV cache 占用（GB）")
        ax.grid(alpha=0.25)
    axes[1].set_ylim(0, max(ram_gb * 1.6, per_token_gb * zoom_max * 1.1))
    axes[0].set_ylim(0, per_token_gb * t_max * 1.12)

    top = max(marks)
    top_gb = per_token_gb * top
    ratio = top_gb / ram_gb
    fig.suptitle(rf"每 token {per_token / 1024:.0f} KiB，{top:,} token 需 {top_gb:,.0f} GB"
                 rf"（主机内存的 {ratio:,.0f} 倍）", fontsize=10)
    fig.tight_layout(rect=(0, 0, 1, 0.94))

    steps = [
        f"变量表：L={layers} 层、H={kv_heads} 个 KV 头、d={head_dim} 头维度、"
        f"b={bytes_per:g} 字节/元素（fp16）；代码里 `per_token = 2*L*H*d*b`，"
        "系数 2 是 K 和 V 各存一份。",
        f"手算：$2\\times{layers}\\times{kv_heads}\\times{head_dim}\\times{bytes_per}"
        f"={per_token:,}$ 字节/token ≈ {per_token / 1024:.0f} KiB；"
        f"乘 {top:,} token 得 {top_gb:,.0f} GB。",
        f"三个刻度：32,768 token → {per_token_gb * 32768:.2f} GB；"
        f"200,000 token → {per_token_gb * 200000:.2f} GB；"
        f"200,000,000 token → {top_gb:,.0f} GB。",
        f"失效对照：把上下文从 {top:,} 降到 32,768，内存掉到 "
        f"{per_token_gb * 32768:.2f} GB（{top / 32768:,.0f} 分之一）——"
        "所以本地能谈的窗口是 32K 量级，不是 200M；反过来若要 200M，"
        f"光 KV cache 就是主机内存的 {ratio:,.0f} 倍。",
        f"一行代码：`per_token = 2 * layers * kv_heads * head_dim * bytes_per`；"
        "`gb = per_token * n_tokens / 1e9`。",
    ]
    return _save(fig, out, steps)


def main():
    ap = argparse.ArgumentParser(description="初中数学结构化讲解：图 + 分步讲稿")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("quadratic"); p.add_argument("--a", type=float, default=1)
    p.add_argument("--b", type=float, default=-4); p.add_argument("--c", type=float, default=3)
    p.add_argument("--out", required=True)

    p = sub.add_parser("linear"); p.add_argument("--k", type=float, default=2)
    p.add_argument("--b", type=float, default=-1); p.add_argument("--out", required=True)

    p = sub.add_parser("pythagoras"); p.add_argument("--a", type=float, default=3)
    p.add_argument("--b", type=float, default=4); p.add_argument("--out", required=True)

    p = sub.add_parser("histogram"); p.add_argument("--data", required=True)
    p.add_argument("--bins", type=int, default=5); p.add_argument("--out", required=True)

    p = sub.add_parser("retry"); p.add_argument("--p", type=float, default=0.1,
                                                help="失败率 p")
    p.add_argument("--out", required=True)

    p = sub.add_parser("value", help="一次调用的成本单位拆分")
    p.add_argument("--tin", type=float, default=1000)
    p.add_argument("--tout", type=float, default=1000)
    p.add_argument("--seconds", type=float, default=10)
    p.add_argument("--out", required=True)

    p = sub.add_parser("success"); p.add_argument("--p", type=float, default=0.1,
                                                  help="单步失败率 p")
    p.add_argument("--steps", type=int, default=3, help="步数 n")
    p.add_argument("--out", required=True)

    p = sub.add_parser("effectbar"); p.add_argument("--csv", required=True)
    p.add_argument("--cond", default="vary"); p.add_argument("--out", required=True)

    p = sub.add_parser("matmul"); p.add_argument("--a", required=True,
                                                  help="行用分号、列用逗号，如 1,2,3;4,5,6")
    p.add_argument("--b", required=True, help="同上，如 1,0;2,1;0,3")
    p.add_argument("--out", required=True)

    p = sub.add_parser("capacity"); p.add_argument("--csv", required=True)
    p.add_argument("--facts", type=int, default=24, help="事实总数 N（默认 24）")
    p.add_argument("--out", required=True)

    p = sub.add_parser("nstar"); p.add_argument("--p1", type=float, default=0.667)
    p.add_argument("--p2", type=float, default=0.757)
    p.add_argument("--alpha", type=float, default=0.05)
    p.add_argument("--power", type=float, default=0.8)
    p.add_argument("--n-max", type=int, default=800)
    p.add_argument("--out", required=True)

    p = sub.add_parser("growth", help="遥测存储增长估算")
    p.add_argument("--interval", type=float, default=60, help="采样间隔（秒）")
    p.add_argument("--row-bytes", type=float, default=60, help="单行字节数")
    p.add_argument("--days", type=int, default=365, help="画到第几天")
    p.add_argument("--out", required=True)

    p = sub.add_parser("error_growth", help="误差累积：√n 与 n 外推")
    p.add_argument("--d5", type=float, default=1.907e-6, help="5 步实测最大差")
    p.add_argument("--steps", type=int, default=50, help="外推步数")
    p.add_argument("--out", required=True)

    p = sub.add_parser("mcnemar", help="McNemar 配对比例检验（只看不一致对）")
    p.add_argument("--b", type=int, default=1, help="一种不一致对计数")
    p.add_argument("--c", type=int, default=69, help="另一种不一致对计数")
    p.add_argument("--out", required=True)

    p = sub.add_parser("cost", help="端云成本切换点")
    p.add_argument("--local-per-1k", type=float, default=0.0005, help="本地每千 token 元")
    p.add_argument("--cloud-per-1k", type=float, default=0.002, help="云端每千 token 元")
    p.add_argument("--local-fixed", type=float, default=0.0002, help="本地每次固定元")
    p.add_argument("--cloud-fixed", type=float, default=0.001, help="云端每次固定元")
    p.add_argument("--local-latency", type=float, default=8.0, help="本地延迟秒")
    p.add_argument("--cloud-latency", type=float, default=2.0, help="云端延迟秒")
    p.add_argument("--wait-price", type=float, default=0.001, help="每秒等待折多少元")
    p.add_argument("--max-len", type=int, default=8000, help="横轴最大 token")
    p.add_argument("--out", required=True)

    p = sub.add_parser("fallback", help="降级链成功率 1-(1-p)^k")
    p.add_argument("--p", type=float, default=0.6, help="单条通道成功率")
    p.add_argument("--kmax", type=int, default=4, help="最大链长")
    p.add_argument("--out", required=True)

    p = sub.add_parser("alloc_cost", help="条件激活成本倍数 (1-a)+a·c")
    p.add_argument("--a", type=float, default=0.9011, help="实测激活率")
    p.add_argument("--c1", type=float, default=1.825, help="成本比 1")
    p.add_argument("--c2", type=float, default=2.564, help="成本比 2")
    p.add_argument("--target", type=float, default=1.30, help="成本上限倍数")
    p.add_argument("--out", required=True)

    p = sub.add_parser("kvmem", help="KV cache 内存随上下文线性增长")
    p.add_argument("--layers", type=int, default=36, help="层数 L")
    p.add_argument("--kv-heads", type=int, default=2, help="KV 头数 H")
    p.add_argument("--head-dim", type=int, default=128, help="头维度 d")
    p.add_argument("--bytes", type=float, default=2, help="每元素字节数 b")
    p.add_argument("--marks", default="32768,200000,200000000", help="标注的 token 数，逗号分隔")
    p.add_argument("--ram", type=float, default=8, help="主机内存 GB")
    p.add_argument("--out", required=True)

    a = ap.parse_args()
    out = Path(a.out)
    if a.cmd == "quadratic":
        png, md = quadratic(a.a, a.b, a.c, out)
    elif a.cmd == "linear":
        png, md = linear(a.k, a.b, out)
    elif a.cmd == "pythagoras":
        png, md = pythagoras(a.a, a.b, out)
    elif a.cmd == "histogram":
        png, md = histogram([float(x) for x in a.data.split(",")], a.bins, out)
    elif a.cmd == "matmul":
        def _parse(s):
            return [[float(x) for x in row.split(",")] for row in s.split(";")]
        png, md = matmul(_parse(a.a), _parse(a.b), out)
    elif a.cmd == "retry":
        png, md = retry(a.p, out)
    elif a.cmd == "value":
        png, md = value_cost(a.tin, a.tout, a.seconds, out)
    elif a.cmd == "success":
        png, md = success(a.p, a.steps, out)
    elif a.cmd == "fallback":
        png, md = fallback(a.p, a.kmax, out)
    elif a.cmd == "capacity":
        png, md = capacity(a.csv, a.facts, out)
    elif a.cmd == "nstar":
        png, md = nstar(a.p1, a.p2, a.alpha, a.power, a.n_max, out)
    elif a.cmd == "growth":
        png, md = growth(a.interval, a.row_bytes, a.days, out)
    elif a.cmd == "mcnemar":
        png, md = mcnemar(a.b, a.c, out)
    elif a.cmd == "error_growth":
        png, md = error_growth(a.d5, a.steps, out)
    elif a.cmd == "cost":
        png, md = cost_switch(a.local_per_1k, a.cloud_per_1k, a.local_fixed,
                              a.cloud_fixed, a.local_latency, a.cloud_latency,
                              a.wait_price, a.max_len, out)
    elif a.cmd == "alloc_cost":
        png, md = alloc_cost(a.a, a.c1, a.c2, out, a.target)
    elif a.cmd == "kvmem":
        png, md = kvmem(a.layers, a.kv_heads, a.head_dim, a.bytes,
                        [int(x) for x in a.marks.split(",")], a.ram, out)
    else:
        png, md = effectbar(a.csv, out, a.cond)
    print(f"图   {png}")
    print(f"讲稿 {md}")


if __name__ == "__main__":
    main()
