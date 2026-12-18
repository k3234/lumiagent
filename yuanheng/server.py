"""YuanHengServer 本地 API 服务器（yuanheng 包模块之一）

职责：把 YuanHengAgent 包成本地 HTTP 接口，给 web/chat.html 当后端（V2 任务13.1）
设计：只用标准库 http.server（零新依赖，老设备友好）；只绑 127.0.0.1 回环地址，不暴露内网
安全：models.json 的 api_key 只在内存里用，接口响应绝不回传密钥
"""

import json
import time
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from pathlib import Path

from yuanheng.core import YuanHengAgent
from yuanheng.device_profile import detect, parallel_limit
from yuanheng.evidence import chat_evidence, plan_evidence
from yuanheng.gate import ConcurrencyGate, GateRejected

__version__ = "0.3.0"  # 2026-12-18：证据链三端返回 + 并发闸门接线；0.2.0 为 SSE/取消/成本查询

ROOT = Path(__file__).resolve().parent.parent      # 项目根目录（yuanheng/ 的上一级）
PAGE_PATH = ROOT / "lumiagent-web" / "index.html"  # 共享聊天页（V2 页，在 lumiagent-web V1 基础上升级）
LOCALES_DIR = ROOT / "locales"                     # 语言包目录（roadmap 13.1 文件结构）
PORT = 8765                                        # 本地端口


class ChatHandler(BaseHTTPRequestHandler):
    """接口：GET / 聊天页；GET /locales/<名>.json 语言包；GET /api/models 模型列表；
    GET /api/status 状态；GET /api/cost 费用；POST /api/chat 一次性对话；
    POST /api/chat/stream SSE 流式；POST /api/cancel 取消；POST /api/new 新对话；
    POST /api/models 添加模型；POST /api/switch 切换模型；POST /api/mode 设备档位；
    POST /api/auto 自动路由开关"""

    agent = None  # 类属性：build_server() 创建 YuanHengAgent 后挂上来，所有请求共用一个实例
    gate = ConcurrencyGate(max_concurrent=2)  # 并发闸门：build_server 按硬件反馈重设上限

    # --- 工具：统一响应 ---
    def _send(self, code, content_type, body: bytes):
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.end_headers()
        self.wfile.write(body)

    def _send_json(self, obj, code=200):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self._send(code, "application/json; charset=utf-8", body)

    def _stream_chat(self, message):
        """SSE 流式对话：每段一帧 data:{"delta":...}，结束一帧 data:{"done":true}

        HTTP/1.0 语义下响应结束即关连接，客户端读到 EOF 就知道流完了。
        连不上/模型报错时补一帧 error，前端仍能显示出错原因。
        """
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        started = time.perf_counter()

        def frame(obj):
            data = json.dumps(obj, ensure_ascii=False)
            self.wfile.write(f"data: {data}\n\n".encode("utf-8"))
            self.wfile.flush()

        try:
            if self.agent.auto_route:
                self.agent.route(message)
            for delta in self.agent.process_stream(message):
                frame({"delta": delta})
            cancelled = getattr(self.agent, "_cancel_requested", False)
            if getattr(self.agent, "last_stream_error", None) and not cancelled:
                frame({"error": self.agent.last_stream_error})
            frame({"done": True, "model": self.agent.model, "cancelled": cancelled,
                   "evidence": chat_evidence(self.agent.model,
                                             (time.perf_counter() - started) * 1000)})
        except (BrokenPipeError, ConnectionResetError):
            # 客户端中途断开：通知引擎停流，别让生成白跑
            self.agent.cancel_current()
        except Exception as e:  # 配置/网络类错误：用一帧 error 收尾，不抛栈
            try:
                frame({"error": str(e)})
            except (BrokenPipeError, ConnectionResetError):
                pass

    # --- GET：聊天页 + 语言包 ---
    def do_GET(self):
        if self.path in ("/", "/index.html"):
            if not PAGE_PATH.exists():
                # 页面缺失说明交付不完整，直接报 500 不吞错
                self._send_json({"error": f"页面缺失: {PAGE_PATH}"}, 500)
                return
            self._send(200, "text/html; charset=utf-8", PAGE_PATH.read_bytes())
            return
        if self.path.startswith("/locales/"):
            # basename 防目录穿越：..\..\models.json 这类路径被折断成纯文件名
            name = Path(self.path[len("/locales/"):]).name
            path = LOCALES_DIR / name
            if path.suffix != ".json" or not path.exists():
                self._send_json({"error": f"语言包不存在: {name}"}, 404)
                return
            self._send(200, "application/json; charset=utf-8", path.read_bytes())
            return
        if self.path == "/api/models":
            # 模型列表（13.2 设置面板用）：返回类型/描述/当前标记；绝不回传 api_key，
            # api_key_env 只是环境变量名（告诉用户去设哪个变量），不含秘钥本身
            cfg = self.agent.config
            models = [{
                "name": m.get("name", ""),
                "type": m.get("type", "local"),
                "description": m.get("description", ""),
                "api_key_env": m.get("api_key_env", ""),
                "current": m.get("name") == self.agent.model,
            } for m in cfg.models]
            self._send_json({"models": models, "default": cfg.default_model, "auto_route": self.agent.auto_route})
            return
        if self.path == "/api/status":
            # C 方向配套（2026-11-09）：状态面板——设备档位/已加载模型/记忆池/事实数一屏可见
            self._send_json(self.agent.get_status())
            return
        if self.path == "/api/cost":
            # 成本面板：逐模型调用/失败/token/费用 + 合计（单价已折人民币）
            self._send_json(self.agent.get_cost_summary())
            return
        self._send_json({"error": "not found"}, 404)

    # --- POST：对话 + 新对话 + 添加模型 + 切换模型 ---
    def do_POST(self):
        raw_len = int(self.headers.get("Content-Length", 0))
        if raw_len > 4096:  # 设置面板的表单很小，4KB 上限足够，防超大请求
            self._send_json({"error": "请求体过大"}, 413)
            return
        try:
            data = json.loads(self.rfile.read(raw_len).decode("utf-8")) if raw_len else {}
        except json.JSONDecodeError:
            self._send_json({"error": "请求体不是合法 JSON"}, 400)
            return

        if self.path == "/api/chat":
            message = str(data.get("message", "")).strip()
            if not message:
                self._send_json({"error": "message 不能为空"}, 400)
                return
            started = time.perf_counter()
            hits_before = self.agent.experience.stats()["hits"]
            try:
                with self.gate.slot():
                    # 任务13 修复：只有自动路由开着才让 Hermes 重新选模型；
                    # 用户手动切换过（auto_route=False）就尊重锁定，直接用当前模型
                    if self.agent.auto_route:
                        self.agent.route(message)
                    answer, _ = self.agent.process(message)
            except GateRejected:
                self._send_json({"error": "并发已满，请稍后重试"}, 429)
                return
            except Exception as e:  # 模型没启动/网络失败都到这里，页面显示连接错误
                self._send_json({"error": str(e)}, 500)
                return
            cache_hit = self.agent.experience.stats()["hits"] > hits_before
            evidence = chat_evidence(
                self.agent.model,
                (time.perf_counter() - started) * 1000,
                cache_hit=cache_hit,
                contract={"non_empty": True},
                passed=bool(answer.strip()),
                extra={"guard": getattr(self.agent, "last_guard", None),
                       "tokens": getattr(self.agent, "last_usage", None)},
            )
            self._send_json({"answer": answer, "model": self.agent.model, "evidence": evidence})
            return

        if self.path == "/api/plan":
            goal = str(data.get("goal", "")).strip()
            if not goal:
                self._send_json({"error": "goal 不能为空"}, 400)
                return
            from .stepplan import plan

            started = time.perf_counter()
            steps, source = plan(goal, lambda prompt: self.agent.process(prompt)[0])
            evidence = plan_evidence(
                self.agent.model, (time.perf_counter() - started) * 1000, steps, source
            )
            self._send_json({"steps": steps, "source": source, "evidence": evidence})
            return

        if self.path == "/api/chat/stream":
            message = str(data.get("message", "")).strip()
            if not message:
                self._send_json({"error": "message 不能为空"}, 400)
                return
            try:
                with self.gate.slot():
                    self._stream_chat(message)
            except GateRejected:
                self._send_json({"error": "并发已满，请稍后重试"}, 429)
            return

        if self.path == "/api/cancel":
            # 取消当前生成：多线程服务器下，取消请求能被单独处理（流式请求仍在另一线程里跑）
            cancelled = self.agent.cancel_current()
            self._send_json({"ok": True, "cancelled": cancelled})
            return

        if self.path == "/api/new":
            # 与 CLI /new 同一套动作：先 flush 待压缩池（A 方向兜底防丢失），再清历史+摘要
            # 注意：long_term.json（B 方向事实表）跨会话保留，不清
            self.agent.flush_pending()
            self.agent.history = []
            self.agent.summary = ""
            self.agent.pending_pool = []
            self._send_json({"ok": True})
            return

        if self.path == "/api/mode":
            # C 方向配套（2026-11-09）：切换设备档位（标准 / 省资源）
            mode = str(data.get("mode", "")).strip()
            ok = self.agent.set_device_mode(mode)
            if not ok:
                self._send_json({"error": f"档位 '{mode}' 不存在，可选：{'/'.join(self.agent.device_penalties)}"}, 400)
                return
            self._send_json({"ok": True, "device_mode": self.agent.device_mode})
            return

        if self.path == "/api/models":
            # 添加模型（Web 版 /add，13.2 设置面板用）：LBYL 逐项校验，全过才写盘
            name = str(data.get("name", "")).strip()
            api_url = str(data.get("api_url", "")).strip()
            mtype = str(data.get("type", "local")).strip()
            desc = str(data.get("description", "")).strip()
            key_env = str(data.get("api_key_env", "")).strip()
            if not name or not api_url:
                self._send_json({"error": "模型名称和 API 地址不能为空"}, 400)
                return
            if len(name) > 100 or len(api_url) > 300 or len(desc) > 200 or len(key_env) > 100:
                self._send_json({"error": "字段超长"}, 400)
                return
            if not (api_url.startswith("http://") or api_url.startswith("https://")):
                self._send_json({"error": "API 地址必须以 http:// 或 https:// 开头"}, 400)
                return
            if mtype not in ("local", "cloud"):
                self._send_json({"error": "类型只能是 local 或 cloud"}, 400)
                return
            if mtype == "cloud" and not key_env:
                self._send_json({"error": "云端模型必须填 api_key_env（环境变量名），key 不写入配置文件"}, 400)
                return
            # add_model 内部含防重复 + 读→append→写回；返回 (是否成功, 提示)
            ok, msg = self.agent.config.add_model(
                {"name": name, "api_url": api_url, "type": mtype,
                 "description": desc or name, **({"api_key_env": key_env} if key_env else {})}
            )
            if not ok:
                self._send_json({"error": msg}, 400)
                return
            self._send_json({"ok": True})
            return

        if self.path == "/api/auto":
            # 2026-12-14：支持显式 {"on": true|false}；省略 on 时保留旧的取反语义
            if "on" in data:
                new_state = self.agent.set_auto_route(bool(data.get("on")))
            else:
                new_state = self.agent.set_auto_route(not self.agent.auto_route)
            self._send_json({"ok": True, "auto_route": new_state})
            return

        if self.path == "/api/switch":
            # 切换当前模型（Web 版 /switch）：core.switch_model 内部含 LBYL 提示
            name = str(data.get("name", "")).strip()
            if not name:
                self._send_json({"error": "模型名称不能为空"}, 400)
                return
            ok, msg = self.agent.switch_model(name)
            if not ok:
                self._send_json({"error": msg}, 400)
                return
            self._send_json({"ok": True, "model": self.agent.model})
            return

        self._send_json({"error": "not found"}, 404)


def build_server():
    """创建多线程 HTTPServer 实例（构造 agent 可能抛配置异常，交给 main 统一处理）

    用 ThreadingHTTPServer 而不是 HTTPServer：流式请求会长时间占用一个连接，
    单线程模型下取消/状态请求排不进来，取消就永远打不到正在跑的流。
    """
    ChatHandler.agent = YuanHengAgent()
    info = ChatHandler.agent.config.get_model_info(ChatHandler.agent.model) or {}
    limit = parallel_limit(detect(), info.get("footprint_mb", 0))
    ChatHandler.gate = ConcurrencyGate(max_concurrent=limit)
    print(f"  并发上限: {limit}（按内存余量与设备核数）")
    return ThreadingHTTPServer(("127.0.0.1", PORT), ChatHandler)


def main():
    try:
        httpd = build_server()
    except FileNotFoundError as e:
        print(f"\n错误：{e}")
        return
    except (ValueError, KeyError) as e:
        print(f"\n配置错误：{e}")
        return
    print("=" * 50)
    print("  元衡 YuanHeng — 聊天页服务器（V2 任务13.1）")
    print(f"  浏览器打开: http://127.0.0.1:{PORT}")
    print("  按 Ctrl+C 停止")
    print("=" * 50)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\n服务器已停止")
    # 说明：页面形态不触发动态休眠——rest 是 CLI 形态的内存释放机制，会阻塞 HTTP 请求


if __name__ == "__main__":
    main()
