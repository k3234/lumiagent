"""Tests for the standalone concurrency gate."""

import threading
import time

import pytest

from yuanheng.gate import ConcurrencyGate, GateRejected


def test_second_acquire_waits_for_release():
    gate = ConcurrencyGate(max_concurrent=1, max_waiting=1, timeout_s=5.0)
    gate.acquire()
    done = []

    def worker():
        gate.acquire()
        done.append(time.monotonic())
        gate.release()

    thread = threading.Thread(target=worker)
    thread.start()
    time.sleep(0.2)
    assert gate.stats()["waiting"] == 1
    assert done == []
    gate.release()
    thread.join(timeout=3)
    assert done, "waiter should acquire after release"


def test_rejects_when_queue_full():
    gate = ConcurrencyGate(max_concurrent=1, max_waiting=0, timeout_s=5.0)
    gate.acquire()
    with pytest.raises(GateRejected):
        gate.acquire()
    assert gate.stats()["rejected"] == 1


def test_times_out_while_waiting():
    gate = ConcurrencyGate(max_concurrent=1, max_waiting=1, timeout_s=0.2)
    gate.acquire()
    started = time.monotonic()
    with pytest.raises(GateRejected):
        gate.acquire()
    assert time.monotonic() - started >= 0.15
    assert gate.stats()["waiting"] == 0


def test_slot_releases_on_exception():
    gate = ConcurrencyGate(max_concurrent=1)
    with pytest.raises(RuntimeError):
        with gate.slot():
            raise RuntimeError("boom")
    assert gate.stats()["active"] == 0
    assert gate.stats()["completed"] == 1


def test_invalid_config():
    with pytest.raises(ValueError):
        ConcurrencyGate(max_concurrent=0)
    with pytest.raises(ValueError):
        ConcurrencyGate(max_waiting=-1)
