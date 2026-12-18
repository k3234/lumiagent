"""Tests for the one-line resource dashboard."""

from yuanheng import dashboard


def setup_function():
    dashboard.reset()


def test_line_contains_required_fields():
    text = dashboard.line("qwen2.5:7b", 1.234, cost=0.0021, hit=False, context_tokens=4096)
    assert "model=qwen2.5:7b" in text
    assert "lat=1.23s" in text
    assert "cost=0.0021" in text
    assert "hit=0" in text
    assert "ctx=4096" in text


def test_missing_context_prints_question_mark():
    assert "ctx=?" in dashboard.line("m", 0.5)


def test_summary_tracks_hits_and_totals():
    dashboard.line("m", 2.0, cost=0.01, hit=True)
    dashboard.line("m", 0.1, cost=0.0, hit=True)
    dashboard.line("m", 4.0, cost=0.02)
    stats = dashboard.summary()
    assert stats["calls"] == 3
    assert stats["hits"] == 2
    assert stats["hit_rate"] == 0.667
    assert stats["mean_latency_s"] == 2.03
    assert stats["total_cost"] == 0.03


def test_reset_clears_totals():
    dashboard.line("m", 1.0)
    dashboard.reset()
    assert dashboard.summary()["calls"] == 0


def test_negative_values_are_clamped():
    dashboard.line("m", -5.0, cost=-1.0)
    stats = dashboard.summary()
    assert stats["mean_latency_s"] == 0.0
    assert stats["total_cost"] == 0.0
