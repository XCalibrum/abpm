# SPDX-License-Identifier: LicenseRef-ABPM
from __future__ import annotations

from datetime import UTC, datetime

from modules.runtime import AgentRun, metrics


def test_usage_is_normalized_and_missing_is_none_not_zero():
    got = metrics.normalize_usage(
        {"input_tokens": 500, "output_tokens": 200, "cache_read_input_tokens": 100}
    )
    assert got == {
        "input_tokens": 500,
        "output_tokens": 200,
        "cache_read_tokens": 100,
        "cache_write_tokens": None,
    }
    assert set(metrics.normalize_usage({}).values()) == {None}
    assert set(metrics.normalize_usage({"input_tokens": "x", "output_tokens": True}).values()) == {
        None
    }
    # inny dostawca: nazwy OpenAI
    assert (
        metrics.normalize_usage({"prompt_tokens": 3, "completion_tokens": 4})["output_tokens"] == 4
    )


def test_run_metrics_durations_without_system_clock():
    run = AgentRun(
        created_at=datetime(2026, 1, 1, 10, 0, 0, tzinfo=UTC),
        started_at=datetime(2026, 1, 1, 10, 0, 2, tzinfo=UTC),
        finished_at=datetime(2026, 1, 1, 10, 0, 5, 500000, tzinfo=UTC),
        usage={},
        cost_usd=None,
        num_turns=None,
        model=None,
        runtime="claude-cli",
    )
    m = metrics.for_run(run, None, None)
    assert m["wait_ms"] == 2000 and m["duration_ms"] == 3500
    assert m["cost_usd"] is None and m["tool_calls"] is None and m["input_tokens"] is None


def test_totals_sum_known_values_only():
    items = [
        {"duration_ms": 10, "cost_usd": 0.5, "input_tokens": None},
        {"duration_ms": 5, "cost_usd": None, "input_tokens": None},
    ]
    got = metrics.total(items)
    assert got["duration_ms"] == 15 and got["cost_usd"] == 0.5
    assert got["input_tokens"] is None and got["tool_calls"] is None
