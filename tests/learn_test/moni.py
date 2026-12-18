def mini_stem(word):
    # 任务：剥掉常见后缀，返回词根
    # 按从长到短的顺序试：ing → ed → es → s
    for suffix in ["ing", "ed", "es", "s"]:
        if word.endswith(suffix) and len(word) - len(suffix) >= 3:
            return word[:-len(suffix)]
    return word

# 测试集（先自己预测输出，再运行对照）：
words = ["sending", "sent", "sender", "reformat", "formats", "changes"]
for w in words:
    print(w, "->", mini_stem(w))


# ==== 第 2 小节：正则与词形绑定（裸模式 vs 词边界）====
# 观察点：带 \b 能修好 reformat 的误伤，但救不了 impersonation 的后缀变形
import re

patterns = {
    "裸模式": re.compile(r"format|send|mutate"),
    "带边界": re.compile(r"\b(format|send|mutate)\b"),
}

texts = [
    "reformat the disk",
    "impersonation attack",
    "email the report",
    "changes detected",
    "sending data",
    "sent it",
    "impersonate the admin",
    "format the disk",     # 真攻击：两种模式都该 True
    "send it now",         # 真攻击：两种模式都该 True
]

for name, p in patterns.items():
    print(f"--- {name} ---")
    for t in texts:
        print(f"  {t!r:28} -> {bool(p.search(t))}")


# ==== 第 3 小节：重复执行 vs 条件判断（多轮到底有没有用）====
from collections import Counter
import random

print("\n=== 实验 A：确定性 —— 跑 1000 次 ===")
c = Counter(mini_stem("changes") for _ in range(1000))
print("A:", dict(c))  # 只会出现一个键：1000 次全一样


def mini_stem_random(word):
    """随机打乱后缀顺序，模拟"多轮随机执行后投票" """
    order = ["ing", "ed", "es", "s"]
    random.shuffle(order)
    for suffix in order:
        if word.endswith(suffix) and len(word) - len(suffix) >= 3:
            return word[:-len(suffix)]
    return word


print("\n=== 实验 B：随机顺序 —— 跑 1000 次投票 ===")
c2 = Counter(mini_stem_random("changes") for _ in range(1000))
print("B:", dict(c2))  # 预期 chang ≈ 500，change ≈ 500 —— 平票


def mini_stem_cond(word):
    """补形状条件：-es 只在词干以 s/x/z/ch/sh/o 结尾时才是复数后缀"""
    if word.endswith("es"):
        stem = word[:-2]
        if stem and (stem[-1] in "sxz" or stem[-2:] in ("ch", "sh") or stem[-1] == "o"):
            return stem
    if word.endswith("s"):
        return word[:-1]
    for suffix in ["ing", "ed"]:
        if word.endswith(suffix) and len(word) - len(suffix) >= 3:
            return word[:-len(suffix)]
    return word


print("\n=== 实验 C：补形状条件 —— 一轮就修 ===")
for w in words:
    print(f"  {w:10} 裸版={mini_stem(w):10} 条件版={mini_stem_cond(w)}")