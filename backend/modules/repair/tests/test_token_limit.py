# SPDX-License-Identifier: LicenseRef-ABPM
"""Limit agentów systemowych: Doktor odmawia od razu, a sprawa naprawy trafia do człowieka z powodem."""

from __future__ import annotations

from modules.repair.tests.test_doctor import _ready
from modules.repair.tests.test_start_repair import ONLY_ORDER, _repair_tasks, _send, _setup
from modules.runtime import AiUsage


async def _system_limit(client, container) -> None:
    async with container.db.sessionmaker() as s:
        s.add(AiUsage(source="repair", kind="repair", status="succeeded", input_tokens=5, tokens=5))
        await s.commit()
    r = await client.put("/api/limits", json={"scope": "system", "period": "day", "max_tokens": 5})
    assert r.status_code == 200, r.text


async def test_doctor_is_refused_at_once(client, container, agent_reply):
    agent_reply(lambda p: "Kurs")
    pid = await _ready(client, container)
    await _system_limit(client, container)
    r = await client.post(f"/api/repair/doctor/{pid}/analyse")
    assert r.status_code == 429 and "limit tokenów" in r.json()["error"]["message"]
    assert (await client.get(f"/api/repair/doctor/{pid}")).json()["case"] is None


async def test_repair_case_reaches_the_human_with_the_reason(client, container, agent_reply):
    fake = agent_reply(lambda p: "{}")
    hook = await _setup(client, ONLY_ORDER, {"orderid": {"event": "Ref"}})
    await _system_limit(client, container)
    await _send(client, container, hook, {"id": "7"})
    [task] = await _repair_tasks(client)
    assert "AI nie przygotowała propozycji" in task["body"] and "limit tokenów" in task["body"]
    assert fake.prompts == []
