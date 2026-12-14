# SPDX-License-Identifier: LicenseRef-ABPM
"""Bramka z warunkami z danych: droga wynika z wartości, agent nie jest o nią pytany."""

from __future__ import annotations

import pytest

from modules.engine.structured import rule_matches
from modules.engine.tests.test_engine import (  # noqa: F401
    _agent,
    _edge,
    _end,
    _process,
    _run,
    _start,
    _task,
    agent_reply,
)


def _spec(agent: str, *, default: bool = True) -> dict:
    edges = [
        _edge(1, "aml", "g"),
        _edge(2, "g", "odmowa", when={"source": "data:aml.decyzja", "value": "odmowa"}),
        _edge(3, "g", "dalej", when={"source": "data:aml.decyzja", "value": "akceptuj"}),
        _edge(5, "odmowa", "end"),
        _edge(6, "dalej", "end"),
        _edge(7, "recznie", "end"),
    ]
    if default:
        edges.append(_edge(4, "g", "recznie"))
    steps = [
        _task("aml"),
        {"id": "g", "pool": "a", "kind": "gate", "title": "Wynik AML"},
        _task("odmowa"),
        _task("dalej"),
        *([_task("recznie")] if default else []),
        _end(),
    ]
    if not default:
        edges = [e for e in edges if e["source"] != "recznie"]
    return {
        "name": f"Bramka danych {default}",
        "pools": [{"id": "a", "agent_id": agent}],
        "steps": steps,
        "edges": edges,
        "start": "aml",
    }


def _reply(data: str):
    return lambda p: f"Sprawdzone.\n```abpm-data\n{data}\n```" if "Aml" in p else "ok"


@pytest.mark.parametrize(
    ("data", "path", "note"),
    [
        ('{"decyzja": "ODMOWA"}', ["Aml", "Wynik AML", "Odmowa", "Koniec"], "decyzja = odmowa"),
        ('{"decyzja": "akceptuj"}', ["Aml", "Wynik AML", "Dalej", "Koniec"], "decyzja = akceptuj"),
        ("{}", ["Aml", "Wynik AML", "Recznie", "Koniec"], "w pozostałych przypadkach"),
    ],
)
async def test_data_gate_routes_without_agent(
    client,
    container,
    agent_reply,  # noqa: F811
    data,
    path,
    note,
):
    fake = agent_reply(_reply(data))
    pid = await _process(client, _spec(await _agent(client, "Agent A")))
    run = await _run(client, await _start(client, container, pid))
    assert [s["title"] for s in run["steps"]] == path
    assert run["steps"][1]["note"] == note
    assert len(fake.prompts) == 2  # dwa zadania, bramka bez agenta
    assert not any("Możliwe drogi" in p for p in fake.prompts)


async def test_data_gate_without_default_fails_when_nothing_matches(
    client,
    container,
    agent_reply,  # noqa: F811
):
    agent_reply(_reply('{"decyzja": "nie wiem"}'))
    pid = await _process(client, _spec(await _agent(client, "Agent A"), default=False))
    run = await _run(client, await _start(client, container, pid))
    assert run["status"] == "failed"
    assert "Żaden warunek" in run["error"]
    assert run["steps"][1]["output"] == "decyzja: nie wiem"


async def test_data_gate_issues(client):
    agent = await _agent(client, "Agent A")
    spec = _spec(agent)
    spec["edges"][1]["condition"] = "odmowa"  # mieszane rodzaje
    spec["edges"][2]["when"] = {"source": "data:dalej.decyzja", "value": ""}
    pid = (await client.post("/api/processes", json={"name": spec["name"]})).json()["id"]
    r = await client.put(f"/api/processes/{pid}", json=spec)
    codes = {i["code"].removeprefix("processes.") for i in r.json()["issues"]}
    assert {"gate_mixed", "gate_rule"} <= codes
    assert "gate_question" not in codes
    messages = " ".join(i["message"] for i in r.json()["issues"])
    assert "wpisz wartość" in messages and "nie leży przed bramką" in messages


@pytest.mark.parametrize(
    ("value", "op", "expected", "result"),
    [
        (" Odmowa ", "eq", "odmowa", True),
        ("akceptuj", "ne", "odmowa", True),
        (None, "ne", "odmowa", False),
        ("", "eq", "", False),
        (True, "eq", "true", True),
        (False, "eq", "nie", True),
        (1500, "gt", "1000", True),
        ("1 500,50", "gt", "1000", True),
        (10, "eq", "10.0", True),
        ("007", "eq", "7", False),
        ("2026-03-01", "lt", "2026-12-01", True),
        ("abc", "gt", "1", False),
        (["pep", "sankcje"], "contains", "sankc", True),
        (["pep"], "ne", "pep", False),
        ("Lista sankcyjna", "contains", "sankcyjna", True),
    ],
)
def test_rule_matches(value, op, expected, result):
    assert rule_matches(value, op, expected) is result
