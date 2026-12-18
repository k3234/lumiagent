"""任务15 执行器注册表（Worker Registry）——boss 层"分派→收回"的最小实现

职责：登记所有可被元衡分派任务的执行器（worker），提供统一 dispatch() 入口；
     内置工具（native，只读自动放行）+ echo_worker（subprocess 假 Worker，先通分派协议）。
护栏：成本熔断 k_max = B // c（预算 B=50k token，单步成本 c=8k → 最多 6 步强制停）；
     外部 agent（codex/trae）属最高危执行器，本版不接入（挂任务14 后评估）。
来源：2026-11-08 定位升级（元衡=任务中枢 boss）后落地的第一个开发位。
"""

import os          # 内置工具 list_dir 用：列目录
import platform    # 内置工具 sys_info 用：系统信息
import subprocess  # echo_worker 用：子进程适配器（未来外部 agent 也走这条路）
import sys         # 取当前 Python 解释器路径，保证跨平台

__version__ = "1.0.0"  # 任务15-1：内置工具 + echo_worker + 熔断


class WorkerHub:
    """执行器注册表：所有"干活的手"都在这里登记，boss 只跟 dispatch() 打交道"""

    def __init__(self, budget=50000, cost_per_step=8000):
        """初始化注册表和熔断参数

        Args:
            budget: 总预算 B（按 token 估算，默认 50k）
            cost_per_step: 单步成本 c（一次外部分派的估算开销，默认 8k）
        """
        self.workers = {}              # 注册表：{名字: {type, risk, description, run}}
        self.budget = budget           # 总预算 B
        self.cost_per_step = cost_per_step  # 单步成本 c
        # 熔断上限：k_max = B // c，50k // 8k = 6 步，超了强制停（保底不烧穿）
        self.k_max = budget // cost_per_step
        self.steps_used = 0            # 本会话已用步数（只统计 subprocess 类，native 免费不计）

        self._register_builtin()       # 登记三个内置执行器

    def _register_builtin(self):
        """登记内置执行器：两个只读 native 工具 + 一个 subprocess 假 Worker"""
        self.workers["sys_info"] = {
            "type": "native", "risk": "low", "description": "查看本机系统信息（只读）",
            "run": self._sys_info,
        }
        self.workers["list_dir"] = {
            "type": "native", "risk": "low", "description": "列出指定目录内容（只读，默认当前目录）",
            "run": self._list_dir,
        }
        self.workers["echo_worker"] = {
            "type": "subprocess", "risk": "medium", "description": "subprocess 假 Worker：原样返回收到的任务（分派协议联调用）",
            "run": self._echo_worker,
        }

    def _sys_info(self, args_text):
        """native 工具：本机系统信息（只读，零风险）"""
        info = (
            f"系统：{platform.system()} {platform.release()}\n"
            f"Python：{platform.python_version()}\n"
            f"CPU 线程数：{os.cpu_count()}"
        )
        return True, info

    def _list_dir(self, args_text):
        """native 工具：列目录（只读；LBYL 先查路径存在再列，防崩主流程）"""
        path = args_text.strip() or "."   # 不给路径就默认当前目录
        if not os.path.isdir(path):       # LBYL：路径不存在直接报错返回，不抛异常
            return False, f"路径不存在或不是目录：{path}"
        entries = os.listdir(path)
        if not entries:
            return True, f"{path}（空目录）"
        return True, f"{path} 共 {len(entries)} 项：\n  " + "\n  ".join(entries[:20])

    def _echo_worker(self, args_text):
        """subprocess 假 Worker：把任务文本交给子进程原样打印，验证分派协议全链路

        为什么用 python -c 而不是 shell echo：不经过 shell 就没有注入风险，
        且 Windows/macOS/Linux 行为一致（未来 codex/trae 适配器同走 subprocess）。
        """
        if not args_text.strip():
            return False, "echo_worker 需要任务文本，用法：/do echo_worker <内容>"
        try:
            result = subprocess.run(
                [sys.executable, "-c", "import sys; print(' '.join(sys.argv[1:]))", args_text],
                capture_output=True, text=True, timeout=10, encoding="utf-8",
            )
        except subprocess.TimeoutExpired:
            return False, "echo_worker 超时（10 秒上限）"
        if result.returncode != 0:       # 子进程自己崩了：把 stderr 透传，不吞错
            return False, f"子进程退出码 {result.returncode}：{result.stderr.strip()[:100]}"
        return True, result.stdout.strip()

    def dispatch(self, worker_name, args_text):
        """统一分派入口：boss 层只调这一个方法——分派 → 收回结果

        Args:
            worker_name: 执行器名字（须已在注册表中）
            args_text: 任务文本（原样传给执行器）
        Returns:
            (ok, output)：ok=是否成功收回；output=执行结果或错误说明
        """
        # LBYL：没登记的名字直接拒绝，提示可用清单
        if worker_name not in self.workers:
            known = "、".join(self.workers.keys())
            return False, f"没有叫 '{worker_name}' 的执行器，可用：{known}（/workers 查看）"
        worker = self.workers[worker_name]
        # 熔断闸门：只拦有真实开销的 subprocess 类；native 免费放行
        if worker["type"] == "subprocess":
            if self.steps_used >= self.k_max:
                return False, (
                    f"成本熔断：本会话已用 {self.steps_used}/{self.k_max} 步"
                    f"（预算 {self.budget}，单步 {self.cost_per_step}），强制停止，请 /new 会话或调高预算"
                )
            self.steps_used += 1
        ok, output = worker["run"](args_text)
        return ok, output

    def status_line(self):
        """给 CLI 的一行状态：熔断进度（native 不计数，所以通常从 0 开始）"""
        return f"熔断进度：{self.steps_used}/{self.k_max} 步（预算 {self.budget} ÷ 单步 {self.cost_per_step}）"
