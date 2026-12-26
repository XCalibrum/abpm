# SPDX-License-Identifier: LicenseRef-ABPM
"""Grupy zadań i odpowiedź zbiorcza na prawdziwych przebiegach silnika."""

from __future__ import annotations

from datetime import timedelta

import pytest
from sqlalchemy import select

from app.core.db import utcnow
from modules import attention, human, identity
from modules.audit import AuditLog
from modules.engine import ProcessRun
from modules.engine.tests.test_engine import _agent, _edge, _end, _process, _run, _start, _task
from modules.identity import Principal

INPUTS = {
    "sections": [
        {
            "fields": [
                {"label": "Numer", "key": "numer", "type": "text"},
                {"label": "Kwota", "key": "kwota", "type": "text", "required": False},
            ]
        }
    ]
}


def _field(key: str, **extra) -> dict:
    return {
        "label": key.capitalize(),
        "key": key,
        "type": "text",
        "source": "input",
        "path": key,
        **extra,
    }


def _spec(name: str, step: dict) -> dict:
    return {
        "name": name,
        "inputs": INPUTS,
        "pools": [{"id": "system", "system": True}],
        "steps": [
            {"id": "krok", "pool": "system", "title": "Sprawdź", **step},
            {"id": "end", "pool": "system", "kind": "end", "title": "Koniec"},
        ],
        "edges": [_edge(1, "krok", "end")],
        "start": "krok",
    }


def _review(*fields: dict, **step) -> dict:
    return {"kind": "review", "form": {"sections": [{"fields": list(fields)}]}, **step}


ACK = {
    "kind": "manual",
    "ack": True,
    "title": "Info {input:numer}",
    "instructions": "Stałe\nNr {input:numer}",
}


async def _go(client, container, pid: str, **values) -> dict:
    r = await client.post("/api/process-runs", json={"process_id": pid, "values": values})
    assert r.status_code == 201, r.text
    await container.engine.wait(r.json()["id"])
    run = await _run(client, r.json()["id"])
    assert run["status"] == "waiting_human", run
    return run


async def _groups(client) -> list[dict]:
    r = await client.get("/api/attention/groups")
    assert r.status_code == 200, r.text
    return r.json()["items"]


async def _answer(client, key: str, ids: list[str], **body):
    return await client.post(
        f"/api/attention/groups/{key}/answer", json={"task_ids": ids, "decision": "approve", **body}
    )


def _task_id(run: dict) -> str:
    return next(t["id"] for t in run["tasks"] if t["status"] == "open")


async def test_review_group_shows_differences_and_answer_moves_only_listed_runs(client, container):
    pid = await _process(client, _spec("Faktury", _review(_field("numer"), _field("kwota"))))
    runs = [await _go(client, container, pid, numer=f"F{i}", kwota="100") for i in (1, 2, 3)]
    [group] = await _groups(client)
    assert group["count"] == 3 and group["process_name"] == "Faktury"
    view = (await client.get(f"/api/attention/groups/{group['key']}")).json()
    assert view["varying"] == ["numer"] and view["common_values"] == {"kwota": "100"}
    assert [i["values"] for i in view["items"]] == [{"numer": f"F{i}"} for i in (1, 2, 3)]
    # nowa sprawa po otwarciu podglądu: nie ma jej na liście, więc zostaje otwarta
    late = await _go(client, container, pid, numer="F4", kwota="100")
    r = await _answer(client, group["key"], [_task_id(x) for x in runs])
    assert r.status_code == 200, r.text
    assert len(r.json()["done"]) == 3 and r.json()["skipped"] == [] == r.json()["stalled"]
    for run in runs:
        await container.engine.wait(run["id"])
        after = await _run(client, run["id"])
        assert after["status"] == "succeeded" and "Numer: F" in after["result"]
    assert (await _run(client, late["id"]))["status"] == "waiting_human"
    assert await _groups(client) == []  # została jedna sprawa
    async with container.db.sessionmaker() as s:
        single = list(await s.scalars(select(AuditLog).where(AuditLog.action == "task.complete")))
        batch = await s.scalar(select(AuditLog).where(AuditLog.action == "task.batch_complete"))
    assert len(single) == 3 and batch is not None and len(batch.data["tasks"]) == 3


async def test_differences_come_from_whole_group_not_from_page(client, container):
    pid = await _process(client, _spec("Strony", _review(_field("numer"), _field("kwota"))))
    for kwota in ("1", "1", "2"):
        await _go(client, container, pid, numer="F", kwota=kwota)
    [group] = await _groups(client)
    page = (await client.get(f"/api/attention/groups/{group['key']}?limit=2")).json()
    assert page["total"] == 3 and page["varying"] == ["kwota"]
    assert [i["values"]["kwota"] for i in page["items"]] == ["1", "1"]
    rest = (await client.get(f"/api/attention/groups/{group['key']}?limit=2&offset=2")).json()
    assert [i["values"]["kwota"] for i in rest["items"]] == ["2"]


async def test_reject_needs_reason_once_and_closes_all(client, container):
    pid = await _process(client, _spec("Odrzucane", _review(_field("numer"))))
    runs = [await _go(client, container, pid, numer=str(i)) for i in (1, 2)]
    [group] = await _groups(client)
    ids = [_task_id(x) for x in runs]
    bad = await _answer(client, group["key"], ids, decision="reject", text="  ")
    assert bad.status_code == 422 and bad.json()["error"]["issues"][0]["path"] == "text"
    assert (await _groups(client))[0]["count"] == 2
    ok = await _answer(client, group["key"], ids, decision="reject", text="Zły numer")
    assert sorted(ok.json()["done"]) == sorted(ids)
    for run in runs:
        await container.engine.wait(run["id"])
        after = await _run(client, run["id"])
        assert after["status"] == "failed" and "Zły numer" in after["error"]


async def test_vanished_task_is_skipped_and_rest_goes_on(client, container):
    pid = await _process(client, _spec("Znikające", _review(_field("numer"))))
    runs = [await _go(client, container, pid, numer=str(i)) for i in (1, 2, 3, 4)]
    [group] = await _groups(client)
    ids = [_task_id(x) for x in runs]
    await client.post(f"/api/tasks/{ids[0]}/complete", json={"decision": "approve"})
    await client.post(f"/api/process-runs/{runs[1]['id']}/cancel")
    r = (await _answer(client, group["key"], [*ids, "nie-ma"])).json()
    assert r["done"] == ids[2:]
    assert {x["id"]: x["code"] for x in r["skipped"]} == {
        ids[0]: "human.closed",
        ids[1]: "human.closed",
        "nie-ma": "not_found",
    }


async def test_validation_failure_of_one_task_does_not_stop_others(client, container):
    pid = await _process(client, _spec("Walidacja", _review(_field("numer"))))
    runs = [await _go(client, container, pid, numer=str(i)) for i in (1, 2, 3)]
    [group] = await _groups(client)
    ids = [_task_id(x) for x in runs]
    async with (
        container.db.sessionmaker() as s
    ):  # dane przestały pasować do formularza po otwarciu podglądu
        task = await s.get(human.HumanTask, ids[0])
        task.prefill = {}
        await s.commit()
    r = (await _answer(client, group["key"], ids)).json()
    assert r["done"] == ids[1:] and [x["id"] for x in r["skipped"]] == [ids[0]]
    assert (await _run(client, runs[0]["id"]))["status"] == "waiting_human"


async def test_listener_failure_is_reported_and_rest_goes_on(client, container):
    pid = await _process(client, _spec("Nasłuch", _review(_field("numer"))))
    ids = [_task_id(await _go(client, container, pid, numer=str(i))) for i in (1, 2)]
    [group] = await _groups(client)
    seen: list[str] = []

    async def listener(task: human.HumanTask) -> None:
        seen.append(task.id)
        if task.id == ids[0]:
            raise RuntimeError("boom")

    async with container.db.sessionmaker() as s:
        actor = await identity.resolve_principal(s)
        out = await attention.answer(
            s, actor, group["key"], ids, decision="approve", listeners=[listener]
        )
    assert seen == ids == out["done"] and [x["id"] for x in out["stalled"]] == [ids[0]]


async def test_other_step_version_and_kind_do_not_mix(client, container):
    spec = _spec("Wersje", _review(_field("numer")))
    pid = await _process(client, spec)
    old = [await _go(client, container, pid, numer=str(i)) for i in (1, 2)]
    spec["steps"][0]["instructions"] = "Nowe polecenie"
    assert (await client.put(f"/api/processes/{pid}", json=spec)).status_code == 200
    assert (await client.post(f"/api/processes/{pid}/publish", json={})).status_code < 300
    new = await _go(client, container, pid, numer="3")
    [group] = await _groups(client)
    assert group["count"] == 2
    r = (await _answer(client, group["key"], [_task_id(old[0]), _task_id(new)])).json()
    assert r["done"] == [_task_id(old[0])]
    assert [x["code"] for x in r["skipped"]] == ["attention.other_group"]


@pytest.mark.parametrize(
    "step",
    [
        _review(_field("kwota")),  # puste wymagane pole
        _review(_field("kwota", required=False)),  # puste pole do decyzji
        {"kind": "manual", "form": {"sections": [{"fields": [{"label": "Opis"}]}]}},
    ],
)
async def test_tasks_that_need_values_stay_single(client, container, step):
    pid = await _process(client, _spec("Pola", step))
    ids = [_task_id(await _go(client, container, pid, numer=str(i))) for i in (1, 2)]
    assert await _groups(client) == []
    r = (await _answer(client, "x" * 32, ids)).json()
    assert r["done"] == [] and {x["code"] for x in r["skipped"]} == {"attention.other_group"}


async def test_ack_groups_common_text_and_cannot_be_rejected(client, container):
    pid = await _process(client, _spec("Powiadomienia", ACK))
    ids = [_task_id(await _go(client, container, pid, numer=str(i))) for i in (1, 2)]
    [group] = await _groups(client)
    assert group["kind"] == "ack" and group["title"] == ""
    assert group["allow_reject"] is False
    view = (await client.get(f"/api/attention/groups/{group['key']}")).json()
    assert view["common_text"] == "Stałe"
    assert [(i["title"], i["text"]) for i in view["items"]] == [
        ("Info 1", "Nr 1"),
        ("Info 2", "Nr 2"),
    ]
    bad = await _answer(client, group["key"], ids, decision="reject", text="nie")
    assert bad.status_code == 422
    assert (await _answer(client, group["key"], ids)).json()["done"] == ids


async def test_split_tasks_stay_single(client, container):
    async with container.db.sessionmaker() as s:
        users = [identity.User(username=f"os{i}", display_name=f"Os {i}") for i in (1, 2)]
        s.add_all(users)
        await s.commit()
        who = {"user_ids": [u.id for u in users], "split": True}
    pid = await _process(client, _spec("Osobne", {**ACK, "assignees": who}))
    run = await _go(client, container, pid, numer="1")
    await _go(client, container, pid, numer="2")
    assert len(run["tasks"]) == 2 and await _groups(client) == []


async def test_approvals_of_agent_results_group_and_questions_do_not(
    client, container, agent_reply
):
    agent_reply(lambda p: "PYTANIE: Który?" if "Twój krok: „Pytaj”" in p else "Wynik")
    agent = await _agent(client, "Analityk")
    for step in (_task("ocena", approval=True), _task("pytaj", ask_human=True)):
        pid = await _process(
            client,
            {
                "name": step["id"],
                "pools": [{"id": "a", "agent_id": agent}],
                "steps": [step, _end()],
                "edges": [_edge(1, step["id"], "end")],
                "start": step["id"],
            },
        )
        for _ in range(2):
            run = await _run(client, await _start(client, container, pid))
            assert run["status"] == "waiting_human"
    [group] = await _groups(client)
    assert group["kind"] == "approval" and group["count"] == 2


# --- uprawnienia ---------------------------------------------------------------------------------


def _person(user_id: str, *permissions: str) -> Principal:
    return Principal(
        user_id=user_id,
        username=user_id,
        display_name=user_id,
        permissions=frozenset(permissions or ("task.work",)),
        group_ids=frozenset(),
    )


async def _assigned(client, container) -> tuple[list[str], str]:
    """Dwie sprawy wskazane ``u1`` i dwie ``u2``, wszystkie z tego samego kroku (``only``)."""
    pid = await _process(client, _spec("Przydział", _review(_field("numer"))))
    ids = [_task_id(await _go(client, container, pid, numer=str(i))) for i in range(4)]
    async with container.db.sessionmaker() as s:
        for n, task_id in enumerate(ids):
            task = await s.get(human.HumanTask, task_id)
            task.assignees = {"user_ids": ["u1" if n < 2 else "u2"], "group_ids": [], "only": True}
        await s.commit()
    [group] = await _groups(client)  # administrator widzi wszystkie
    assert group["count"] == 4
    return ids, group["key"]


async def test_group_and_answer_never_touch_foreign_tasks(client, container):
    ids, key = await _assigned(client, container)
    client._transport.app.state.identity_stub_principal = _person("u1")
    [group] = await _groups(client)
    assert group["key"] == key and group["count"] == 2
    view = await client.get(f"/api/attention/groups/{key}")
    assert [i["id"] for i in view.json()["items"]] == ids[:2]
    r = (await _answer(client, key, ids)).json()  # cudze id podane wprost
    assert r["done"] == ids[:2]
    assert [(x["id"], x["code"], x["title"]) for x in r["skipped"]] == [
        (ids[2], "not_found", ""),
        (ids[3], "not_found", ""),
    ]
    async with container.db.sessionmaker() as s:
        for task_id in ids[2:]:
            assert (await s.get(human.HumanTask, task_id)).status == "open"


async def test_visible_but_not_decided_tasks_are_left_out(client, container):
    ids, key = await _assigned(client, container)
    async with container.db.sessionmaker() as s:
        for task_id in ids:
            task = await s.get(human.HumanTask, task_id)
            task.assignees = {**task.assignees, "only": False}
        await s.commit()
    human.RUN_ACCESS[:] = [_sees_everything]
    client._transport.app.state.identity_stub_principal = _person("u1")
    assert [g["count"] for g in await _groups(client)] == [2]
    r = (await _answer(client, key, ids[2:])).json()
    assert r["done"] == [] and len(r["skipped"]) == 2
    client._transport.app.state.identity_stub_principal = _person("widz")
    assert await _groups(client) == []
    assert (await client.get(f"/api/attention/groups/{key}")).status_code == 404


def _sees_everything(viewer):
    return select(human.HumanTask.run_id)


async def test_without_permission_no_groups_and_no_answer(client, container):
    ids, key = await _assigned(client, container)
    client._transport.app.state.identity_stub_principal = _person("u1", "process.view")
    assert await _groups(client) == []
    assert (await _answer(client, key, ids)).status_code == 403


async def test_batch_size_is_limited(client):
    too_many = [f"id{i}" for i in range(attention.MAX_BATCH + 1)]
    assert (await _answer(client, "k", too_many)).status_code == 422
    assert (await _answer(client, "k", [])).status_code == 422


async def test_task_taken_by_someone_else_leaves_group_and_is_skipped(client, container):
    pid = await _process(client, _spec("Urlopy", _review(_field("numer"))))
    runs = [await _go(client, container, pid, numer=f"U{i}") for i in (1, 2, 3)]
    [group] = await _groups(client)
    taken = _task_id(runs[0])
    async with container.db.sessionmaker() as s:
        other = Principal(
            user_id="ola", username="ola", display_name="Ola", permissions=frozenset({"*"})
        )
        await human.claims.claim(s, other, await human.get(s, taken))
        await s.commit()
    [left] = await _groups(client)
    assert left["count"] == 2
    r = await _answer(client, group["key"], [_task_id(x) for x in runs])
    assert r.status_code == 200, r.text
    assert len(r.json()["done"]) == 2
    assert [x["code"] for x in r.json()["skipped"]] == ["human.claimed"]


async def test_foreign_cases_do_not_push_own_group_out_of_the_scan(client, container, monkeypatch):
    _ids, key = await _assigned(client, container)  # dwie starsze sprawy u1, dwie nowsze u2
    monkeypatch.setattr("modules.attention.service.MAX_SCAN", 2)
    human.RUN_ACCESS[:] = [_sees_everything]
    client._transport.app.state.identity_stub_principal = _person("u2")
    [group] = await _groups(client)
    assert group["key"] == key and group["count"] == 2


async def test_group_limit_counts_after_permissions(client, container, monkeypatch):
    """Starsze cudze sprawy nie zasłaniają grupy osobie, która ma tylko nowsze."""
    monkeypatch.setattr(attention.service, "MAX_SCAN", 2)
    other = (
        await client.post("/api/users", json={"username": "ola", "roles": ["executor"]})
    ).json()["id"]
    async with container.db.sessionmaker() as s:
        user = await s.get(identity.User, other)
        viewer = await identity.principal_for(s, user)
        owner = (await identity.resolve_principal(s)).user_id
        for number in range(6):
            run = ProcessRun(
                process_id="p", process_version=1, name="Sprawy", spec={}, owner_id=owner
            )
            s.add(run)
            await s.flush()
            who = other if number >= 4 else owner
            s.add(
                human.HumanTask(
                    run_id=run.id,
                    step_id="krok",
                    kind="approval",
                    title="Akceptacja",
                    owner_id=owner,
                    assignees={"user_ids": [who], "only": True},
                    created_at=utcnow() - timedelta(minutes=10 - number),
                )
            )
        await s.commit()
        [group] = await attention.service.list_groups(s, viewer)
    assert group["count"] == 2
