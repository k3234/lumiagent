#!/usr/bin/env python3
"""health.py —— 模型池健康状态与熔断器（Provider Health & Circuit Breaker）

定位：模型池的"摘除与放回"机制。纯本地状态判定，零网络调用。
调用方在发请求前问 allow()，拿到结果后调 record_success() / record_failure()。

状态机：
  CLOSED    正常放行；连续失败达阈值 → OPEN
  OPEN      全部拒绝；冷却到期 → HALF_OPEN
  HALF_OPEN 只放一个探测；成功 → CLOSED，失败 → OPEN 且冷却翻倍

铁律：
- 配置类错误（400/401/403/404/422）不熔断：换模型解决不了 Key 错、参数错，
  把 provider 摘掉只会扩大故障面。
- 时钟可注入，测试不 sleep。
- 熔断只影响"选谁"，不改变合规闸与守门结论。
"""
from __future__ import annotations

import time
from enum import Enum
from typing import Callable, Dict, Optional


class CircuitState(Enum):
    """熔断器三态。"""

    CLOSED = "closed"
    OPEN = "open"
    HALF_OPEN = "half_open"


# 可重试的 HTTP 状态：对方暂时不可用，换候选模型有意义
RETRYABLE_STATUS = {408, 425, 429, 500, 502, 503, 504}


def classify_status(status_code: Optional[int]) -> Optional[bool]:
    """HTTP 状态 → True=成功 / False=可重试失败 / None=配置类错误（不计熔断）。

    2xx 成功；RETRYABLE_STATUS 计失败；其余 4xx 视为请求本身有问题。
    """
    if status_code is None:
        return False  # 超时、连接错误等无状态码异常，按可重试失败处理
    if 200 <= status_code < 300:
        return True
    if status_code in RETRYABLE_STATUS:
        return False
    return None


class CircuitBreaker:
    """单个模型（或 provider）的熔断器。

    failure_threshold  连续失败多少次打开
    base_cooldown_s    首次打开后的冷却秒数
    max_cooldown_s     指数退避上限
    clock              可注入时钟（默认 monotonic），测试用它推进时间
    """

    def __init__(
        self,
        name: str,
        *,
        failure_threshold: int = 3,
        base_cooldown_s: float = 30.0,
        max_cooldown_s: float = 300.0,
        clock: Callable[[], float] = time.monotonic,
    ):
        self.name = name
        self.failure_threshold = max(1, failure_threshold)
        self.base_cooldown_s = base_cooldown_s
        self.max_cooldown_s = max_cooldown_s
        self._clock = clock

        self.state = CircuitState.CLOSED
        self._consecutive_failures = 0
        self._open_count = 0          # 累计打开次数，用于退避
        self._opened_at: Optional[float] = None
        self._probe_started_at: Optional[float] = None
        self._probe_used = False

        # 统计（只增不减，供 snapshot / 看板）
        self.success_total = 0
        self.failure_total = 0
        self.ignored_total = 0
        self.last_error: Optional[str] = None

    # ---- 状态查询 ----
    def cooldown_s(self) -> float:
        """本次打开应冷却多久：base × 2^(n-1)，封顶 max。"""
        n = max(1, self._open_count)
        return min(self.base_cooldown_s * 2 ** (n - 1), self.max_cooldown_s)

    def allow(self) -> bool:
        """请求前调用：True 放行，False 表示该模型已被摘除。"""
        now = self._clock()
        if self.state is CircuitState.CLOSED:
            return True

        if self.state is CircuitState.OPEN:
            if self._opened_at is not None and now - self._opened_at >= self.cooldown_s():
                self._enter_half_open(now)
            else:
                return False

        # HALF_OPEN：只放一个探测；探测若超时未回报，租约到期后允许重发
        if self._probe_used:
            lease = self.base_cooldown_s
            if self._probe_started_at is None or now - self._probe_started_at < lease:
                return False
        self._probe_used = True
        self._probe_started_at = now
        return True

    # ---- 结果回收 ----
    def record_success(self) -> None:
        """调用成功：清零连续失败并回到 CLOSED。"""
        self.success_total += 1
        self._consecutive_failures = 0
        self._open_count = 0
        self._opened_at = None
        self._probe_used = False
        self._probe_started_at = None
        self.state = CircuitState.CLOSED

    def record_failure(self, *, retryable: bool = True, error: Optional[str] = None) -> None:
        """调用失败：可重试失败累计并可能熔断；配置类错误只记录不熔断。"""
        if not retryable:
            self.ignored_total += 1
            self.last_error = error or "non-retryable"
            return

        self.failure_total += 1
        self.last_error = error or "failure"
        self._consecutive_failures += 1

        if self.state is CircuitState.HALF_OPEN:
            # 探测失败：立刻重开，退避翻倍
            self._enter_open()
            return

        if self._consecutive_failures >= self.failure_threshold:
            self._enter_open()

    def record_status(self, status_code: Optional[int], error: Optional[str] = None) -> None:
        """按 HTTP 状态码记账；None/可重试 → 失败，配置类 → 忽略。"""
        verdict = classify_status(status_code)
        if verdict is True:
            self.record_success()
        elif verdict is False:
            self.record_failure(retryable=True, error=error or f"status={status_code}")
        else:
            self.record_failure(retryable=False, error=error or f"status={status_code}")

    # ---- 内部状态迁移 ----
    def _enter_open(self) -> None:
        self.state = CircuitState.OPEN
        self._open_count += 1
        self._opened_at = self._clock()
        self._probe_used = False
        self._probe_started_at = None

    def _enter_half_open(self, now: float) -> None:
        self.state = CircuitState.HALF_OPEN
        self._probe_used = False
        self._probe_started_at = None
        self._opened_at = now  # 半开期间仍用该时间判断租约

    # ---- 观测 ----
    def snapshot(self) -> dict:
        """给看板/日志的只读快照。"""
        return {
            "name": self.name,
            "state": self.state.value,
            "consecutive_failures": self._consecutive_failures,
            "open_count": self._open_count,
            "cooldown_s": round(self.cooldown_s(), 1),
            "success_total": self.success_total,
            "failure_total": self.failure_total,
            "ignored_total": self.ignored_total,
            "last_error": self.last_error,
        }

    def __repr__(self) -> str:
        return f"CircuitBreaker(name={self.name!r}, state={self.state.value})"


class ModelHealth:
    """按模型 key 管理一组熔断器；模型池选择器从这里读"谁还能用"。"""

    def __init__(
        self,
        *,
        failure_threshold: int = 3,
        base_cooldown_s: float = 30.0,
        max_cooldown_s: float = 300.0,
        clock: Callable[[], float] = time.monotonic,
    ):
        self._defaults = {
            "failure_threshold": failure_threshold,
            "base_cooldown_s": base_cooldown_s,
            "max_cooldown_s": max_cooldown_s,
        }
        self._clock = clock
        self._breakers: Dict[str, CircuitBreaker] = {}

    def breaker(self, model_key: str) -> CircuitBreaker:
        """取（或惰性创建）某模型的熔断器。"""
        if model_key not in self._breakers:
            self._breakers[model_key] = CircuitBreaker(
                model_key, clock=self._clock, **self._defaults
            )
        return self._breakers[model_key]

    def allow(self, model_key: str) -> bool:
        return self.breaker(model_key).allow()

    def record_success(self, model_key: str) -> None:
        self.breaker(model_key).record_success()

    def record_failure(self, model_key: str, *, retryable: bool = True, error: Optional[str] = None) -> None:
        self.breaker(model_key).record_failure(retryable=retryable, error=error)

    def record_status(self, model_key: str, status_code: Optional[int], error: Optional[str] = None) -> None:
        self.breaker(model_key).record_status(status_code, error=error)

    def healthy(self, model_keys: list[str]) -> list[str]:
        """过滤出当前可用的候选（保持原顺序，供 fallback chain 直接使用）。"""
        return [k for k in model_keys if self.allow(k)]

    def snapshot(self) -> Dict[str, dict]:
        return {k: b.snapshot() for k, b in self._breakers.items()}
