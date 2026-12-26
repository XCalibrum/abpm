# SPDX-License-Identifier: LicenseRef-ABPM
"""Ciche przewidywanie na prawdziwych przebiegach silnika: kiedy powstaje, kto je widzi i czego nie zmienia."""

from __future__ import annotations

import json
from datetime import timedelta

import pytest
from sqlalchemy import func, select

from app.core.db import utcnow
from modules import autonomy, human, identity, mcp_gateway
from modules.attention.tests.test_attention import _answer, _go, _groups, _review, _spec, _task_id
from modules.autonomy import service
from modules.autonomy.models import DecisionPrediction
from modules.builder.tests.test_builder_base import _call
from modules.engine import ProcessRun
from modules.engine.tests.test_engine import _agent, _process, _run, agent_reply  # noqa: F401
from modules.human import HumanTask
from modules.identity import sessions

PASSWORD = "Atrapa-Testowa#7x9-test"
AMOUNT = {"label": "Kwota", "key": "kwota", "type": "number", "source": "input", "path": "kwota"}


@pytest.fixture(autouse=True)
def _no_cli(agent_reply):  # noqa: F811
    agent_reply(lambda _prompt: "Gotowe")


async def _seed(container, pid: str, amounts: list[int], *, version: int = 1, **task) -> None:
    """Dawne sprawy: do 200 przyjęte, droższe odrzucone. Każda zamknięta przed powstaniem następnej."""
    async with container.db.sessionmaker() as s:
        sample = await s.scalar(select(ProcessRun).where(ProcessRun.process_id == pid))
        assert sample is not None
        form = next(x for x in sample.spec["steps"] if x["id"] == "krok")["form"]
        at = utcnow() - timedelta(days=30)
        for amount in amounts:
            run = ProcessRun(
                owner_id=sample.owner_id,
                process_id=pid,
                process_version=version,
                name=sample.name,
                spec=sample.spec,
                status="succeeded",
                state={"params": {"kwota": str(amount)}},
                created_at=at,
            )
            s.add(run)
            await s.flush()
            ok = amount <= 200
            fields = {
                "owner_id": sample.owner_id,
                "run_id": run.id,
                "step_id": "krok",
                "kind": "review",
                "title": "Sprawdź",
                "form": form,
                "prefill": {"kwota": amount},
                "status": "done",
                "response": {"decision": "approve", "values": {"kwota": float(amount)}}
                if ok
                else {"decision": "reject", "text": "Za drogo"},
                "created_at": at,
                "completed_at": at + timedelta(minutes=1),
            }
            s.add(HumanTask(**{**fields, **task}))
            at += timedelta(minutes=10)
        await s.commit()


async def _stored(container) -> list[DecisionPrediction]:
    await container.autonomy.drain()
    async with container.db.sessionmaker() as s:
        return list(await s.scalars(select(DecisionPrediction)))


async def _report(client, pid: str, **query) -> dict:
    r = await client.get(f"/api/autonomy/processes/{pid}", params=query)
    assert r.status_code == 200, r.text
    return r.json()


async def _decide(client, container, run: dict, decision: str, **body) -> None:
    r = await client.post(
        f"/api/tasks/{_task_id(run)}/complete", json={"decision": decision, **body}
    )
    assert r.status_code == 200, r.text
    await container.engine.wait(run["id"])


async def test_prediction_is_stored_before_the_decision_and_matches_the_replay(client, container):
    pid = await _process(client, _spec("Zwroty", _review(AMOUNT)))
    first = await _go(client, container, pid, numer="F1", kwota="50")
    [cold] = await _stored(container)
    assert cold.predicted is None and cold.learned_from == 0
    await _seed(container, pid, [(n * 37) % 400 + 1 for n in range(60)])

    second = await _go(client, container, pid, numer="F1", kwota="390")
    made = next(p for p in await _stored(container) if p.task_id == _task_id(second))
    assert (made.predicted, made.baseline) == ("reject", "approve")
    assert [(c["label"], c["op"], c["value"]) for c in made.rule] == [("Kwota", "gt", 200)]
    before = {c.name: getattr(made, c.name) for c in DecisionPrediction.__table__.columns}

    await _decide(client, container, second, "approve")  # człowiek zrobił co innego
    await _decide(client, container, first, "approve")
    after = next(p for p in await _stored(container) if p.task_id == made.task_id)
    assert {c.name: getattr(after, c.name) for c in DecisionPrediction.__table__.columns} == before
    async with container.db.sessionmaker() as s:
        task = await s.get(HumanTask, made.task_id)
        assert task is not None and task.completed_at is not None
        assert task.created_at <= made.made_at < task.completed_at
        # wstecz wychodzi dokładnie to samo, choć historia ma już decyzje późniejsze
        known = await service.history.versions(s, pid)
        past = await service.history.decided(s, pid, "krok", known, offset=0, limit=999)
    again = {d.case.id: p for d, p in service.replay(past)}[made.task_id]
    assert again == service._stored(made)

    out = await _report(client, pid)
    assert (out["live"]["decisions"], out["replay"]["decisions"]) == (2, 62)
    assert out["live"]["verdict"] == "few" and out["live"]["agreement"] is None
    assert 0.6 < out["replay"]["agreement"] < 1 and out["replay"]["lower"] < 1


async def test_prediction_after_the_decision_is_refused(client, container, monkeypatch):
    """Człowiek zdążył przed przewidywaniem: nie ma zapisu, a wiersz z późniejszą datą nie wchodzi do raportu."""
    pid = await _process(client, _spec("Szybkie", _review(AMOUNT)))
    real = service._material

    async def slow(s, task):
        found = await real(s, task)
        await client.post(f"/api/tasks/{task.id}/complete", json={"decision": "approve"})
        return found

    monkeypatch.setattr(service, "_material", slow)
    r = await client.post(
        "/api/process-runs", json={"process_id": pid, "values": {"numer": "F1", "kwota": "5"}}
    )
    await container.engine.wait(r.json()["id"])
    assert await _stored(container) == []
    monkeypatch.undo()
    async with container.db.sessionmaker() as s:
        task = await s.scalar(select(HumanTask))
        assert task is not None and task.status == "done"
        await container.autonomy.predict(task.id)
        assert await s.scalar(select(func.count()).select_from(DecisionPrediction)) == 0
        version = (await service.history.versions(s, pid))[1]
        s.add(
            DecisionPrediction(
                task_id=task.id,
                process_id=pid,
                step_id="krok",
                fingerprint=version.prints["krok"],
                predicted="approve",
            )
        )
        await s.commit()
    assert (await _report(client, pid))["live"]["decisions"] == 0


async def test_nobody_who_decides_can_see_it(client, container):
    pid = await _process(client, _spec("Ukryte", _review(AMOUNT)))
    await _go(client, container, pid, numer="F1", kwota="50")
    await _seed(container, pid, [10] * 40)
    run = await _go(client, container, pid, numer="F1", kwota="60")
    made = [p for p in await _stored(container) if p.predicted]
    assert len(made) == 1
    task_id = _task_id(run)
    seen = []
    for path in (
        "/api/tasks",
        f"/api/tasks/{task_id}",
        f"/api/tasks/{task_id}/claim",
        "/api/attention/groups",
        f"/api/process-runs/{run['id']}",
        "/api/audit",
    ):
        r = await client.get(path)
        assert r.status_code == 200, path
        seen.append(r.text)
    [group] = await _groups(client)
    seen.append((await client.get(f"/api/attention/groups/{group['key']}")).text)
    text = " ".join(seen).lower()
    for word in ("predict", "autonomy", "baseline", "learned_from", made[0].fingerprint):
        assert word not in text, word
    # raport też nie zdradza, że coś czeka
    live = (await _report(client, pid))["live"]
    assert live["decisions"] == 0 and live["steps"][0]["classes"] == []


async def test_failure_never_stops_the_task_or_the_process(client, container, monkeypatch, caplog):
    pid = await _process(client, _spec("Odporne", _review(AMOUNT)))

    async def broken(*_args):
        raise RuntimeError("awaria")

    monkeypatch.setattr(service, "_material", broken)
    run = await _go(client, container, pid, numer="F1", kwota="5")
    assert await _stored(container) == [] and "Nie zapisano przewidywania" in caplog.text
    await _decide(client, container, run, "approve")
    assert (await _run(client, run["id"]))["status"] == "succeeded"

    def worse(*_args):
        raise RuntimeError("awaria")

    human.CREATED[:] = [worse]
    run = await _go(client, container, pid, numer="F1", kwota="5")
    await _decide(client, container, run, "approve")
    assert (await _run(client, run["id"]))["status"] == "succeeded"


async def test_sweep_catches_up_open_tasks_once(client, container):
    note, human.CREATED[:] = list(human.CREATED), []
    pid = await _process(client, _spec("Restart", _review(AMOUNT)))
    await _go(client, container, pid, numer="F1", kwota="5")
    assert await _stored(container) == []
    human.CREATED[:] = note
    assert await container.autonomy.sweep() == 1
    assert len(await _stored(container)) == 1
    assert await container.autonomy.sweep() == 0


async def test_twin_tasks_are_not_measured(client, container):
    assert (await client.put("/api/settings/twin.enabled", json={"value": True})).status_code == 200
    pid = await _process(client, _spec("Próba", _review(AMOUNT)))
    r = await client.post(
        "/api/twin/worlds", json={"process_id": pid, "values": {"numer": "F1", "kwota": "5"}}
    )
    assert r.status_code == 201, r.text
    async with container.db.sessionmaker() as s:
        for run_id in list(await s.scalars(select(ProcessRun.id))):
            await container.engine.wait(run_id)
        [task] = list(await s.scalars(select(HumanTask)))
        assert task.world_id is not None and task.status == "open"
    assert await _stored(container) == [] and await container.autonomy.sweep() == 0
    done = await client.post(
        f"/api/twin/worlds/{r.json()['id']}/tasks/{task.id}/complete", json={"decision": "approve"}
    )
    assert done.status_code == 200, done.text
    out = await _report(client, pid)
    assert out["replay"]["decisions"] == out["live"]["decisions"] == 0


async def test_batch_answer_is_one_decision(client, container):
    pid = await _process(client, _spec("Zbiorcze", _review(AMOUNT)))
    for _ in range(3):
        await _go(client, container, pid, numer="F1", kwota="5")
    await container.autonomy.drain()
    [group] = await _groups(client)
    view = (await client.get(f"/api/attention/groups/{group['key']}")).json()
    r = await _answer(client, group["key"], [i["id"] for i in view["items"]])
    assert len(r.json()["done"]) == 3
    out = await _report(client, pid)
    for mode in ("live", "replay"):
        assert (out[mode]["cases"], out[mode]["decisions"], out[mode]["batches"]) == (3, 1, 1)


async def test_changed_definition_cuts_history_and_going_back_restores_it(client, container):
    spec = _spec("Zmieniany", _review(AMOUNT))
    pid = await _process(client, spec)
    run = await _go(client, container, pid, numer="F1", kwota="5")
    await _decide(client, container, run, "approve")
    assert (await _report(client, pid))["replay"]["decisions"] == 1

    async def publish(instructions: str, title: str = "Sprawdź") -> None:
        steps = [{**spec["steps"][0], "instructions": instructions, "title": title}]
        body = {**spec, "steps": [*steps, *spec["steps"][1:]]}
        assert (await client.put(f"/api/processes/{pid}", json=body)).status_code == 200
        assert (await client.post(f"/api/processes/{pid}/publish", json={})).status_code == 200

    await publish("Sprawdź dokładniej")
    out = (await _report(client, pid))["replay"]
    assert out["decisions"] == 0 and out["steps"][0]["cut"] == 1
    await publish("", title="Tylko inna nazwa")
    out = (await _report(client, pid))["replay"]
    assert out["decisions"] == 1 and out["steps"][0]["cut"] == 0


async def test_required_step_is_counted_apart(client, container):
    pid = await _process(client, _spec("Obowiązkowy", _review(AMOUNT)))
    run = await _go(client, container, pid, numer="F1", kwota="5")
    await _decide(client, container, run, "approve")
    path = f"/api/autonomy/processes/{pid}/steps/krok"
    for _ in range(2):
        assert (await client.put(path, json={"required": True})).status_code == 204
    out = (await _report(client, pid))["replay"]
    assert (out["decisions"], out["required"]) == (0, 1) and out["steps"][0]["required"]
    assert (await client.put(path, json={"required": False})).status_code == 204
    assert (await _report(client, pid))["replay"]["decisions"] == 1
    missing = f"/api/autonomy/processes/{pid}/steps/brak"
    assert (await client.put(missing, json={"required": True})).status_code == 404


async def test_deleting_the_run_deletes_the_prediction(client, container):
    pid = await _process(client, _spec("Usuwane", _review(AMOUNT)))
    run = await _go(client, container, pid, numer="F1", kwota="5")
    await _decide(client, container, run, "approve")
    assert len(await _stored(container)) == 1
    assert (await client.delete(f"/api/process-runs/{run['id']}")).status_code == 204
    assert await _stored(container) == []


async def test_report_is_only_for_people_who_edit_the_process(client, container):
    pid = await _process(client, _spec("Prywatny", _review(AMOUNT)))
    path = f"/api/autonomy/processes/{pid}"
    assert (await client.get(path, params={"target": 0.5})).status_code == 422
    assert (await client.get("/api/autonomy/processes/brak")).status_code == 404
    async with container.db.sessionmaker() as s:
        for name, role in (("jan", "process_author"), ("ola", "executor")):
            user = await identity.service.create_user(s, name, name, [role])
            await sessions.set_password(s, user, PASSWORD)
        await s.commit()
    container.settings.auth_enabled = True
    assert (await client.get(path)).status_code == 401
    assert (await client.put(f"{path}/steps/krok", json={"required": True})).status_code == 401
    for who, status in (("jan", 404), ("ola", 403)):
        r = await client.post(
            "/api/auth/login", json={"username": who, "password": PASSWORD, "bearer": True}
        )
        headers = {"Authorization": f"Bearer {r.json()['token']}"}
        client.cookies.clear()
        assert (await client.get(path, headers=headers)).status_code == status, who
        put = await client.put(f"{path}/steps/krok", json={"required": True}, headers=headers)
        assert put.status_code == status, who
    container.settings.auth_enabled = False


async def test_builder_only_reads_the_report(client, container):
    pid = await _process(client, _spec("Architekt", _review(AMOUNT)))
    async with container.db.sessionmaker() as s:
        uid = (await identity.resolve_principal(s)).user_id
        token = await mcp_gateway.issue(
            s,
            tools=[],
            builtins=["builder_get_autonomy_report"],
            run_id="run-au",
            agent_id="agent-au",
            user_id=uid,
        )
        await s.commit()
    h = {"Authorization": f"Bearer {token}"}
    err, text = await _call(client, h, "builder_get_autonomy_report", process_id=pid)
    out = json.loads(text)
    assert not err and out["replay"]["verdict"] == "few" and out["target"] == 0.9
    err, _text = await _call(client, h, "builder_get_autonomy_report", process_id=pid, target=0.2)
    assert err
    assert set(autonomy.TARGETS) == {0.9, 0.95, 0.99}
