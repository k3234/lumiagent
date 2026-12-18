# tests/test_health.py —— 模型池健康与熔断器：三态迁移 / 退避 / 配置错误豁免

import pytest

from farquest.models.health import (
    CircuitBreaker,
    CircuitState,
    ModelHealth,
    classify_status,
)


class FakeClock:
    """可推进的假时钟，避免测试里 sleep。"""

    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t

    def advance(self, seconds: float):
        self.t += seconds


def make_breaker(clock, **kwargs):
    return CircuitBreaker("deepseek-v4-flash", clock=clock, **kwargs)


def test_starts_closed_and_allows():
    """初始 CLOSED：直接放行。"""
    b = make_breaker(FakeClock())
    assert b.state is CircuitState.CLOSED
    assert b.allow() is True


def test_three_consecutive_failures_open():
    """连续失败达阈值 → OPEN 且拒绝。"""
    clock = FakeClock()
    b = make_breaker(clock, failure_threshold=3)
    b.record_failure()
    b.record_failure()
    assert b.allow() is True                 # 两次失败仍在 CLOSED
    b.record_failure()
    assert b.state is CircuitState.OPEN
    assert b.allow() is False


def test_open_blocks_until_cooldown():
    """冷却未到期一直拒绝；到期转 HALF_OPEN 并放一个探测。"""
    clock = FakeClock()
    b = make_breaker(clock, failure_threshold=1, base_cooldown_s=30.0)
    b.record_failure()
    assert b.allow() is False

    clock.advance(29.9)
    assert b.allow() is False

    clock.advance(0.1)
    assert b.allow() is True
    assert b.state is CircuitState.HALF_OPEN


def test_half_open_allows_single_probe():
    """半开只放一个探测，其余请求继续拒绝。"""
    clock = FakeClock()
    b = make_breaker(clock, failure_threshold=1, base_cooldown_s=10.0)
    b.record_failure()
    clock.advance(10.0)

    assert b.allow() is True
    assert b.allow() is False                # 探测在途，不再放行


def test_probe_success_closes():
    """探测成功 → CLOSED，连续失败与退避计数清零。"""
    clock = FakeClock()
    b = make_breaker(clock, failure_threshold=1, base_cooldown_s=10.0)
    b.record_failure()
    clock.advance(10.0)
    assert b.allow() is True

    b.record_success()
    assert b.state is CircuitState.CLOSED
    assert b.snapshot()["consecutive_failures"] == 0
    assert b.snapshot()["open_count"] == 0
    assert b.allow() is True


def test_probe_failure_reopens_with_backoff():
    """探测失败 → 重新 OPEN，冷却按 2 的幂翻倍。"""
    clock = FakeClock()
    b = make_breaker(clock, failure_threshold=1, base_cooldown_s=30.0, max_cooldown_s=300.0)
    b.record_failure()                        # 第 1 次打开 → 30s
    clock.advance(30.0)
    assert b.allow() is True
    b.record_failure()                        # 第 2 次打开 → 60s

    assert b.state is CircuitState.OPEN
    assert b.cooldown_s() == pytest.approx(60.0)

    clock.advance(59.9)
    assert b.allow() is False
    clock.advance(0.1)
    assert b.allow() is True


def test_cooldown_capped():
    """退避不会无限增长：第 8 次打开应封顶在 max。"""
    clock = FakeClock()
    b = make_breaker(clock, failure_threshold=1, base_cooldown_s=30.0, max_cooldown_s=300.0)
    for _ in range(8):
        b.record_failure()
        clock.advance(b.cooldown_s())
        b.allow()
    assert b.cooldown_s() == pytest.approx(300.0)


def test_config_error_not_counted():
    """401/400 等配置类错误不计熔断，避免误摘 provider。"""
    b = make_breaker(FakeClock(), failure_threshold=1)
    b.record_status(401)
    assert b.state is CircuitState.CLOSED
    assert b.snapshot()["ignored_total"] == 1
    assert b.snapshot()["failure_total"] == 0


def test_success_resets_consecutive():
    """中途成功一次，连续失败计数归零。"""
    clock = FakeClock()
    b = make_breaker(clock, failure_threshold=3)
    b.record_failure()
    b.record_failure()
    b.record_success()
    b.record_failure()
    b.record_failure()
    assert b.state is CircuitState.CLOSED


def test_classify_status_table():
    """状态码分类：2xx 成功 / 5xx·429 可重试 / 4xx 配置类。"""
    assert classify_status(200) is True
    assert classify_status(204) is True
    assert classify_status(429) is False
    assert classify_status(503) is False
    assert classify_status(None) is False
    assert classify_status(401) is None
    assert classify_status(404) is None


def test_model_health_isolated():
    """不同模型互不影响；healthy() 按原顺序过滤。"""
    clock = FakeClock()
    health = ModelHealth(failure_threshold=1, clock=clock)
    health.record_failure("glm")
    assert health.allow("glm") is False
    assert health.allow("deepseek-v4-flash") is True
    assert health.healthy(["glm", "deepseek-v4-flash", "kimi"]) == [
        "deepseek-v4-flash",
        "kimi",
    ]


def test_snapshot_fields():
    """快照字段齐全，可直接落日志。"""
    b = make_breaker(FakeClock())
    b.record_success()
    snap = b.snapshot()
    assert set(snap) == {
        "name",
        "state",
        "consecutive_failures",
        "open_count",
        "cooldown_s",
        "success_total",
        "failure_total",
        "ignored_total",
        "last_error",
    }
