# SPDX-License-Identifier: LicenseRef-ABPM
"""Oś czasu po kawałku (``since``): sklejone kawałki to dokładnie cała oś, a zmiana przeszłości daje całość."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from modules.engine import timeline_delta
from modules.engine.tests.test_engine import _agent, _edge, _end, _process, _start, _task

T0 = datetime(2026, 11, 24, 10, tzinfo=UTC)


def _at(seconds: int | None) -> str | None:
    return None if seconds is None else (T0 + timedelta(seconds=seconds)).isoformat()


def _ev(run: str, seq: int, start: int, end: int | None, **extra: Any) -> dict[str, Any]:
    return {"run_id": run, "seq": seq, "started_at": _at(start), "finished_at": _at(end), **extra}


def _line(*events: dict[str, Any], spec: str = "v1") -> dict[str, Any]:
    return {"run_id": "r", "status": "running", "spec": {"name": spec}, "events": list(events)}


def _merge(held: dict[str, Any] | None, got: dict[str, Any]) -> dict[str, Any]:
    """To samo, co robi ekran."""
    if not got.get("delta"):
        return got
    assert held is not None
    events = {(e["run_id"], e["seq"]): e for e in held["events"] if e["final"]}
    events.update({(e["run_id"], e["seq"]): e for e in got["events"]})
    return {**held, **got, "events": list(events.values())}


def _plain(line: dict[str, Any]) -> list[tuple]:
    return sorted(
        (e["run_id"], e["seq"], e["started_at"], e["finished_at"], e.get("note", ""))
        for e in line["events"]
    )


def test_delta_sends_only_unsettled_events_and_adds_up_to_the_whole() -> None:
    # „Rozdziel” trwa od początku, więc to nie może być zwykły przedrostek listy
    fork = _ev("r", 1, 0, None)
    done = [_ev("b", i, i, i + 1) for i in range(1, 50)]
    first = timeline_delta.apply(_line(fork, *done, _ev("b", 50, 50, None)))
    assert len(first["events"]) == 51 and "delta" not in first

    steps = [fork, *done, _ev("b", 50, 50, 52), _ev("b", 51, 52, None)]
    got = timeline_delta.apply(_line(*steps), first["cursor"])
    assert got["delta"] and "spec" not in got
    assert [(e["run_id"], e["seq"]) for e in got["events"]] == [("r", 1), ("b", 50), ("b", 51)]
    held = _merge(first, got)
    assert _plain(held) == _plain(_line(*steps))

    # nic się nie zmieniło: wraca tylko to, co trwa
    again = timeline_delta.apply(_line(*steps), got["cursor"])
    assert again["delta"] and len(again["events"]) <= 3
    assert _plain(_merge(held, again)) == _plain(_line(*steps))


def test_changed_past_or_definition_returns_the_whole_line() -> None:
    steps = [_ev("r", i, i, i + 1) for i in range(1, 10)]
    first = timeline_delta.apply(_line(*steps))
    cursor = first["cursor"]
    # wznowienie od wcześniejszego kroku unieważnia rekordy
    rewound = timeline_delta.apply(_line(*steps[:3], _ev("r", 10, 40, None)), cursor)
    assert "delta" not in rewound and rewound["spec"] and len(rewound["events"]) == 4
    edited = [{**steps[0], "note": "poprawione"}, *steps[1:]]
    assert "delta" not in timeline_delta.apply(_line(*edited), cursor)
    assert "delta" not in timeline_delta.apply(_line(*steps, spec="v2"), cursor)
    for broken in ("", "abc", "12", "x.y"):
        assert "delta" not in timeline_delta.apply(_line(*steps), broken)


async def test_timeline_endpoint_accepts_since(client, container, agent_reply):
    agent_reply(lambda p: "Gotowe")
    agent = await _agent(client, "Dev")
    pid = await _process(
        client,
        {
            "name": "Kawałki",
            "pools": [{"id": "a", "agent_id": agent}],
            "steps": [_task("pierwszy"), _task("drugi"), _end()],
            "edges": [_edge(1, "pierwszy", "drugi"), _edge(2, "drugi", "end")],
            "start": "pierwszy",
        },
    )
    url = f"/api/process-runs/{await _start(client, container, pid)}/timeline"
    full = (await client.get(url)).json()
    assert full["spec"]["steps"] and full["cursor"] and len(full["events"]) == 3
    part = (await client.get(url, params={"since": full["cursor"]})).json()
    assert part["delta"] and "spec" not in part
    assert len(part["events"]) < 3
    assert _plain(_merge(full, part)) == _plain(full)
    assert "delta" not in (await client.get(url, params={"since": "1.zle"})).json()
