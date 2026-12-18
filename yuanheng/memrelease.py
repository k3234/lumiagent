"""yuanheng/memrelease.py — 跨平台“把内存尽快还给系统”（尽力而为，失败不阻断）

覆盖三大系统：
- Windows：EmptyWorkingSet（把工作集页面移出物理内存）
- Linux：malloc_trim(0)（glibc 把空闲堆交还内核）
- macOS：malloc_zone_pressure_relief（让 malloc 区释放可回收页）

为什么要这一层：卸载模型只是让推理进程释放；本进程（Python）的堆、
连接池和缓存仍可能占着页面。这里用各系统原生调用兜底，不引入新语言、
不增加构建链，也能在三个系统上跑同一份代码。
"""

from __future__ import annotations

import ctypes
import gc
import platform

__version__ = "0.1.0"  # 2026-12-06：三平台内存归还（Windows/Linux/macOS）


def _windows_empty():
    """Windows：EmptyWorkingSet 把本进程工作集页面移出物理内存"""
    try:
        psapi = ctypes.WinDLL("psapi.dll")
        kernel32 = ctypes.WinDLL("kernel32.dll")
        kernel32.GetCurrentProcess.restype = ctypes.c_void_p
        handle = kernel32.GetCurrentProcess()
        ok = psapi.EmptyWorkingSet(ctypes.c_void_p(handle))
        return bool(ok), "Windows", "EmptyWorkingSet"
    except Exception as exc:
        return False, "Windows", str(exc)


def _linux_trim():
    """Linux：malloc_trim(0) 让 glibc 把空闲堆交还内核"""
    try:
        libc = ctypes.CDLL("libc.so.6")
        trim = getattr(libc, "malloc_trim", None)
        if trim is None:
            return False, "Linux", "当前 libc 没有 malloc_trim"
        trim(0)
        return True, "Linux", "malloc_trim(0)"
    except Exception as exc:
        return False, "Linux", str(exc)


def _darwin_relief():
    """macOS：malloc_zone_pressure_relief 释放可回收的 malloc 页"""
    try:
        libc = ctypes.CDLL("/usr/lib/libSystem.B.dylib")
        relief = getattr(libc, "malloc_zone_pressure_relief", None)
        if relief is None:
            return False, "Darwin", "当前系统没有 malloc_zone_pressure_relief"
        relief(None, 0)
        return True, "Darwin", "malloc_zone_pressure_relief"
    except Exception as exc:
        return False, "Darwin", str(exc)


def release():
    """先做 Python 垃圾回收，再按系统调用原生归还。

    Returns:
        (ok, system, detail)：ok 表示原生调用成功；失败不影响调用方主流程
    """
    gc.collect()
    system = platform.system()
    if system == "Windows":
        return _windows_empty()
    if system == "Linux":
        return _linux_trim()
    if system == "Darwin":
        return _darwin_relief()
    return False, system, "未支持的平台（只做了 GC）"
