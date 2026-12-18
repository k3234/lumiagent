"""tools/bench_pack.py — 拆装内核：Python vs C++ 同口径实测

做同一件事：把 bytes 按 '\\n' 分段、每块 ≤ K 字节（单段超长硬切）、数块数，
重复 R 次取总耗时。两边输入完全相同，块数必须一致，否则视为实现不一致。

用法：python tools/bench_pack.py
"""

import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "bench" / "pack_bench.cpp"
BIN = ROOT / "bench" / ("pack_bench.exe" if os.name == "nt" else "pack_bench")

K = 768          # 块字节上限（与小模型预算示例对齐）
REPEATS = 200    # 重复次数，放大计时、压低抖动


def pack_bytes(data, k):
    """与 C++ pack_once 完全一致的 Python 实现（bytes 口径）"""
    chunks = 0
    buf = 0
    i, n = 0, len(data)
    while i < n:
        j = data.find(b"\n", i)
        if j < 0:
            j = n
        seg = j - i
        while seg > k:
            if buf:
                chunks += 1
                buf = 0
            chunks += 1
            seg -= k
        if seg > 0:
            add = (1 if buf else 0) + seg
            if buf + add <= k:
                buf += add
            else:
                chunks += 1
                buf = seg
        i = j + 1 if j < n else n
    if buf:
        chunks += 1
    return chunks


def build_workload():
    """确定性负载：多行中文材料（每行 UTF-8 多字节），不依赖随机数"""
    line = "把这份长材料逐段处理并保留关键数字".encode("utf-8")
    return b"\n".join([line] * 4000)


def ensure_binary():
    if BIN.exists() and BIN.stat().st_mtime >= SRC.stat().st_mtime:
        return
    subprocess.run(["g++", "-O2", "-std=c++17", "-o", str(BIN), str(SRC)], check=True)


def main():
    data = build_workload()
    ensure_binary()

    t0 = time.perf_counter()
    py_chunks = 0
    for _ in range(REPEATS):
        py_chunks = pack_bytes(data, K)
    py_us = (time.perf_counter() - t0) * 1e6

    proc = subprocess.run([str(BIN), str(K), str(REPEATS)],
                          input=data, capture_output=True, check=True)
    cpp_chunks, cpp_us = (int(x) for x in proc.stdout.split())

    print(f"数据规模：{len(data)/1024:.1f} KB ｜ 每块上限 K={K} 字节 ｜ 重复 {REPEATS} 次")
    print(f"Python：{py_us:,.0f} µs ｜ 块数 {py_chunks}")
    print(f"C++   ：{cpp_us:,.0f} µs ｜ 块数 {cpp_chunks}")
    if py_chunks != cpp_chunks:
        print("实现不一致：两边块数不同，结果作废")
        sys.exit(1)
    speedup = py_us / cpp_us if cpp_us else float("inf")
    print(f"加速比（Python/C++）：{speedup:.1f}×")
    print("\n口径提醒：这只是拆装内核的纯算力对比。端到端 = 拆装 + N×模型推理，")
    print("推理延迟以秒计、拆装以毫秒计，语言选择对总耗时几乎无影响；")
    print("除非剖析显示拆装是热点，否则编排层用 Python 更划算（可维护性）。")


if __name__ == "__main__":
    main()
