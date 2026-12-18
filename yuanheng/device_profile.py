"""yuanheng/device_profile.py — 老设备自动档位：探测硬件，给出引擎参数

只做两件事：
1. detect()：读 CPU 核数与内存（Windows ctypes / Linux /proc，失败给 0，不猜）
2. recommend()：按实测结论给 num_thread / num_ctx / keep_alive / 模型档位

实测依据（2026-12-05，qwen2.5:7b，纯 CPU，4280MB）：
    线程 2 / 4 / 8 -> 9.07 / 12.87 / 13.64 tok/s（4 线程后收益递减）
    冷加载 9.72s vs 热调用 1.76s（keep_alive 不能为 0，否则每轮多付约 8 秒）
    ctx 512 / 2048 / 4096 在短提示下速度几乎相同，主要影响内存
"""

from __future__ import annotations

import os
import platform
import shutil

__version__ = "0.4.0"  # 2026-12-17：parallel_limit——按内存余量/首块延迟给出并发上限


def rest_seconds(response_length, available_mb=0, first_token_ms=0.0):
    """回答后休息秒数：基础按长度分档，内存紧张与首块慢各加时，封顶 45 秒

    实测依据：7B 冷加载 9.72s；可用内存低于 1.5GB 时继续压会触发换页，
    首块超过 3s 说明设备已经在吃力，两种情况下都该多歇一会。
    """
    if response_length < 50:
        seconds = 10
    elif response_length < 200:
        seconds = 20
    else:
        seconds = 30
    if available_mb and available_mb < 1500:
        seconds += 10
    if first_token_ms and first_token_ms > 3000:
        seconds += 5
    return min(45, seconds)


def retention_plan(response_length, available_mb, footprint_mb, first_token_ms=0.0):
    """回答后怎么处置模型：keep = 温启动窗口（留在内存），unload = 立即释放

    实测（2026-12-05，7B，.68）：
        热调用首块 0.32s；卸载后 1 秒内重启首块 3.28s，与冷启动 3.62s 几乎一样
        → 卸载换不来“温启动”，真正的温启动只能靠“短时间不卸载”。
    规则：
        1. 常驻占用超过可用内存 80% → 立即卸载（老设备优先保命）
        2. 短回答且首块 <3s → 保留，休息 2 秒（温窗口，下一句热启动）
        3. 其余 → 卸载并按 rest_seconds 休息
    """
    footprint = int(footprint_mb or 0)
    available = int(available_mb or 0)
    rest = rest_seconds(response_length, available, first_token_ms)
    if footprint and available and footprint > available * 0.8:
        return {"action": "unload", "sleep_s": rest,
                "reason": "模型常驻超过可用内存 80%，立即释放"}
    if response_length < 50 and (not first_token_ms or first_token_ms < 3000):
        return {"action": "keep", "sleep_s": 2,
                "reason": "短回答、内存充足，保留温启动窗口"}
    return {"action": "unload", "sleep_s": rest,
            "reason": "长回答或首块偏慢，释放内存"}


def _windows_memory():
    """Windows 用 GlobalMemoryStatusEx；失败返回 (0, 0)"""
    try:
        import ctypes

        class MemoryStatus(ctypes.Structure):
            _fields_ = [("dwLength", ctypes.c_ulong),
                        ("dwMemoryLoad", ctypes.c_ulong),
                        ("ullTotalPhys", ctypes.c_ulonglong),
                        ("ullAvailPhys", ctypes.c_ulonglong),
                        ("ullTotalPageFile", ctypes.c_ulonglong),
                        ("ullAvailPageFile", ctypes.c_ulonglong),
                        ("ullTotalVirtual", ctypes.c_ulonglong),
                        ("ullAvailVirtual", ctypes.c_ulonglong),
                        ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]

        status = MemoryStatus()
        status.dwLength = ctypes.sizeof(MemoryStatus)
        if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
            return 0, 0
        mb = 1024 * 1024
        return int(status.ullTotalPhys // mb), int(status.ullAvailPhys // mb)
    except Exception:
        return 0, 0


def _linux_memory():
    """/proc/meminfo 里的 MemTotal / MemAvailable（kB → MB）"""
    try:
        values = {}
        with open("/proc/meminfo", "r", encoding="utf-8") as handle:
            for line in handle:
                key, _, rest = line.partition(":")
                values[key] = int(rest.strip().split()[0])
        return values["MemTotal"] // 1024, values["MemAvailable"] // 1024
    except Exception:
        return 0, 0


def parallel_limit(profile, footprint_mb=0, first_token_ms=0.0, cap=2):
    """同模型并行任务上限：内存余量 ÷ 模型常驻，再用首块延迟做反馈

    实测依据（2026-12-17，纯 CPU，7B）：1/2/4 并发平均 21.7/43.7/39.4 s，
    并发翻倍只是排队，没有吞吐收益 → 默认上限 2；4 并发不比 2 快，不当默认。
    首块 >3 s 说明设备已在吃力（与 rest_seconds 同一阈值），直接降到 1。
    """
    if first_token_ms and first_token_ms > 3000:
        return 1
    cores = max(1, int(profile.get("cpu_count") or 1))
    ram = int(profile.get("ram_available_mb") or 0)
    footprint = int(footprint_mb or 0)
    limit = cap
    if ram and footprint:
        # 只用 80% 可用内存：KV cache 与运行时增长还会继续吃
        limit = min(cap, max(1, int(ram * 0.8 // footprint)))
    if cores <= 2:
        limit = min(limit, 1)
    return max(1, min(limit, cap))


def detect():
    """返回 {cpu_count, ram_total_mb, ram_available_mb, platform}"""
    if platform.system() == "Windows":
        total, available = _windows_memory()
    elif platform.system() == "Linux":
        total, available = _linux_memory()
    else:
        total, available = 0, 0
    return {
        "cpu_count": os.cpu_count() or 1,
        "ram_total_mb": total,
        "ram_available_mb": available,
        "platform": platform.system(),
    }


def recommend(profile, footprint_mb=0):
    """按硬件给参数建议；RAM 读不到时按保守档位（2048/10m）处理"""
    cores = max(1, int(profile.get("cpu_count") or 1))
    ram = int(profile.get("ram_total_mb") or 0)
    # 实测 4 线程已接近 8 线程；核数少于 4 时只能用全部核
    threads = min(8, max(2, cores))
    if not ram:
        num_ctx, keep_alive, tier = 2048, "10m", "未知内存，先用 7B Q4 保守档"
    elif ram < 8192:
        num_ctx, keep_alive, tier = 1024, "5m", "3B（4GB 内存以下优先）"
    elif ram < 16384:
        num_ctx, keep_alive, tier = 2048, "10m", "7B Q4"
    else:
        num_ctx, keep_alive, tier = 4096, "10m", "7B Q4（16GB 以上可试 14B）"
    fits = None
    if footprint_mb and ram:
        # 模型常驻别超过总内存的 60%，给系统和 KV cache 留余量
        fits = int(footprint_mb) <= ram * 0.6
    return {
        "num_thread": threads,
        "num_ctx": num_ctx,
        "keep_alive": keep_alive,
        "model_tier": tier,
        "fits": fits,
        "headroom_mb": max(0, ram - int(footprint_mb or 0)),
    }
