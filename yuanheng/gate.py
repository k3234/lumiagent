"""Standalone concurrency gate: bounded in-flight slots with backpressure rejection."""

import threading
import time
from contextlib import contextmanager


class GateRejected(Exception):
    """Raised when the gate has no free slot and the waiting queue is full or timed out."""


class ConcurrencyGate:
    """Limits in-flight work and rejects instead of queueing without bound."""

    def __init__(self, max_concurrent=2, max_waiting=4, timeout_s=30.0):
        if max_concurrent < 1:
            raise ValueError("max_concurrent must be at least 1")
        if max_waiting < 0:
            raise ValueError("max_waiting must not be negative")
        self.max_concurrent = max_concurrent
        self.max_waiting = max_waiting
        self.timeout_s = timeout_s
        self._cond = threading.Condition()
        self._active = 0
        self._waiting = 0
        self._rejected = 0
        self._completed = 0

    def acquire(self):
        """Takes a slot or raises GateRejected after the wait budget."""
        deadline = time.monotonic() + self.timeout_s
        with self._cond:
            if self._active < self.max_concurrent:
                self._active += 1
                return
            if self._waiting >= self.max_waiting:
                self._rejected += 1
                raise GateRejected("queue is full")
            self._waiting += 1
            try:
                while self._active >= self.max_concurrent:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        self._rejected += 1
                        raise GateRejected("wait timed out")
                    self._cond.wait(remaining)
                self._active += 1
            finally:
                self._waiting -= 1

    def set_limit(self, max_concurrent):
        """Adjusts the slot count at runtime (hardware feedback) and wakes waiters."""
        if int(max_concurrent) < 1:
            raise ValueError("max_concurrent must be at least 1")
        with self._cond:
            self.max_concurrent = int(max_concurrent)
            self._cond.notify_all()

    def release(self):
        """Frees one slot and wakes a waiter."""
        with self._cond:
            if self._active > 0:
                self._active -= 1
                self._completed += 1
            self._cond.notify()

    @contextmanager
    def slot(self):
        """Context manager that always releases the slot."""
        self.acquire()
        try:
            yield
        finally:
            self.release()

    def stats(self):
        with self._cond:
            return {
                "active": self._active,
                "waiting": self._waiting,
                "completed": self._completed,
                "rejected": self._rejected,
            }
