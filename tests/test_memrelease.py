"""yuanheng/memrelease 的三平台调度与失败回退（不依赖当前系统）"""
import pytest

import yuanheng.memrelease as M


def test_dispatch_windows(monkeypatch):
    calls = []
    monkeypatch.setattr(M.platform, "system", lambda: "Windows")
    monkeypatch.setattr(M, "_windows_empty",
                        lambda: calls.append("win") or (True, "Windows", "fake"))
    assert M.release() == (True, "Windows", "fake")
    assert calls == ["win"]


def test_dispatch_linux(monkeypatch):
    calls = []
    monkeypatch.setattr(M.platform, "system", lambda: "Linux")
    monkeypatch.setattr(M, "_linux_trim",
                        lambda: calls.append("linux") or (True, "Linux", "fake"))
    assert M.release() == (True, "Linux", "fake")
    assert calls == ["linux"]


def test_dispatch_darwin(monkeypatch):
    calls = []
    monkeypatch.setattr(M.platform, "system", lambda: "Darwin")
    monkeypatch.setattr(M, "_darwin_relief",
                        lambda: calls.append("mac") or (True, "Darwin", "fake"))
    assert M.release() == (True, "Darwin", "fake")
    assert calls == ["mac"]


def test_unknown_platform_still_runs_gc(monkeypatch):
    monkeypatch.setattr(M.platform, "system", lambda: "Haiku")
    ok, system, detail = M.release()
    assert ok is False and system == "Haiku" and "未支持" in detail


def test_windows_failure_is_reported_not_raised(monkeypatch):
    def boom(_name):
        raise OSError("no psapi")

    monkeypatch.setattr(M.ctypes, "WinDLL", boom, raising=False)
    ok, system, detail = M._windows_empty()
    assert ok is False and system == "Windows" and "no psapi" in detail


def test_linux_without_malloc_trim(monkeypatch):
    class FakeLib:
        pass

    monkeypatch.setattr(M.ctypes, "CDLL", lambda _name: FakeLib())
    ok, system, detail = M._linux_trim()
    assert ok is False and system == "Linux" and "malloc_trim" in detail


def test_darwin_load_failure_is_reported(monkeypatch):
    def boom(_name):
        raise OSError("no libSystem")

    monkeypatch.setattr(M.ctypes, "CDLL", boom)
    ok, system, detail = M._darwin_relief()
    assert ok is False and system == "Darwin" and "no libSystem" in detail
