# SPDX-License-Identifier: LicenseRef-ABPM
"""Trudniejsze poprawki: agent budujący zmienia szkic, człowiek zatwierdza różnicę osobnym zadaniem."""

from __future__ import annotations

import asyncio
import json

from modules.repair.tests.test_process_repair import FIX, _fail_step, _step_setup, _tasks

ESCALATE = json.dumps(
    {
        "summary": "Zła ścieżka numeru w kroku zapisu.",
        "fixes": [],
        "needs": [],
        "escalate": "Krok zapisu klienta czyta numer z pola, którego nie ma. Trzeba wskazać o.id.",
    }
)


async def _agent_setting(client, value: str) -> None:
    r = await client.put("/api/settings/repair.agent_id", json={"value": value})
    assert r.status_code == 200, r.text


async def _fix_draft(client) -> None:
    pid = (await client.get("/api/processes")).json()["items"][0]["id"]
    spec = (await client.get(f"/api/processes/{pid}")).json()["spec"]
    spec["steps"][0]["record_map"]["numer"] = "input:o.id"
    r = await client.put(f"/api/processes/{pid}", json=spec)
    assert r.status_code == 200, r.text


async def test_without_agent_setting_escalation_creates_no_process_task(
    client, container, agent_reply
):
    _oid, hook = await _step_setup(client, "input:o.idd")
    agent_reply(lambda p: ESCALATE)
    await _fail_step(client, container, hook)
    assert await _tasks(client, "repair_process") == []
    assert len(await _tasks(client, "repair")) == 1  # wznowienie z danymi dalej jest


async def test_agent_changes_draft_and_user_approves_the_difference_separately(
    client, container, agent_reply
):
    oid, hook = await _step_setup(client, "input:o.idd")
    agent_reply(lambda p: ESCALATE)
    agent = (
        await client.post("/api/agents", json={"name": "Architekt", "role": "Architekt"})
    ).json()
    await _agent_setting(client, agent["id"])
    prompts: list[str] = []

    async def fake_agent(agent_id: str, prompt: str, owner_id: str, key: str) -> tuple[bool, str]:
        prompts.append(prompt)
        assert agent_id == agent["id"]
        await _fix_draft(client)  # agent zmienia tylko szkic
        return True, "Poprawiłem źródło numeru w kroku zapisu."

    container.repair.agent_runner = fake_agent
    run_id = await _fail_step(client, container, hook)
    [first] = await _tasks(client, "repair_process")
    assert first["prefill"]["$repair"]["modes"] == ["agent"]
    assert "Zlec" in first["body"] or "zlec" in first["body"]

    ok = await client.post(
        f"/api/tasks/{first['id']}/complete",
        json={"decision": "approve", "values": {"mode": "agent"}},
    )
    assert ok.status_code == 200, ok.text
    await asyncio.sleep(0.4)
    await container.repair.wait()
    assert "NIE publikuj" in prompts[0] and "o.id" in prompts[0]
    # proces nie został opublikowany bez człowieka
    process = (await client.get("/api/processes")).json()["items"][0]
    assert process["published_version"] == 1

    [second] = [t for t in await _tasks(client, "repair_process") if t["id"] != first["id"]]
    meta = second["prefill"]["$repair"]
    assert meta["modes"] == ["continue", "run"]
    assert "Poprawiłem źródło numeru" in meta["changes"][0]["after"]
    done = await client.post(
        f"/api/tasks/{second['id']}/complete",
        json={"decision": "approve", "values": {"mode": "continue"}},
    )
    assert done.status_code == 200, done.text
    await asyncio.sleep(0.5)
    await container.engine.wait(run_id)
    run = (await client.get(f"/api/process-runs/{run_id}")).json()
    assert run["status"] == "succeeded", run
    rows = (await client.get(f"/api/objects/{oid}/records")).json()["items"]
    assert [x["data"] for x in rows] == [{"numer": "7", "nazwa": "Acme"}]
    assert (await client.get("/api/processes")).json()["items"][0]["published_version"] == 2


async def test_agent_that_changes_nothing_leaves_no_second_task(client, container, agent_reply):
    _oid, hook = await _step_setup(client, "input:o.idd")
    agent_reply(lambda p: ESCALATE)
    agent = (
        await client.post("/api/agents", json={"name": "Architekt", "role": "Architekt"})
    ).json()
    await _agent_setting(client, agent["id"])

    async def lazy(agent_id: str, prompt: str, owner_id: str, key: str) -> tuple[bool, str]:
        return True, "Nic nie zmieniłem."

    container.repair.agent_runner = lazy
    await _fail_step(client, container, hook)
    [first] = await _tasks(client, "repair_process")
    await client.post(
        f"/api/tasks/{first['id']}/complete",
        json={"decision": "approve", "values": {"mode": "agent"}},
    )
    await asyncio.sleep(0.4)
    await container.repair.wait()
    assert await _tasks(client, "repair_process") == []
    case = (await client.get("/api/repair/cases")).json()["items"][0]
    assert case["resolution"]["agent"] == "no_change"


async def test_known_patch_and_agent_are_not_mixed_up(client, container, agent_reply):
    """Gdy asystent umie poprawić sam (``process_patch``), zadanie ma zwykłe tryby, a nie zlecenie agentowi."""
    _oid, hook = await _step_setup(client, "input:o.idd")
    agent_reply(lambda p: FIX)
    agent = (
        await client.post("/api/agents", json={"name": "Architekt", "role": "Architekt"})
    ).json()
    await _agent_setting(client, agent["id"])
    await _fail_step(client, container, hook)
    [task] = await _tasks(client, "repair_process")
    assert task["prefill"]["$repair"]["modes"] == ["continue", "run"]
