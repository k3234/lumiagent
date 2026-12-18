#!/usr/bin/env python3
"""desktop.py —— 桌面薄壳（V2 任务14，2026-11-25）

只做三件事，别的一概不做：
  1. 后台线程起本地服务（复用 yuanheng.server.build_server，不复制任何逻辑）
  2. pywebview 开原生窗口，指向 http://127.0.0.1:8765
  3. 窗口关闭 → 停服务

铁律：
- 壳里不放业务：路由在 yuanheng.router，守门在 farquest.guard，本文件只做进程与窗口控制。
- 不修改 server.py 一行，只调用它的公开函数。
- 删掉本文件即回退浏览器模式（python -m yuanheng.server），其余文件零改动。

运行：python -m yuanheng.desktop
"""
from __future__ import annotations

import socket
import threading
import time
from http.server import HTTPServer
from typing import Optional

from yuanheng.server import PORT, build_server

WINDOW_TITLE = "元衡 YuanHeng"


def _port_in_use(port: int) -> bool:
    """探测端口是否已被监听（服务已在跑时不重复起第二个）。"""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.3)
        return sock.connect_ex(("127.0.0.1", port)) == 0


def _start_server() -> Optional[HTTPServer]:
    """后台起服务。端口已占用则返回 None，让窗口直接连现成服务。"""
    if _port_in_use(PORT):
        print(f"[desktop] 端口 {PORT} 已有服务在跑，直接开窗口")
        return None
    httpd = build_server()
    threading.Thread(target=httpd.serve_forever, name="yuanheng-server", daemon=True).start()
    # 等端口就绪，最多 5 秒——避免窗口先于服务加载导致白屏
    for _ in range(50):
        if _port_in_use(PORT):
            break
        time.sleep(0.1)
    return httpd


def main() -> int:
    try:
        import webview
    except ImportError:
        print("缺少 pywebview：python -m pip install pywebview")
        print("不装也能用：python -m yuanheng.server，然后浏览器打开 http://127.0.0.1:8765")
        return 1

    try:
        httpd = _start_server()
    except FileNotFoundError as e:
        print(f"错误：{e}")
        return 1
    except (ValueError, KeyError) as e:
        print(f"配置错误：{e}")
        return 1

    webview.create_window(
        WINDOW_TITLE,
        f"http://127.0.0.1:{PORT}",
        width=1120,
        height=780,
        min_size=(900, 620),
    )
    try:
        webview.start()
    finally:
        if httpd is not None:
            httpd.shutdown()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
