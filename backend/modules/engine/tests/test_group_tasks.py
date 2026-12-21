# SPDX-License-Identifier: LicenseRef-ABPM
"""Zadanie do odhaczenia dla osób i grup z parametrów procesu (powiadomienie dla grupy)."""

from __future__ import annotations

from modules import identity
from modules.engine.tests.test_engine import _complete, _edge, _process, _run

INPUTS = {
    "sections": [
        {
            "fields": [
                {"label": "Odbiorcy", "key": "odbiorcy", "type": "group"},
                {"label": "Tytuł", "key": "tytul", "type": "text"},
                {"label": "Treść", "key": "tresc", "type": "textarea"},
            ]
        }
    ]
}


async def _people(container) -> tuple[str, list[str]]:
    async with container.db.sessionmaker() as s:
        users = [identity.User(username=f"osoba{i}", display_name=f"Osoba {i}") for i in (1, 2)]
        s.add_all(users)
        await s.flush()
        group = await identity.groups.create(s, "Zespół", user_ids=[u.id for u in users])
        await s.commit()
        return group.id, [u.id for u in users]


def _spec(split: bool, **step) -> dict:
    return {
        "name": "Powiadomienie dla grupy",
        "inputs": INPUTS,
        "pools": [{"id": "system", "system": True}],
        "steps": [
            {
                "id": "info",
                "pool": "system",
                "kind": "manual",
                "title": "{input:tytul}",
                "instructions": "{input:tresc}",
                "ack": True,
                "notify": True,
                "assignees": {"sources": ["input:odbiorcy"], "split": split},
                **step,
            },
            {"id": "end", "pool": "system", "kind": "end", "title": "Koniec"},
        ],
        "edges": [_edge(1, "info", "end")],
        "start": "info",
    }


async def _go(client, container, pid: str, group_id: str) -> str:
    r = await client.post(
        "/api/process-runs",
        json={
            "process_id": pid,
            "values": {"odbiorcy": group_id, "tytul": "Przerwa", "tresc": "Serwer stoi o 18."},
        },
    )
    assert r.status_code == 201, r.text
    await container.engine.wait(r.json()["id"])
    return r.json()["id"]


async def test_each_member_gets_own_ack_task_and_run_waits_for_all(client, container):
    group_id, users = await _people(container)
    pid = await _process(client, _spec(True))
    run_id = await _go(client, container, pid, group_id)
    run = await _run(client, run_id)
    assert run["status"] == "waiting_human"
    tasks = run["tasks"]
    assert len(tasks) == 2
    assert {t["kind"] for t in tasks} == {"ack"} and all(t["notify"] for t in tasks)
    assert tasks[0]["title"] == "Przerwa" and tasks[0]["body"] == "Serwer stoi o 18."
    assert sorted(t["assignees"]["user_ids"][0] for t in tasks) == sorted(users)
    assert all(t["assignees"]["only"] for t in tasks)
    await _complete(client, container, tasks[0], run_id)
    assert (await _run(client, run_id))["status"] == "waiting_human"
    await _complete(client, container, tasks[1], run_id, text="Przyjąłem")
    run = await _run(client, run_id)
    assert run["status"] == "succeeded"
    assert "Osoba 1: zrobione" in run["result"] and "komentarz: Przyjąłem" in run["result"]


async def test_shared_task_goes_to_group_and_first_answer_closes_it(client, container):
    group_id, _users = await _people(container)
    pid = await _process(client, _spec(False))
    run_id = await _go(client, container, pid, group_id)
    [task] = (await _run(client, run_id))["tasks"]
    assert task["assignees"]["group_ids"] == [group_id]
    bad = await client.post(f"/api/tasks/{task['id']}/complete", json={"decision": "reject"})
    assert bad.status_code == 422
    await _complete(client, container, task, run_id)
    assert (await _run(client, run_id))["status"] == "succeeded"


async def test_unknown_recipient_fails_step(client, container):
    pid = await _process(client, _spec(True))
    run_id = await _go(client, container, pid, "nie-ma-takiej-grupy")
    run = await _run(client, run_id)
    assert run["status"] == "failed"


async def test_source_must_point_to_user_or_group_param(client):
    spec = _spec(False, assignees={"sources": ["input:tytul"]})
    pid = (await client.post("/api/processes", json={"name": spec["name"]})).json()["id"]
    r = await client.put(f"/api/processes/{pid}", json=spec)
    assert r.status_code == 200
    assert any(i["code"] == "processes.assignee_source" for i in r.json()["issues"])
