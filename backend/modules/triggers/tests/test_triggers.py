# SPDX-License-Identifier: LicenseRef-ABPM
from __future__ import annotations

import asyncio
from datetime import timedelta

from sqlalchemy import select, update

from app.core.db import utcnow
from modules.runtime import RunOutcome
from modules.triggers import ScheduleState, TriggerEvent, service


async def _pub(client, pid: str) -> None:
    """Publikuje szkic (przebiegi i wyzwalacze działają tylko na opublikowanej wersji); bez błędu, gdy nie ma zmian."""
    await client.post(f"/api/processes/{pid}/publish", json={})


class _Runtime:
    name = "scripted"

    async def run(self, spec, on_event, cancel):  # type: ignore[no-untyped-def]
        return RunOutcome("succeeded", 0, result={"result": "ok"})


INPUTS = {"sections": [{"fields": [{"label": "Klient", "type": "text", "required": False}]}]}
KEYS = ("name", "description", "pools", "steps", "edges", "start", "trigger", "inputs")


def _process_spec(agent: str, trigger: dict, inputs: dict | None = None) -> dict:
    return {
        "name": "Reaguje",
        "pools": [{"id": "a", "agent_id": agent}],
        "steps": [
            {"id": "k1", "pool": "a", "kind": "task", "title": "K"},
            {"id": "end", "pool": "a", "kind": "end", "title": "Koniec"},
        ],
        "edges": [{"id": "e1", "source": "k1", "target": "end"}],
        "start": "k1",
        "trigger": trigger,
        **({"inputs": inputs} if inputs else {}),
    }


async def _setup(client, container, trigger: dict, inputs: dict | None = None) -> str:
    container.runs.runtime = _Runtime()
    agent = (await client.post("/api/agents", json={"name": "Agent", "role": "Analityk"})).json()[
        "id"
    ]
    pid = (await client.post("/api/processes", json={"name": "Reaguje"})).json()["id"]
    r = await client.put(f"/api/processes/{pid}", json=_process_spec(agent, trigger, inputs))
    await _pub(client, pid)
    assert r.status_code == 200 and r.json()["ready"], r.text
    return pid


async def _put_spec(client, pid: str, spec: dict) -> None:
    r = await client.put(f"/api/processes/{pid}", json={k: spec[k] for k in KEYS if k in spec})
    await _pub(client, pid)
    assert r.status_code == 200, r.text


async def _hook(client, event: str = "nowe_zgloszenie") -> dict:
    r = await client.post(
        "/api/trigger-services", json={"name": "Jira", "kind": "webhook", "event_name": event}
    )
    assert r.status_code == 201, r.text
    return r.json()


async def _runs(client) -> list[dict]:
    return (await client.get("/api/process-runs")).json()["items"]


async def test_webhook_starts_listening_process_with_payload_mapped_to_inputs(client, container):
    await _setup(client, container, {"kind": "event", "event": "nowe_zgloszenie"}, INPUTS)
    hook = await _hook(client)
    assert hook["token"] and hook["hook_path"].endswith(hook["token"])
    assert "token_hash" not in hook["config"]  # skrót nie wycieka
    r = await client.post(hook["hook_path"], json={"klient": "ACME", "id": 7})
    assert r.status_code == 202 and r.json()["duplicate"] is False
    await asyncio.sleep(0.3)
    await container.triggers.retry_pending()
    runs = await _runs(client)
    assert len(runs) == 1
    detail = (await client.get(f"/api/process-runs/{runs[0]['id']}")).json()
    assert "Klient: ACME" in detail["input"] and "Zdarzenie" in detail["input"]
    events = (await client.get(f"/api/trigger-services/{hook['id']}/events")).json()["items"]
    assert events[0]["status"] == "done" and events[0]["runs"] == [runs[0]["id"]]


async def test_idempotency_key_dedupes_redelivery(client, container):
    await _setup(client, container, {"kind": "event", "event": "nowe_zgloszenie"})
    hook = await _hook(client)
    first = await client.post(hook["hook_path"], json={"a": 1}, headers={"Idempotency-Key": "abc"})
    again = await client.post(hook["hook_path"], json={"a": 1}, headers={"Idempotency-Key": "abc"})
    assert (
        again.json()["duplicate"] is True and again.json()["event_id"] == first.json()["event_id"]
    )
    await asyncio.sleep(0.3)
    assert len(await _runs(client)) == 1


async def test_unknown_or_disabled_token_is_404_and_rotation_invalidates_old(client, container):
    await _setup(client, container, {"kind": "event", "event": "nowe_zgloszenie"})
    hook = await _hook(client)
    assert (await client.post("/api/hooks/zly-token", json={})).status_code == 404
    new = (await client.post(f"/api/trigger-services/{hook['id']}/token")).json()
    assert (await client.post(hook["hook_path"], json={})).status_code == 404
    assert (await client.post(new["hook_path"], json={})).status_code == 202
    await client.put(
        f"/api/trigger-services/{hook['id']}",
        json={"name": "Jira", "event_name": "nowe_zgloszenie", "enabled": False},
    )
    assert (await client.post(new["hook_path"], json={})).status_code == 404
    big = await client.post(new["hook_path"], content=b"x" * (300 * 1024))
    assert big.status_code in (404, 413)


async def test_pending_event_survives_restart_and_is_not_started_twice(client, container):
    await _setup(client, container, {"kind": "event", "event": "nowe_zgloszenie"})
    hook = await _hook(client)
    # zdarzenie zapisane, ale proces nie zdążył wystartować (awaria/restart w trakcie)
    async with container.db.sessionmaker() as s:
        event, fresh = await service.ingest(s, await service.get(s, hook["id"]), {"x": 1}, "k1")
        event_id = event.id
    assert fresh and await _runs(client) == []
    # „po restarcie”: pętla odbiera czekające zdarzenia
    await container.triggers.retry_pending()
    await container.triggers.retry_pending()  # drugi cykl nic już nie uruchamia
    assert len(await _runs(client)) == 1
    async with container.db.sessionmaker() as s:
        row = await s.get(TriggerEvent, event_id)
        assert row.status == "done" and row.attempts == 1


async def test_bad_data_fails_at_once_and_replay_after_fix_starts_process(client, container):
    pid = await _setup(client, container, {"kind": "event", "event": "nowe_zgloszenie"}, INPUTS)
    hook = await _hook(client)
    spec = (await client.get(f"/api/processes/{pid}")).json()["spec"]
    spec["inputs"]["sections"][0]["fields"][0]["required"] = (
        True  # parametr wymagany, a zdarzenie go nie niesie
    )
    await _put_spec(client, pid, spec)
    async with container.db.sessionmaker() as s:
        event, _ = await service.ingest(s, await service.get(s, hook["id"]), {"id": 5}, "k-fail")
        event_id = event.id
    await container.triggers.dispatch(event_id)
    async with container.db.sessionmaker() as s:
        row = await s.get(TriggerEvent, event_id)
        # błąd danych nie zmieni się przy ponowieniu: koniec prób od razu, z powodem
        assert row.status == "failed" and row.attempts == 1 and "Klient" in (row.error or "")
        assert row.processed_at is not None
    await container.triggers.retry_pending()
    assert await _runs(client) == []
    # poprawka procesu: parametr z pola zdarzenia, potem ponowne przetworzenie z dziennika
    spec["trigger"]["params"] = {"klient": {"event": "id"}}
    await _put_spec(client, pid, spec)
    r = await client.post(f"/api/trigger-services/{hook['id']}/events/{event_id}/replay")
    assert r.status_code == 202 and r.json()["status"] == "done", r.text
    runs = await _runs(client)
    assert len(runs) == 1
    again = await client.post(f"/api/trigger-services/{hook['id']}/events/{event_id}/replay")
    assert again.status_code == 409  # przetworzone nie startuje drugi raz
    events = (await client.get(f"/api/trigger-services/{hook['id']}/events")).json()["items"]
    assert events[0]["started"] == [
        {"process_id": pid, "process": "Reaguje", "run_id": runs[0]["id"]}
    ]


async def test_transient_start_error_is_retried_then_gives_up(client, container, monkeypatch):
    await _setup(client, container, {"kind": "event", "event": "nowe_zgloszenie"})
    hook = await _hook(client)

    async def broken(*_a, **_k):  # type: ignore[no-untyped-def]
        raise RuntimeError("baza chwilowo zajęta")

    monkeypatch.setattr(container.triggers.engine, "start", broken)
    async with container.db.sessionmaker() as s:
        event, _ = await service.ingest(s, await service.get(s, hook["id"]), {}, "k-tr")
        event_id = event.id
    await container.triggers.dispatch(event_id)
    async with container.db.sessionmaker() as s:
        row = await s.get(TriggerEvent, event_id)
        assert row.status == "pending" and "zajęta" in (row.error or "")
    for _ in range(service.MAX_ATTEMPTS):
        await container.triggers.dispatch(event_id)
    async with container.db.sessionmaker() as s:
        row = await s.get(TriggerEvent, event_id)
        assert row.status == "failed" and row.attempts == service.MAX_ATTEMPTS


async def test_event_without_listening_process_is_kept_as_unmatched_and_replayable(
    client, container
):
    pid = await _setup(client, container, {"kind": "manual"})
    hook = await _hook(client)
    r = await client.post(hook["hook_path"], json={"a": 1})
    event_id = r.json()["event_id"]
    await asyncio.sleep(0.3)
    log = (await client.get(f"/api/trigger-services/{hook['id']}/events")).json()
    assert log["total"] == 1 and log["items"][0]["status"] == "unmatched"
    assert "nowe_zgloszenie" in log["items"][0]["error"]
    only = await client.get(f"/api/trigger-services/{hook['id']}/events?status=failed")
    assert only.json()["total"] == 0
    stats = (await client.get(f"/api/trigger-services/{hook['id']}")).json()["events"]
    assert stats["counts"] == {"unmatched": 1} and stats["last_at"]
    # proces zaczyna nasłuchiwać: zaległe zdarzenia przetwarza się zbiorczo
    spec = (await client.get(f"/api/processes/{pid}")).json()["spec"]
    spec["trigger"] = {"kind": "event", "event": "nowe_zgloszenie"}
    await _put_spec(client, pid, spec)
    r = await client.post(f"/api/trigger-services/{hook['id']}/events/replay")
    assert r.json() == {"count": 1}
    assert len(await _runs(client)) == 1
    async with container.db.sessionmaker() as s:
        assert (await s.get(TriggerEvent, event_id)).status == "done"


async def test_event_sample_falls_back_to_last_received_message(client, container):
    hook = await _hook(client, "bez_przykladu")
    got = await client.get("/api/trigger-services/event-sample", params={"event": "bez_przykladu"})
    assert got.json()["payload"] is None
    await client.post(hook["hook_path"], json={"order": {"id": "Z1"}})
    await client.post(hook["hook_path"], json={"order": {"id": "Z2"}})
    got = await client.get("/api/trigger-services/event-sample", params={"event": "bez_przykladu"})
    assert got.json()["payload"] == {"order": {"id": "Z2"}}


async def test_empty_event_field_reference_is_an_issue(client, container):
    pid = await _setup(client, container, {"kind": "event", "event": "x"}, INPUTS)
    spec = (await client.get(f"/api/processes/{pid}")).json()["spec"]
    spec["trigger"]["params"] = {"klient": {"event": " "}}
    r = await client.put(f"/api/processes/{pid}", json={k: spec[k] for k in KEYS if k in spec})
    assert not r.json()["ready"]
    assert any(i["code"] == "processes.trigger_param_event" for i in r.json()["issues"])


async def _schedule(client, pid: str, cron: str = "0 8 * * *", params: dict | None = None) -> dict:
    r = await client.post(
        "/api/trigger-services",
        json={
            "name": "Co rano",
            "kind": "schedule",
            "config": {"cron": cron, "processes": [{"process_id": pid, "params": params or {}}]},
        },
    )
    assert r.status_code == 201, r.text
    return r.json()


async def _make_due(container, sid: str, ago: timedelta) -> None:
    async with container.db.sessionmaker() as s:
        await s.execute(
            update(ScheduleState)
            .where(ScheduleState.service_id == sid)
            .values(next_at=utcnow() - ago)
        )
        await s.commit()


async def test_schedule_service_fires_process_with_params_and_logs_each_run(client, container):
    pid = await _setup(client, container, {"kind": "manual"}, INPUTS)
    svc = await _schedule(client, pid, params={"klient": "ACME"})
    assert svc["event_name"] == "" and svc["config"]["cron"] == "0 8 * * *"
    assert await container.triggers.schedule_tick() == 0  # pierwszy cykl tylko zakłada stan
    info = (await client.get(f"/api/trigger-services/{svc['id']}")).json()
    assert info["schedule"]["next_at"] and info["schedule"]["prev_at"] < info["schedule"]["next_at"]
    assert info["schedule"]["processes"] == [{"id": pid, "name": "Reaguje"}]
    assert info["processes"] == [{"id": pid, "name": "Reaguje", "inactive": None}]
    # symulacja: serwer stał, termin minął dawno temu
    await _make_due(container, svc["id"], timedelta(days=3))
    assert await container.triggers.schedule_tick() == 1  # zaległość wykonana raz
    assert await container.triggers.schedule_tick() == 0  # i nie powtarza się
    runs = await _runs(client)
    assert len(runs) == 1
    detail = (await client.get(f"/api/process-runs/{runs[0]['id']}")).json()
    assert "Klient: ACME" in detail["input"] and "Co rano" in detail["input"]
    log = (await client.get(f"/api/trigger-services/{svc['id']}/events")).json()["items"]
    assert log[0]["status"] == "done" and log[0]["payload"] == {"Reaguje": {"klient": "ACME"}}
    assert log[0]["source"].startswith("schedule:") and log[0]["runs"] == [runs[0]["id"]]
    listed = (await client.get("/api/trigger-services")).json()["items"][0]
    assert (
        listed["schedule"]["last_at"]
        and listed["schedule"]["next_at"] > listed["schedule"]["last_at"]
    )


async def test_run_now_starts_process_outside_schedule_and_unpublished_is_unmatched(
    client, container
):
    pid = await _setup(client, container, {"kind": "manual"})
    svc = await _schedule(client, pid)
    r = await client.post(f"/api/trigger-services/{svc['id']}/run-now")
    assert r.status_code == 202 and r.json()["status"] == "done" and len(r.json()["runs"]) == 1
    # proces bez opublikowanej wersji: ślad w dzienniku i możliwe ponowne przetworzenie
    other = (await client.post("/api/processes", json={"name": "Szkic"})).json()["id"]
    upd = await client.put(
        f"/api/trigger-services/{svc['id']}",
        json={
            "name": "Co rano",
            "config": {"cron": "0 8 * * *", "processes": [{"process_id": other}]},
        },
    )
    assert upd.status_code == 200, upd.text
    again = (await client.post(f"/api/trigger-services/{svc['id']}/run-now")).json()
    assert again["status"] == "unmatched" and "opublikowany" in again["error"]


async def test_schedule_starts_many_processes_and_reports_the_inactive_one(client, container):
    pid = await _setup(client, container, {"kind": "manual"}, INPUTS)
    draft = (await client.post("/api/processes", json={"name": "Szkic"})).json()["id"]
    r = await client.post(
        "/api/trigger-services",
        json={
            "name": "Dwa naraz",
            "kind": "schedule",
            "config": {
                "cron": "0 8 * * *",
                "processes": [
                    {"process_id": pid, "params": {"klient": "ACME"}},
                    {"process_id": draft},
                ],
            },
        },
    )
    assert r.status_code == 201, r.text
    sid = r.json()["id"]
    info = (await client.get(f"/api/trigger-services/{sid}")).json()
    assert [p["inactive"] for p in info["processes"]] == [None, "unpublished"]
    first = (await client.post(f"/api/trigger-services/{sid}/run-now")).json()
    assert first["status"] == "unmatched" and "Szkic" in first["error"]
    assert len(first["runs"]) == 1 and len(await _runs(client)) == 1
    log = (await client.get(f"/api/trigger-services/{sid}/events")).json()["items"]
    assert log[0]["payload"] == {"Reaguje": {"klient": "ACME"}, "Szkic": {}}
    # ponowne przetworzenie nie uruchamia drugi raz procesu, który już wystartował
    await container.triggers.replay(first["event_id"])
    assert len(await _runs(client)) == 1
    twice = await client.put(
        f"/api/trigger-services/{sid}",
        json={
            "name": "Dwa naraz",
            "config": {"cron": "0 8 * * *", "processes": [{"process_id": pid}] * 2},
        },
    )
    assert twice.status_code == 422


async def test_schedule_service_validates_cron_process_and_params(client, container):
    pid = await _setup(client, container, {"kind": "manual"}, INPUTS)
    bad_cron = await client.post(
        "/api/trigger-services",
        json={
            "name": "X",
            "kind": "schedule",
            "config": {"cron": "codziennie", "processes": [{"process_id": pid}]},
        },
    )
    assert bad_cron.status_code == 422 and bad_cron.json()["error"]["code"] == "triggers.cron"
    no_proc = await client.post(
        "/api/trigger-services",
        json={
            "name": "X",
            "kind": "schedule",
            "config": {"cron": "0 8 * * *", "processes": [{"process_id": "nie"}]},
        },
    )
    assert no_proc.json()["error"]["code"] == "triggers.schedule_process"
    bad_param = await client.post(
        "/api/trigger-services",
        json={
            "name": "X",
            "kind": "schedule",
            "config": {
                "cron": "0 8 * * *",
                "processes": [{"process_id": pid, "params": {"nie_ma": 1}}],
            },
        },
    )
    assert bad_param.json()["error"]["code"] == "triggers.schedule_params"
    no_event = await client.post("/api/trigger-services", json={"name": "Y", "kind": "webhook"})
    assert no_event.status_code == 422 and no_event.json()["error"]["code"] == "triggers.event_name"
    preview = (await client.get("/api/trigger-services/cron-preview?expr=0 8 * * 1-5")).json()
    assert len(preview["runs"]) == 3 and preview["timezone"]
    assert (await client.get("/api/trigger-services/cron-preview?expr=zle")).json()["runs"] == []


async def test_two_nodes_cannot_both_claim_the_same_due_slot(client, container):
    pid = await _setup(client, container, {"kind": "manual"})
    svc = await _schedule(client, pid)
    await container.triggers.schedule_tick()
    await _make_due(container, svc["id"], timedelta(minutes=1))
    fired = await asyncio.gather(
        container.triggers.schedule_tick(), container.triggers.schedule_tick()
    )
    assert sum(fired) == 1 and len(await _runs(client)) == 1


async def test_changed_cron_recomputes_next_run_and_disabled_does_not_fire(client, container):
    pid = await _setup(client, container, {"kind": "manual"})
    svc = await _schedule(client, pid)
    await container.triggers.schedule_tick()
    body = {
        "name": "Co rano",
        "config": {"cron": "30 17 * * 1-5", "processes": [{"process_id": pid}]},
    }
    await client.put(f"/api/trigger-services/{svc['id']}", json=body)
    assert await container.triggers.schedule_tick() == 0
    async with container.db.sessionmaker() as s:
        assert (await s.get(ScheduleState, svc["id"])).schedule == "30 17 * * 1-5"
    await _make_due(container, svc["id"], timedelta(minutes=1))
    await client.post(f"/api/trigger-services/{svc['id']}/stop")
    assert await container.triggers.schedule_tick() == 0
    stopped = (await client.get(f"/api/trigger-services/{svc['id']}")).json()["schedule"]
    assert stopped["next_at"] is None


async def test_legacy_schedule_start_reads_as_manual(client, container):
    pid = await _setup(client, container, {"kind": "schedule", "schedule": "0 8 * * *"})
    spec = (await client.get(f"/api/processes/{pid}")).json()["spec"]
    assert spec["trigger"]["kind"] == "manual" and "schedule" not in spec["trigger"]


class _FakeMsg:
    def __init__(self, offset: int, value: bytes):
        self.topic, self.partition, self.offset, self.value = "t1", 0, offset, value


class _FakeConsumer:
    """Atrapa konsumenta Kafki: oddaje wiadomości (w tym powtórzoną) i liczy potwierdzenia offsetów."""

    commits = 0

    def __init__(self, msgs):
        self.msgs = msgs

    async def start(self):
        return None

    async def stop(self):
        return None

    async def commit(self):
        type(self).commits += 1

    def __aiter__(self):
        async def gen():
            for m in self.msgs:
                yield m
            await asyncio.sleep(3600)

        return gen()


async def test_kafka_messages_become_deduplicated_events_and_commit_after_storing(
    client, container
):
    await _setup(client, container, {"kind": "event", "event": "z_kafki"}, INPUTS)
    msgs = [
        _FakeMsg(5, b'{"klient": "ACME"}'),
        _FakeMsg(5, b'{"klient": "ACME"}'),
        _FakeMsg(6, b"zwykly tekst"),
    ]
    container.triggers.consumer_factory = lambda cfg: _FakeConsumer(msgs)
    cfg = {"bootstrap_servers": "localhost:9092", "topic": "t1", "group_id": "abpm"}
    r = await client.post(
        "/api/trigger-services",
        json={"name": "Kafka", "kind": "kafka", "event_name": "z_kafki", "config": cfg},
    )
    assert r.status_code == 201, r.text
    await container.triggers.reconcile_consumers()
    for _ in range(40):
        await asyncio.sleep(0.1)
        async with container.db.sessionmaker() as s:
            n = len(list(await s.scalars(select(TriggerEvent))))
        if n >= 2:
            break
    await asyncio.sleep(0.3)
    async with container.db.sessionmaker() as s:
        events = list(await s.scalars(select(TriggerEvent).order_by(TriggerEvent.dedupe_key)))
    assert [e.dedupe_key for e in events] == [
        "t1:0:5",
        "t1:0:6",
    ]  # ten sam offset = jedno zdarzenie
    assert events[1].payload == {"value": "zwykly tekst"}
    assert _FakeConsumer.commits == 3
    # wyłączenie usługi zatrzymuje konsumenta
    svc_id = r.json()["id"]
    await client.put(
        f"/api/trigger-services/{svc_id}",
        json={"name": "Kafka", "event_name": "z_kafki", "enabled": False, "config": cfg},
    )
    await container.triggers.reconcile_consumers()
    assert container.triggers._consumers == {}


async def test_kafka_config_is_required(client):
    r = await client.post(
        "/api/trigger-services",
        json={"name": "K", "kind": "kafka", "event_name": "e", "config": {"topic": "t"}},
    )
    assert r.status_code == 422


def test_event_params_map_nested_fields_and_constants():
    from modules.processes import ProcessSpec
    from modules.triggers.service import event_params

    spec = ProcessSpec.model_validate(
        {
            "name": "P",
            "inputs": {
                "sections": [
                    {
                        "fields": [
                            {"label": "Klient", "type": "text"},
                            {"label": "Priorytet", "type": "text"},
                            {"label": "Miasto", "type": "text"},
                        ]
                    }
                ]
            },
            "trigger": {
                "kind": "event",
                "event": "crm",
                "params": {
                    "klient": {"event": "after.customer.name"},
                    "priorytet": "wysoki",
                    "miasto": {"event": "after.items.0.city"},
                },
            },
        }
    )
    payload = {"after": {"customer": {"name": "ACME"}, "items": [{"city": "Łódź"}]}}
    assert event_params(spec, payload) == {
        "klient": "ACME",
        "priorytet": "wysoki",
        "miasto": "Łódź",
    }
    assert "klient" not in event_params(spec, {"after": {}})


def test_event_params_fill_table_from_list_of_objects():
    from modules.processes import ProcessSpec
    from modules.triggers.service import event_params

    table = {
        "label": "Produkty",
        "type": "table",
        "columns": [{"key": "ProductId", "label": "Produkt"}],
    }
    spec = ProcessSpec.model_validate(
        {
            "name": "P",
            "inputs": {"sections": [{"fields": [{"label": "Id", "type": "text"}, table]}]},
            "trigger": {"kind": "event", "event": "o", "params": {"produkty": {"event": "items"}}},
        }
    )
    rows = [{"ProductId": "a"}, {"ProductId": "b"}]
    assert event_params(spec, {"id": "1", "items": rows}) == {"id": "1", "produkty": rows}
    # lista prostych wartości nie jest tabelą, a tabela nie przyjmuje tekstu
    assert event_params(spec, {"items": ["a"], "produkty": "x"}) == {}


def _order_spec(params, columns):
    from modules.processes import ProcessSpec

    table = {"label": "Products", "type": "table", "columns": columns}
    return ProcessSpec.model_validate(
        {
            "name": "P",
            "inputs": {"sections": [{"fields": [{"label": "OrderId", "type": "text"}, table]}]},
            "trigger": {"kind": "event", "event": "NewOrder", "params": params},
        }
    )


ORDER = {
    "Id": "1",
    "orderproduct": [{"Order": "1", "ProductId": {"IBAN": "123123", "nazwa": "Suszarka"}}],
}


def test_event_params_table_columns_found_in_nested_rows_by_label():
    from modules.triggers.service import event_params

    spec = _order_spec(
        {"orderid": {"event": "Id"}, "products": {"event": "orderproduct"}},
        [{"key": "kolumna_1", "label": "IBAN"}, {"key": "kolumna_2", "label": "Nazwa"}],
    )
    assert event_params(spec, ORDER)["products"] == [
        {"kolumna_1": "123123", "kolumna_2": "Suszarka"}
    ]


def test_event_params_table_columns_explicit_paths_win():
    from modules.triggers.service import event_params

    spec = _order_spec(
        {"products": {"event": "orderproduct", "columns": {"kolumna_1": "Order"}}},
        [{"key": "kolumna_1", "label": "IBAN"}, {"key": "kolumna_2", "label": "Nazwa"}],
    )
    assert event_params(spec, ORDER)["products"] == [{"kolumna_1": "1", "kolumna_2": "Suszarka"}]


def test_event_params_table_without_matching_columns_is_left_out():
    from modules.triggers.service import event_params

    spec = _order_spec(
        {"products": {"event": "orderproduct"}}, [{"key": "kolumna_1", "label": "Cena"}]
    )
    assert "products" not in event_params(spec, ORDER)


async def test_webhook_address_can_be_shown_again_and_lists_processes(client, container):
    await _setup(client, container, {"kind": "event", "event": "nowe_zgloszenie"}, INPUTS)
    hook = await _hook(client)
    shown = await client.get(f"/api/trigger-services/{hook['id']}/token")
    assert shown.status_code == 200 and shown.json()["hook_path"] == hook["hook_path"]
    detail = (await client.get(f"/api/trigger-services/{hook['id']}")).json()
    assert [p["name"] for p in detail["processes"]]
    assert "token_sealed" not in detail["config"] and "token_hash" not in detail["config"]
    new = (await client.post(f"/api/trigger-services/{hook['id']}/token")).json()
    again = await client.get(f"/api/trigger-services/{hook['id']}/token")
    assert again.json()["hook_path"] == new["hook_path"] != hook["hook_path"]


async def test_test_event_goes_the_webhook_way_with_idempotency_and_starts_process(
    client, container
):
    await _setup(client, container, {"kind": "event", "event": "nowe_zgloszenie"}, INPUTS)
    hook = await _hook(client)
    url = f"/api/trigger-services/{hook['id']}/test-event"
    r = await client.post(url, json={"payload": {"klient": "ACME"}, "idempotency_key": "t1"})
    assert r.status_code == 202 and r.json()["duplicate"] is False
    again = await client.post(url, json={"payload": {"klient": "ACME"}, "idempotency_key": "t1"})
    assert again.json() == {"event_id": r.json()["event_id"], "duplicate": True}
    await asyncio.sleep(0.3)
    await container.triggers.retry_pending()
    runs = await _runs(client)
    assert len(runs) == 1
    events = (await client.get(f"/api/trigger-services/{hook['id']}/events")).json()["items"]
    assert events[0]["runs"] == [runs[0]["id"]]
