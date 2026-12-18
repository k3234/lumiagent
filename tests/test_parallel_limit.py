"""Hardware feedback for concurrency: memory headroom and first-token latency set the slot count."""

import threading
import time

from yuanheng.device_profile import parallel_limit
from yuanheng.gate import ConcurrencyGate


def test_slow_first_token_drops_to_one():
    profile = {"cpu_count": 8, "ram_available_mb": 32768}
    assert parallel_limit(profile, 4392, first_token_ms=3500) == 1


def test_memory_headroom_limits_slots():
    tight = {"cpu_count": 8, "ram_available_mb": 8192}
    roomy = {"cpu_count": 8, "ram_available_mb": 32768}
    assert parallel_limit(tight, 4392) == 1
    assert parallel_limit(roomy, 4392) == 2


def test_two_core_machine_runs_one_task():
    assert parallel_limit({"cpu_count": 2, "ram_available_mb": 32768}, 0) == 1


def test_gate_set_limit_wakes_waiter():
    gate = ConcurrencyGate(max_concurrent=1, max_waiting=1, timeout_s=2)
    gate.acquire()
    entered = []
    thread = threading.Thread(target=lambda: (gate.acquire(), entered.append(True)))
    thread.start()
    time.sleep(0.1)
    assert entered == []
    gate.set_limit(2)
    thread.join(1.5)
    assert entered == [True]
    gate.release()
    gate.release()
