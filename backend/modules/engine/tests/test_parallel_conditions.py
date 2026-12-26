# SPDX-License-Identifier: LicenseRef-ABPM
"""Bramka „wszystkimi naraz” z warunkami gałęzi: z danych, słownymi (AI) i bez warunku."""

from __future__ import annotations

from typing import Any

import pytest

from modules.engine.protocol import pick_numbers
from modules.engine.tests.test_engine import (
    _agent,
    _edge,
    _end,
    _process,
    _run,
    _start,
    _task,
)
from modules.engine.tests.test_parallel import _branches, _fork, _join, _settle


def _spec(agent: str, ways: list[dict[str, Any]], **fork: Any) -> dict:
    """``ways``: warunek każdej gałęzi (``{}`` = rusza zawsze), gałęzie to zadania „Lewa”, „Prawa”…"""
    names = ["lewa", "prawa", "trzecia"][: len(ways)]
    edges = [_edge(1, "aml", "rozdziel"), _edge(2, "polacz", "podsumuj")]
    edges.append(_edge(3, "podsumuj", "end"))
    for i, (name, way) in enumerate(zip(names, ways, strict=True)):
        edges.append(_edge(10 + i, "rozdziel", name, **way))
        edges.append(_edge(20 + i, name, "polacz"))
    return {
        "name": "Warunkowy",
        "start": "aml",
        "pools": [{"id": "a", "agent_id": agent}, {"id": "system", "system": True}],
        "steps": [
            _task("aml"),
            _fork(**{"pool": "a", **fork}),
            *[_task(n) for n in names],
            _join(),
            _task("podsumuj"),
            _end(),
        ],
        "edges": edges,
    }


def _reply(picked: str):
    def reply(prompt: str) -> str:
        if "które gałęzie" in prompt:
            return picked
        if "Twój krok: „Aml”" in prompt:
            return 'Sprawdzone.\n```abpm-data\n{"kwota": 500}\n```'
        return "ok"

    return reply


async def _go(client, container, agent_reply, ways, picked: str = "0"):
    fake = agent_reply(_reply(picked))
    agent = await _agent(client, "Analityk")
    pid = await _process(client, _spec(agent, ways))
    run_id = await _start(client, container, pid)
    await _settle(container)
    return fake, run_id, await _run(client, run_id)


BIG = {"when": {"source": "data:aml.kwota", "op": "gt", "value": "1000"}}
SMALL = {"when": {"source": "data:aml.kwota", "op": "lt", "value": "1000"}}


async def test_only_matching_and_unconditional_branches_start(client, container, agent_reply):
    fake, run_id, run = await _go(client, container, agent_reply, [BIG, SMALL, {}])
    assert run["status"] == "succeeded", run
    assert [b.branch_name for b in await _branches(container, run_id)] == ["Gałąź 2", "Gałąź 3"]
    assert not any("które gałęzie" in p for p in fake.prompts)


async def test_ai_decides_about_worded_branches_in_one_question(client, container, agent_reply):
    ways = [{"condition": "klient z zagranicy"}, {"condition": "klient nowy"}, BIG]
    fake, run_id, run = await _go(client, container, agent_reply, ways, "2")
    assert run["status"] == "succeeded", run
    assert [b.branch_name for b in await _branches(container, run_id)] == ["Gałąź 2"]
    (question,) = [p for p in fake.prompts if "które gałęzie" in p]
    assert "1. klient z zagranicy" in question and "2. klient nowy" in question


async def test_no_matching_branch_goes_past_the_join(client, container, agent_reply):
    ways = [BIG, {"condition": "klient nowy"}]
    _fake, run_id, run = await _go(client, container, agent_reply, ways, "0")
    assert run["status"] == "succeeded", run
    assert await _branches(container, run_id) == []
    assert [s["kind"] for s in run["steps"]] == ["task", "fork", "join", "task", "end"]


async def test_unreadable_pick_fails_the_step(client, container, agent_reply):
    ways = [{"condition": "klient nowy"}, {}]
    _fake, run_id, run = await _go(client, container, agent_reply, ways, "chyba tak")
    assert run["status"] == "failed", run
    assert await _branches(container, run_id) == []


@pytest.mark.parametrize(
    ("text", "picked"),
    [("1, 2", {1, 2}), ("2.", {2}), ("0", set()), ("1 i 2", {1, 2}), ("3", None), ("tak", None)],
)
def test_pick_numbers(text, picked):
    assert pick_numbers(text, 2) == picked
