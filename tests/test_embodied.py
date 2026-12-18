"""Week-1 tests for the embodied trigger agent."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1] / "experiments" / "embodied"
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from agent.state_machine import EpisodeState, StateMachine  # noqa: E402
from agent.triggers import TriggerEngine  # noqa: E402
from cloud.schema import validate_reply  # noqa: E402
from hardware.mock_esp32 import MockDevice  # noqa: E402
from memory.db import EpisodeDB  # noqa: E402
from perception.frame_diff import frame_diff  # noqa: E402
from safety.guard import SafetyGuard  # noqa: E402


def test_illegal_transition_rejected():
    sm = StateMachine()
    with pytest.raises(ValueError):
        sm.go(EpisodeState.ACTING)
    sm.go(EpisodeState.TRIGGERED, "test")
    assert sm.state == EpisodeState.TRIGGERED


def test_permission_levels_gate_actions():
    assert SafetyGuard("P1").check_action("forward_5cm").allowed
    assert not SafetyGuard("P1").check_action("retry_left").allowed
    assert not SafetyGuard("P0").check_action("forward_5cm").allowed


def test_schema_requires_allowlisted_action():
    reply = {
        "target_present": True,
        "direction": "left",
        "action": "retry_left",
        "confidence": 0.8,
        "reason_short": "target left",
    }
    errors = validate_reply(reply, ["forward_5cm", "stop"])
    assert any("allowlist" in e for e in errors)
    reply["action"] = "forward_5cm"
    assert validate_reply(reply, ["forward_5cm"]) == []


def test_distance_trigger_uses_hysteresis():
    engine = TriggerEngine({
        "trigger_distance_cm": 20.0,
        "rearm_distance_cm": 22.0,
        "stall_actions": 3,
    })
    assert engine.evaluate({"distance_cm": 19.0}).type == "distance_near"
    assert engine.evaluate({"distance_cm": 19.0}) is None
    assert engine.evaluate({"distance_cm": 23.0}) is None
    assert engine.evaluate({"distance_cm": 18.0}).type == "distance_near"


def test_episode_db_roundtrip(tmp_path):
    db = EpisodeDB(tmp_path / "episodes.db")
    episode_id = db.insert({
        "timestamp": "2026-12-11T00:00:00+0800",
        "trigger_type": "distance_near",
        "trigger_value": 19.0,
        "safety_result": "pass",
        "executed_action": "forward_5cm",
        "outcome": "success",
        "cost_tokens": 10,
    })
    rows = db.all()
    assert len(rows) == 1
    assert rows[0]["episode_id"] == episode_id
    assert rows[0]["outcome"] == "success"


def test_frame_diff_bounds():
    same = bytes([0] * 100)
    assert frame_diff(same, same) == 0.0
    assert frame_diff(same, bytes([255] * 100)) == 1.0


def test_mock_device_reports_effect():
    device = MockDevice({"distance_sequence_cm": [30.0], "command_latency_ms": 0})
    assert device.command("retry_left")["effect"] == "no_change"
    assert device.command("forward_5cm")["effect"] == "success"
