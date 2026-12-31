# SPDX-License-Identifier: LicenseRef-ABPM
"""Dziennik skutków: co trafia do wpisu, czego w nim nie ma i kto go widzi."""

from __future__ import annotations

import asyncio

import httpx
import pytest
from sqlalchemy import func, select

from app.core.errors import DomainError
from app.core.outbound import HttpFactory
from modules import identity
from modules.effects import Effect
from modules.effects.service import MAX_ARGS
from modules.engine import ProcessRun, StepRun
from modules.identity import sessions
from modules.processes import Process
from modules.runtime import AgentRun
from modules.services import Service

PASSWORD = "Atrapa-Testowa#7x9-test"
BODY = {"type": "object"}
OPERATIONS = {
    "create_order": {
        "title": "Utwórz zamówienie",
        "method": "POST",
        "path": "/orders",
        "body_schema": BODY,
        "effect_class": "reversible",
    },
    "slow": {"method": "POST", "path": "/slow", "body_schema": BODY},
    "refused": {"method": "POST", "path": "/refused", "body_schema": BODY},
    "list_orders": {"method": "GET", "path": "/orders", "read_only": True},
}


@pytest.fixture
async def world(client, container):
    """Usługa z atrapą serwera, przebieg procesu Oli z krokiem agenta, sub-agent i gałąź. Jan to obcy."""

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/slow":
            raise httpx.ReadTimeout("wolno", request=request)
        if request.url.path == "/refused":
            return httpx.Response(409, json={"error": "zajęte"})
        return httpx.Response(201, json={"id": "Z-1"})

    container.services.http = HttpFactory(transport=httpx.MockTransport(handler))
    agent_id = (await client.post("/api/agents", json={"name": "Kupiec"})).json()["id"]
    async with container.db.sessionmaker() as s:
        users = {}
        for name in ("ola", "jan"):
            user = await identity.service.create_user(s, name, name, ["executor"])
            await sessions.set_password(s, user, PASSWORD)
            users[name] = user.id
        svc = Service(
            name="Sklep",
            base_url="https://shop.example.com",
            format="manual",
            operations=OPERATIONS,
            owner_id=users["ola"],
        )
        process = Process(name="Zakupy", spec={"name": "Zakupy"}, owner_id=users["ola"])
        s.add_all([svc, process])
        await s.flush()

        def process_run(**extra) -> ProcessRun:
            return ProcessRun(
                owner_id=users["ola"],
                process_id=process.id,
                process_version=1,
                name="Zakupy",
                spec={"name": "Zakupy"},
                status="succeeded",
                **extra,
            )

        run = process_run()
        s.add(run)
        await s.flush()
        branch = process_run(parent_run_id=run.id, branch_name="B")
        step = StepRun(run_id=run.id, seq=1, step_id="kup", title="Kup towar", kind="agent")
        s.add_all([branch, step])
        await s.flush()

        def agent_run(**extra) -> AgentRun:
            return AgentRun(
                agent_id=agent_id,
                agent_version=1,
                prompt="kup",
                workdir="w",
                session_id="s",
                status="succeeded",
                owner_id=users["ola"],
                **extra,
            )

        main = agent_run(kind="process", context_ref=run.id, conversation_id=step.id)
        chat = agent_run(kind="chat")
        s.add_all([main, chat])
        await s.flush()
        sub = agent_run(kind="delegation", parent_run_id=main.id, depth=1)
        s.add(sub)
        await s.commit()
        return {
            "service": svc.id,
            "run": run.id,
            "branch": branch.id,
            "step": step.id,
            "agent": main.id,
            "chat": chat.id,
            "sub": sub.id,
        }


async def _call(container, world, op, args=None, *, run="agent", **extra):
    return await container.services.call(
        world["service"],
        op,
        args or {},
        actor_type="agent",
        actor_id=None,
        run_id=world[run] if run else None,
        **extra,
    )


async def _effects(container) -> list[Effect]:
    async with container.db.sessionmaker() as s:
        return list(await s.scalars(select(Effect).order_by(Effect.started_at)))


async def test_agent_write_is_recorded_with_process_and_step(client, container, world):
    out = await _call(container, world, "create_order", {"body": {"sku": "A1"}})
    assert out["ok"]
    [e] = await _effects(container)
    assert (e.agent_run_id, e.process_run_id) == (world["agent"], world["run"])
    assert (e.step_id, e.step_title) == ("kup", "Kup towar")
    assert (e.service_name, e.operation, e.title) == ("Sklep", "create_order", "Utwórz zamówienie")
    assert (e.effect_class, e.outcome, e.status, e.error) == ("reversible", "done", 201, None)
    assert e.args == '{"body": {"sku": "A1"}}' and not e.args_truncated
    # wywołanie bez wskazania poszło do środowiska domyślnego i dziennik to mówi
    assert (e.environment, e.used_environment) == ("", "test")


async def test_reads_calls_outside_runs_and_unsent_calls_are_not_effects(client, container, world):
    await _call(container, world, "list_orders")
    await _call(container, world, "create_order", {"body": {}}, run=None)
    with pytest.raises(DomainError):
        await _call(container, world, "create_order", {"nieznany": 1})
    assert await _effects(container) == []


async def test_mock_reply_is_not_an_effect(client, container, world):
    async with container.db.sessionmaker() as s:
        svc = await s.get(Service, world["service"])
        svc.settings = {**(svc.settings or {}), "mock": True}
        svc.operations = {
            **svc.operations,
            "create_order": {**OPERATIONS["create_order"], "response_example": {"id": "x"}},
        }
        await s.commit()
    assert (await _call(container, world, "create_order", {"body": {}}))["mock"]
    assert await _effects(container) == []


async def test_timeout_and_error_status_are_uncertain(client, container, world):
    with pytest.raises(DomainError):
        await _call(container, world, "slow", {"body": {}})
    assert not (await _call(container, world, "refused", {"body": {}}))["ok"]
    slow, refused = await _effects(container)
    assert (slow.outcome, slow.status, slow.effect_class) == ("uncertain", None, "unknown")
    assert "nie odpowiedziała" in slow.error
    assert (refused.outcome, refused.status) == ("uncertain", 409)


async def test_interrupted_call_is_uncertain(client, container, world):
    started = asyncio.Event()

    async def hang(request: httpx.Request) -> httpx.Response:
        started.set()
        await asyncio.sleep(30)
        return httpx.Response(200)

    container.services.http = HttpFactory(transport=httpx.MockTransport(hang))
    task = asyncio.create_task(_call(container, world, "create_order", {"body": {}}))
    await asyncio.wait_for(started.wait(), 5)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    [e] = await _effects(container)
    assert e.outcome == "uncertain"


async def test_intent_is_saved_before_the_call_and_survives_a_crash(client, container, world):
    """Awaria API w trakcie wywołania: nikt nie zapisze wyniku, a wpis zostaje jako niepewny."""
    seen: list[tuple[str, str]] = []

    async def spy(request: httpx.Request) -> httpx.Response:
        seen.extend((e.outcome, e.operation) for e in await _effects(container))
        return httpx.Response(201, json={"id": "Z-1"})

    class Crashed:
        """Dziennik procesu, który zginął po zapisie zamiaru."""

        def __init__(self, journal) -> None:
            self.begin = journal.begin

        async def finish(self, effect_id, call, result) -> None:
            return None

    container.services.http = HttpFactory(transport=httpx.MockTransport(spy))
    await _call(container, world, "create_order", {"body": {}})
    assert seen == [("uncertain", "create_order")]
    assert [e.outcome for e in await _effects(container)] == ["done"]

    container.services.effects = Crashed(container.services.effects)
    await _call(container, world, "create_order", {"body": {}})
    done, lost = await _effects(container)
    assert (done.outcome, lost.outcome, lost.status) == ("done", "uncertain", None)
    listed = (await client.get(f"/api/process-runs/{world['run']}/effects")).json()
    assert (listed["total"], listed["uncertain"]) == (2, 1)


async def test_result_is_saved_when_only_the_intent_failed(client, container, world):
    journal = container.services.effects

    async def broken(call) -> str | None:
        raise RuntimeError("baza zajęta")

    journal.begin = broken
    await _call(container, world, "create_order", {"body": {}})
    assert [e.outcome for e in await _effects(container)] == ["done"]


async def test_broker_publish_is_an_effect(client, container, world, monkeypatch):
    op = {
        "title": "Wyślij",
        "protocol": "kafka",
        "broker": {"topic": "orders"},
        "body_schema": BODY,
    }
    async with container.db.sessionmaker() as s:
        svc = await s.get(Service, world["service"])
        svc.format, svc.base_url, svc.operations = "kafka", "kafka://k:9092", {"send": op}
        await s.commit()
    replies = [
        {"topic": "orders", "offset": 1},
        DomainError("services.broker_publish", "Broker nie przyjął wiadomości."),
        DomainError("services.broker_unreachable", "Broker nie odpowiada."),
    ]

    async def publish(*_args):
        reply = replies.pop(0)
        if isinstance(reply, DomainError):
            raise reply
        return reply

    monkeypatch.setattr(container.services.brokers, "publish", publish)
    await _call(container, world, "send", {"body": {"id": 1}})
    for _ in range(2):  # drugi błąd powstał przed wysłaniem, więc nie jest skutkiem
        with pytest.raises(DomainError):
            await _call(container, world, "send", {"body": {"id": 1}})
    assert [e.outcome for e in await _effects(container)] == ["done", "uncertain"]


async def test_service_step_is_recorded_without_agent(client, container, world):
    await _call(
        container, world, "create_order", {"body": {}}, run="run", step_run_id=world["step"]
    )
    [e] = await _effects(container)
    assert (e.agent_run_id, e.process_run_id, e.step_id) == (None, world["run"], "kup")


async def test_arguments_are_redacted_before_being_cut(client, container, world):
    token = "ghp_" + "a" * 36
    body = {"password": "tajne1", "note": f"token: {token}", "text": "x" * MAX_ARGS + token}
    await _call(container, world, "create_order", {"body": body})
    [e] = await _effects(container)
    assert len(e.args) == MAX_ARGS and e.args_truncated
    assert "tajne1" not in e.args and "ghp_" not in e.args


async def test_journal_failure_does_not_break_the_call(client, container, world):
    class Broken:
        async def begin(self, call) -> str | None:
            raise RuntimeError("brak miejsca na dysku")

        async def finish(self, effect_id, call, result) -> None:
            raise RuntimeError("brak miejsca na dysku")

    container.services.effects = Broken()
    assert (await _call(container, world, "create_order", {"body": {}}))["ok"]
    with pytest.raises(DomainError) as failed:
        await _call(container, world, "slow", {"body": {}})
    assert failed.value.code == "service.timeout"


async def test_lists_cover_branches_and_sub_agents(client, container, world):
    await _call(container, world, "create_order", {"body": {}})
    await _call(container, world, "refused", {"body": {}}, run="sub")
    await _call(container, world, "create_order", {"body": {}}, run="branch")
    await _call(container, world, "create_order", {"body": {}}, run="chat")

    async def listed(path: str) -> dict:
        r = await client.get(path)
        assert r.status_code == 200, r.text
        return r.json()

    process = await listed(f"/api/process-runs/{world['run']}/effects")
    assert (process["total"], process["uncertain"]) == (3, 1)
    assert process["items"][1]["step_title"] == "Kup towar"  # sub-agent dziedziczy krok
    agent = await listed(f"/api/runs/{world['agent']}/effects?limit=1&offset=1")
    assert agent["total"] == 2
    assert [i["agent_run_id"] for i in agent["items"]] == [world["sub"]]
    chat = await listed(f"/api/runs/{world['chat']}/effects")
    assert [i["process_run_id"] for i in chat["items"]] == [None]


async def test_deleting_a_run_deletes_its_effects(client, container, world):
    await _call(container, world, "create_order", {"body": {}})
    await _call(container, world, "create_order", {"body": {}}, run="branch")
    await _call(container, world, "create_order", {"body": {}}, run="chat")
    assert (await client.delete(f"/api/runs/{world['chat']}")).status_code == 204
    assert (await client.delete(f"/api/process-runs/{world['run']}")).status_code == 204
    async with container.db.sessionmaker() as s:
        assert await s.scalar(select(func.count()).select_from(Effect)) == 0


async def test_stranger_gets_404_and_owner_sees_effects(client, container, world):
    await _call(container, world, "create_order", {"body": {}})
    container.settings.auth_enabled = True
    paths = [f"/api/process-runs/{world['run']}/effects", f"/api/runs/{world['agent']}/effects"]
    for path in paths:
        assert (await client.get(path)).status_code == 401
    for who, status in (("jan", 404), ("ola", 200)):
        r = await client.post(
            "/api/auth/login", json={"username": who, "password": PASSWORD, "bearer": True}
        )
        headers = {"Authorization": f"Bearer {r.json()['token']}"}
        client.cookies.clear()
        for path in paths:
            assert (await client.get(path, headers=headers)).status_code == status, (who, path)
    container.settings.auth_enabled = False
    for path in ("/api/process-runs/brak/effects", "/api/runs/brak/effects"):
        assert (await client.get(path)).status_code == 404


def test_old_operation_loads_with_unknown_class():
    from modules.services import OperationDef

    assert OperationDef.model_validate({"method": "POST", "path": "/x"}).effect_class == "unknown"
