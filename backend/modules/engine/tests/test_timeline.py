# SPDX-License-Identifier: LicenseRef-ABPM
from __future__ import annotations

from modules.engine.tests.test_engine import (
    _agent,
    _edge,
    _end,
    _process,
    _start,
    _task,
)


async def _timeline(client, run_id: str) -> dict:
    r = await client.get(f"/api/process-runs/{run_id}/timeline")
    assert r.status_code == 200, r.text
    return r.json()


async def test_timeline_orders_events_with_rounds_and_rework_edge(client, container, agent_reply):
    calls = {"review": 0}

    def reply(p: str) -> str:
        if "Twój krok: „Recenzja”" in p:
            calls["review"] += 1
            return (
                "Za mało.\nWERDYKT: ODRZUCONE brak testów"
                if calls["review"] == 1
                else "OK\nWERDYKT: OK"
            )
        return "Kod v1 token sk-ant-api03-SEKRET-1234567890abcdef"

    agent_reply(reply)
    dev, rev = await _agent(client, "Dev"), await _agent(client, "Rec")
    pid = await _process(
        client,
        {
            "name": "Recenzja",
            "pools": [{"id": "a", "agent_id": dev}, {"id": "r", "agent_id": rev}],
            "steps": [_task("kod"), _task("recenzja", "r"), _end("r")],
            "edges": [
                _edge(1, "kod", "recenzja"),
                _edge(2, "recenzja", "end"),
                _edge(3, "recenzja", "kod", kind="rework"),
            ],
            "start": "kod",
        },
    )
    tl = await _timeline(client, await _start(client, container, pid))
    assert tl["spec"]["steps"], "oś czasu niesie definicję uruchomionego procesu"
    events = tl["events"]
    assert [(e["step_id"], e["round"]) for e in events] == [
        ("kod", 1),
        ("recenzja", 1),
        ("kod", 2),
        ("recenzja", 2),
        ("end", 1),
    ]
    assert [e["seq"] for e in events] == sorted(e["seq"] for e in events)
    assert events[1]["status"] == "rejected" and events[1]["edge"]["kind"] == "rework"
    assert events[0]["edge"] == {"id": "e1", "kind": "next", "source": "kod", "target": "recenzja"}
    assert events[-1]["edge"] is None and tl["status"] == "succeeded"
    assert all(e["duration_ms"] is not None for e in events)
    assert "SEKRET" not in " ".join(e["output"] for e in events)
    # krok agenta mówi, który wykonawca i model go zrobił, koniec procesu nie
    assert events[0]["runtime"] == "scripted" and events[0]["model"]
    assert events[-1]["runtime"] is None and events[-1]["model"] is None


async def test_timeline_marks_error_edge_and_failed_step(client, container, agent_reply):
    agent_reply(lambda p: "FAIL" if "Twój krok: „Ryzyko”" in p else "Obsłużone")
    a, b = await _agent(client, "Agent A"), await _agent(client, "Agent B")
    pid = await _process(
        client,
        {
            "name": "Błąd",
            "pools": [{"id": "a", "agent_id": a}, {"id": "err", "agent_id": b, "error": True}],
            "steps": [
                _task("ryzyko"),
                _end(),
                _task("napraw", "err"),
                _end("err") | {"id": "end2"},
            ],
            "edges": [_edge(1, "ryzyko", "end"), _edge(2, "napraw", "end2")],
            "start": "ryzyko",
        },
    )
    events = (await _timeline(client, await _start(client, container, pid)))["events"]
    assert events[0]["status"] == "failed" and events[0]["note"]
    assert [e["step_id"] for e in events] == ["ryzyko", "napraw", "end2"]


async def test_timeline_of_missing_run_is_404(client):
    assert (await client.get("/api/process-runs/nie-ma/timeline")).status_code == 404
