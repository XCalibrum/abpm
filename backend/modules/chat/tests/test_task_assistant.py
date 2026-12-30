# SPDX-License-Identifier: LicenseRef-ABPM
"""Asystent zadania manualnego: rozmowa przy zadaniu, narzędzia tylko w niej i zmiany wyłącznie za zgodą."""

from __future__ import annotations

from typing import Any

import pytest

from modules.human import HumanTask
from modules.mcp_gateway import Grant
from modules.runtime import RunOutcome, RunSpec, RuntimeEvent


class Recorder:
    name = "scripted"

    def __init__(self) -> None:
        self.specs: list[RunSpec] = []

    async def run(self, spec: RunSpec, on_event, cancel) -> RunOutcome:  # type: ignore[no-untyped-def]
        self.specs.append(spec)
        await on_event(RuntimeEvent("session", {"session_id": spec.session_id}))
        return RunOutcome("succeeded", 0, result={"result": "Gotowe"})


@pytest.fixture
def runtime(container):
    fake = Recorder()
    container.runs.runtime = fake
    return fake


FORM = {
    "sections": [
        {
            "fields": [
                {"label": "Kwota", "type": "number", "required": True},
                {
                    "label": "Decyzja",
                    "type": "choice",
                    "options": [{"label": "Tak"}, {"label": "Nie"}],
                },
                {"label": "Uwagi", "type": "textarea"},
            ]
        }
    ]
}


async def _manual_task(client, container, pool: str = "a") -> tuple[str, dict[str, Any]]:
    agent = (await client.post("/api/agents", json={"name": "Doradca"})).json()["id"]
    spec = {
        "name": "Wniosek",
        "start": "s1",
        "pools": [{"id": "a", "agent_id": agent}]
        + ([{"id": "system", "system": True}] if pool == "system" else []),
        "steps": [
            {"id": "s1", "pool": pool, "kind": "manual", "title": "Sprawdź wniosek", "form": FORM},
            {"id": "end", "pool": "a", "kind": "end", "title": "Koniec"},
        ],
        "edges": [{"id": "e1", "source": "s1", "target": "end"}],
    }
    pid = (await client.post("/api/processes", json={"name": "Wniosek"})).json()["id"]
    saved = await client.put(f"/api/processes/{pid}", json=spec)
    assert saved.json()["ready"], saved.json()["issues"]
    await client.post(f"/api/processes/{pid}/publish", json={})
    run = await client.post("/api/process-runs", json={"process_id": pid, "input": "Wniosek 7"})
    await container.engine.wait(run.json()["id"])
    tasks = (await client.get("/api/tasks")).json()["items"]
    return agent, tasks[0]


async def _say(client, container, conv_id: str, text: str) -> dict[str, Any]:
    r = await client.post(f"/api/conversations/{conv_id}/messages", json={"text": text})
    assert r.status_code == 201, r.text
    await container.runs.wait(r.json()["id"])
    return r.json()


async def _call(container, run: dict[str, Any], name: str, args: dict[str, Any]) -> Any:
    grant = Grant("g", run["id"], run["agent_id"], None, frozenset(), frozenset({name}))
    return await container.mcp_builtins[name].handler(grant, args)


async def test_task_in_system_pool_has_no_assistant(client, container, runtime):
    _, task = await _manual_task(client, container, pool="system")
    assert task["assistant"] is None
    r = await client.post(f"/api/tasks/{task['id']}/conversation")
    assert r.status_code == 422


async def test_assistant_proposes_and_nothing_changes_without_consent(client, container, runtime):
    agent, task = await _manual_task(client, container)
    assert task["assistant"]["agent_id"] == agent and task["assistant"]["name"] == "Doradca"
    conv = (await client.post(f"/api/tasks/{task['id']}/conversation")).json()
    again = (await client.post(f"/api/tasks/{task['id']}/conversation")).json()
    assert conv["id"] == again["id"] and conv["task_id"] == task["id"]

    run = await _say(client, container, conv["id"], "Pomóż")
    spec = runtime.specs[-1]
    assert {"mcp__abpm__task_get", "mcp__abpm__task_propose"} <= set(spec.allowed_tools)
    assert "bez zgody człowieka" in spec.system_prompt

    await client.patch(f"/api/tasks/{task['id']}/draft", json={"values": {"uwagi": "moje"}})
    state = await _call(container, run, "task_get", {})
    assert "Wniosek 7" in state["process_context"]
    assert {f["key"]: f.get("value") for f in state["fields"]}["uwagi"] == "moje"

    result = await _call(
        container,
        run,
        "task_propose",
        {"values": {"kwota": 1500, "decyzja": "Tak", "nie_ma": 1}},
    )
    assert result["proposed"] == [
        {"field": "Kwota", "before": "", "after": "1500"},
        {"field": "Decyzja", "before": "", "after": "Tak"},
    ]
    assert len(result["errors"]) == 1
    now = (await client.get(f"/api/tasks/{task['id']}")).json()
    assert "kwota" not in now["draft"]["values"]
    [proposal] = now["proposals"]
    assert proposal["status"] == "pending" and len(proposal["changes"]) == 2

    url = f"/api/tasks/{task['id']}/proposals/{proposal['id']}"
    accepted = (await client.post(url, json={"accept": True})).json()
    assert accepted["draft"]["values"] == {"uwagi": "moje", "kwota": "1500", "decyzja": "tak"}
    assert accepted["draft"]["agent"]["values"].keys() == {"kwota", "decyzja"}
    assert accepted["proposals"][0]["status"] == "accepted"
    assert (await client.post(url, json={"accept": True})).status_code == 409


async def test_rejected_proposal_changes_nothing_and_newer_one_replaces(client, container, runtime):
    _, task = await _manual_task(client, container)
    conv = (await client.post(f"/api/tasks/{task['id']}/conversation")).json()
    run = await _say(client, container, conv["id"], "Pomóż")
    await _call(container, run, "task_propose", {"values": {"kwota": 1}})
    await _call(container, run, "task_propose", {"values": {"kwota": 2}})
    old, new = (await client.get(f"/api/tasks/{task['id']}")).json()["proposals"]
    assert old["status"] == "replaced" and new["status"] == "pending"
    r = await client.post(f"/api/tasks/{task['id']}/proposals/{new['id']}", json={"accept": False})
    assert r.json()["draft"].get("values") is None
    assert r.json()["proposals"][-1]["status"] == "rejected"


async def test_tools_disappear_when_task_is_done(client, container, runtime):
    _, task = await _manual_task(client, container)
    conv = (await client.post(f"/api/tasks/{task['id']}/conversation")).json()
    done = await client.post(
        f"/api/tasks/{task['id']}/complete",
        json={"values": {"kwota": 5, "decyzja": "tak", "uwagi": "ok"}},
    )
    assert done.status_code == 200, done.text
    await _say(client, container, conv["id"], "I co?")
    assert "mcp__abpm__task_propose" not in runtime.specs[-1].allowed_tools
    assert (await client.post(f"/api/tasks/{task['id']}/conversation")).status_code == 409


async def test_person_chooses_another_agent_and_it_is_remembered(client, container, runtime):
    agent, task = await _manual_task(client, container)
    other = (await client.post("/api/agents", json={"name": "Analityk"})).json()["id"]
    url = f"/api/tasks/{task['id']}/assistant"
    seen = (await client.get(url)).json()
    assert seen["agent"]["agent_id"] == agent and seen["total"] == 2
    found = (await client.get(f"{url}/agents?q=anal")).json()
    assert [a["agent_id"] for a in found["items"]] == [other]
    conv = await client.post(f"/api/tasks/{task['id']}/conversation", json={"agent_id": other})
    assert conv.json()["agent_id"] == other
    assert (await client.get(url)).json()["agent"]["agent_id"] == other
    back = await client.post(f"/api/tasks/{task['id']}/conversation", json={"agent_id": agent})
    assert back.json()["agent_id"] == agent
    assert (await client.get(url)).json()["agent"]["agent_id"] == agent


async def test_task_without_step_agent_gets_the_chosen_one_with_context(client, container, runtime):
    agent, task = await _manual_task(client, container, pool="system")
    url = f"/api/tasks/{task['id']}/assistant"
    assert (await client.get(url)).json() == {"agent": None, "total": 1}
    conv = await client.post(f"/api/tasks/{task['id']}/conversation", json={"agent_id": agent})
    run = await _say(client, container, conv.json()["id"], "Pomóż")
    assert "mcp__abpm__task_get" in runtime.specs[-1].allowed_tools
    state = await _call(container, run, "task_get", {})
    assert "Wniosek 7" in state["process_context"]


@pytest.mark.parametrize("kind", ["review", "ack"])
async def test_review_and_ack_tasks_only_read(client, container, runtime, kind):
    agent, found = await _manual_task(client, container)
    async with container.db.sessionmaker() as s:
        task = await s.get(HumanTask, found["id"])
        task.kind = kind
        await s.commit()

    opened = await client.post(f"/api/tasks/{found['id']}/conversation", json={"agent_id": agent})
    assert opened.status_code == 200, opened.text
    run = await _say(client, container, opened.json()["id"], "O co tu chodzi?")

    refused = await _call(container, run, "task_propose", {"values": {"kwota": 5}})
    assert "tylko wyjaśniasz" in refused
    state = await _call(container, run, "task_get", {})
    assert state["fields"]
