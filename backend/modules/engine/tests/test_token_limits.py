# SPDX-License-Identifier: LicenseRef-ABPM
"""Limit tokenów w AI ścieżki systemowej: krok kończy się błędem z powodem, a nie idzie dalej na pustej odpowiedzi."""

from __future__ import annotations

import asyncio

from modules.engine.tests.test_engine import _agent, _edge, _end, _process, _run, _start
from modules.runtime import AiUsage


async def _spent(client, container, tokens: int) -> None:
    me = (await client.get("/api/me")).json()["id"]
    async with container.db.sessionmaker() as s:
        s.add(
            AiUsage(
                source="assist",
                kind="text_assist",
                status="succeeded",
                owner_id=me,
                input_tokens=tokens,
                tokens=tokens,
            )
        )
        await s.commit()
    r = await client.put("/api/limits", json={"scope": "user", "period": "day", "max_tokens": 10})
    assert r.status_code == 200, r.text


async def _ai_process(client, kind: str) -> str:
    agent = await _agent(client, f"Agent {kind}")
    field = {"label": "Opis", "type": "text", "ai": True, "source": "step", "step": "x"}
    return await _process(
        client,
        {
            "name": f"Z polem AI {kind}",
            "pools": [{"id": "a", "agent_id": agent}, {"id": "system", "system": True}],
            "steps": [
                {
                    "id": "x",
                    "pool": "system",
                    "kind": kind,
                    "title": "Krok",
                    "form": {
                        "read_only": kind == "publish",
                        "sections": [{"fields": [{**field, "source": "manual"}]}],
                    },
                },
                _end(),
            ],
            "edges": [_edge(1, "x", "end")],
            "start": "x",
        },
    )


async def _finished(client, container, pid: str, text: str = "") -> dict:
    """Przebieg po zakończeniu także pracy w tle (podsumowanie, opis wyniku)."""
    run_id = await _start(client, container, pid, text)
    while background := list(container.engine._background):
        await asyncio.gather(*background)
    return await _run(client, run_id)


async def test_ai_field_over_the_limit_fails_the_step_with_the_reason(
    client, container, agent_reply
):
    fake = agent_reply(lambda p: "Opis od AI")
    for kind in ("publish", "manual"):
        pid = await _ai_process(client, kind)
        if kind == "publish":
            ok = await _finished(client, container, pid)
            assert ok["status"] == "succeeded" and fake.prompts
            await _spent(client, container, 10)
        asked = len(fake.prompts)
        run = await _finished(client, container, pid, "Zamówienie 7")
        assert run["status"] == "failed", run
        assert "limit tokenów" in run["error"]
        assert len(fake.prompts) == asked  # model nie został zapytany
    assert (await client.get("/api/tasks")).json()["items"] == []
    assert run["summary"] == "Zamówienie 7"  # podsumowanie z danych wejściowych zamiast AI
