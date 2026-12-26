# SPDX-License-Identifier: LicenseRef-ABPM
"""Ślady odczytów: kiedy drugi agent dostaje wcześniejszy wynik, a kiedy usługa musi odpowiedzieć sama."""

from __future__ import annotations

import asyncio
import json
from datetime import timedelta

import httpx
import pytest
from sqlalchemy import select, update

from app.core.db import utcnow
from app.core.errors import DomainError
from app.core.outbound import HttpFactory
from app.wiring import build_container
from modules.agents import Agent
from modules.audit import AuditLog
from modules.mcp_gateway import ToolRef, issue
from modules.runtime import AgentRun
from modules.services import OperationDef, Service, trace
from modules.services.client import MAX_TEXT_CHARS
from modules.traces import Trace, TraceCounter, TraceWrite, purge_expired
from modules.traces import service as store

BODY = {"type": "object"}
ID = [{"name": "id", "location": "path", "schema": {"type": "string"}}]
READ = {"method": "GET", "path": "/stock/{id}", "params": ID, "read_only": True}
OPERATIONS = {
    "stock": {**READ, "title": "Stan", "fresh_seconds": 60},
    "plain": READ,
    "big": {**READ, "path": "/big/{id}", "fresh_seconds": 60},
    "order": {"method": "POST", "path": "/orders", "body_schema": BODY},
}


class Server:
    """Atrapa usługi: liczy pytania, a ``gate`` wstrzymuje odpowiedzi na odczyty."""

    def __init__(self) -> None:
        self.reads = 0
        self.gate: asyncio.Event | None = None
        self.write_gate: asyncio.Event | None = None
        self.fail: Exception | int | None = None
        self.write_fail: Exception | int | None = None
        self.reply: httpx.Response | None = None

    async def __call__(self, request: httpx.Request) -> httpx.Response:
        if request.method != "GET":
            if self.write_gate:
                await self.write_gate.wait()
            if isinstance(self.write_fail, Exception):
                raise self.write_fail
            return httpx.Response(self.write_fail or 201, json={"id": "Z-1"})
        self.reads += 1
        number = self.reads
        if self.gate:
            await self.gate.wait()
        if isinstance(self.fail, Exception):
            raise self.fail
        if self.reply is not None:
            return self.reply
        return httpx.Response(self.fail or 200, json={"number": number, "password": "tajne1"})


@pytest.fixture
async def world(client, container):
    server = Server()
    container.services.http = HttpFactory(transport=httpx.MockTransport(server))
    agent_id = (await client.post("/api/agents", json={"name": "Magazynier"})).json()["id"]
    async with container.db.sessionmaker() as s:
        owner = (await s.get(Agent, agent_id)).owner_id
        svc = Service(
            name="Magazyn",
            base_url="https://stock.example.com",
            format="manual",
            operations=OPERATIONS,
            owner_id=owner,
        )
        runs = [
            AgentRun(
                agent_id=agent_id,
                agent_version=1,
                prompt="sprawdź",
                workdir="w",
                session_id="s",
                status="running",
                owner_id=owner,
            )
            for _ in range(2)
        ]
        s.add_all([svc, *runs])
        await s.commit()
        return {"server": server, "service": svc.id, "runs": [r.id for r in runs]}


async def _read(container, world, op="stock", *, run=0, fresh=False, item="7"):
    return await container.services.read(
        world["service"],
        op,
        {"id": item},
        fresh=fresh,
        actor_type="agent",
        actor_id=None,
        run_id=world["runs"][run],
    )


async def _write(container, world):
    return await container.services.call(
        world["service"], "order", {"body": {}}, actor_type="system", actor_id=None
    )


async def _rows(container, model=Trace):
    async with container.db.sessionmaker() as s:
        return list(await s.scalars(select(model)))


async def _change(container, world, **values):
    async with container.db.sessionmaker() as s:
        svc = await s.get(Service, world["service"])
        for key, value in values.items():
            setattr(svc, key, value)
        await s.commit()


async def _until(check):
    for _ in range(200):
        if await check():
            return
        await asyncio.sleep(0.02)
    raise AssertionError("warunek nie zaszedł")


async def _asked(world, count=1):
    async def check():
        return world["server"].reads >= count

    await _until(check)


async def _mcp(client, container, world, run, name, arguments):
    async with container.db.sessionmaker() as s:
        tools = [ToolRef(world["service"], op) for op in OPERATIONS]
        token = await issue(s, tools=tools, run_id=world["runs"][run], agent_id=f"agent-{run}")
        await s.commit()
    headers = {"Authorization": f"Bearer {token}"}

    async def rpc(method, params):
        message = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
        return (await client.post("/api/mcp", json=message, headers=headers)).json()["result"]

    schemas = {t["name"]: t["inputSchema"] for t in (await rpc("tools/list", {}))["tools"]}
    result = await rpc("tools/call", {"name": name, "arguments": arguments})
    return result, schemas


async def test_without_freshness_everything_goes_to_the_service(client, container, world):
    for run in (0, 1):
        result, schemas = await _mcp(client, container, world, run, "magazyn__plain", {"id": "7"})
        assert "trace" not in json.loads(result["content"][0]["text"])
    assert world["server"].reads == 2
    assert "fresh" not in schemas["magazyn__plain"]["properties"]
    assert await _rows(container) == [] and await _rows(container, TraceCounter) == []
    refused, _ = await _mcp(
        client, container, world, 0, "magazyn__plain", {"id": "7", "fresh": True}
    )
    assert refused["isError"]


async def test_second_agent_gets_the_earlier_result_as_a_hit(client, container, world):
    first, schemas = await _mcp(client, container, world, 0, "magazyn__stock", {"id": "7"})
    assert schemas["magazyn__stock"]["properties"]["fresh"]["type"] == "boolean"
    async with container.db.sessionmaker() as s:
        earlier = utcnow() - timedelta(seconds=40)
        await s.execute(update(Trace).values(read_at=earlier))
        await s.commit()
    second, _ = await _mcp(client, container, world, 1, "magazyn__stock", {"id": "7"})
    a, b = (json.loads(r["content"][0]["text"]) for r in (first, second))
    assert "trace" not in a and a["data"] == b["data"] == {"number": 1, "password": "***"}
    assert b["trace"]["note"] == f"odczyt sprzed {b['trace']['age_seconds']} s"
    assert 40 <= b["trace"]["age_seconds"] < 60 and world["server"].reads == 1

    async with container.db.sessionmaker() as s:
        log = list(await s.scalars(select(AuditLog).where(AuditLog.target_type == "service")))
    calls = [(e.action, e.run_id, e.actor_id) for e in log if e.actor_type == "agent"]
    assert sorted(calls) == [
        ("service.call", world["runs"][0], "agent-0"),
        ("service.trace_hit", world["runs"][1], "agent-1"),
    ]
    stats = (await client.get(f"/api/services/{world['service']}/traces")).json()
    assert stats == {"items": [{"operation": "stock", "hits": 1, "reads": 1}]}

    forced, _ = await _mcp(
        client, container, world, 1, "magazyn__stock", {"id": "7", "fresh": True}
    )
    assert json.loads(forced["content"][0]["text"])["data"]["number"] == 2
    assert (await _read(container, world))["body"]["number"] == 2  # nowy wynik zastąpił stary
    assert (await _read(container, world, item="8"))["body"]["number"] == 3


async def test_parallel_question_on_another_node_waits_for_the_same_result(
    client, container, settings, world
):
    server = world["server"]
    server.gate = asyncio.Event()
    other = build_container(settings)
    other.services.http = container.services.http
    try:
        first = asyncio.create_task(_read(container, world))
        await _asked(world)
        second = asyncio.create_task(_read(other, world, run=1))
        await asyncio.sleep(0.4)
        assert not second.done()
        server.gate.set()
        a, b = await asyncio.wait_for(asyncio.gather(first, second), 10)
    finally:
        await other.close()
    assert server.reads == 1 and "trace" not in a and b["body"]["number"] == 1 and b["trace"]
    [hit] = [e for e in await _rows(container, AuditLog) if e.action == "service.trace_hit"]
    assert hit.data["waited"] is True


@pytest.mark.parametrize("how", ["error", "cancel"])
async def test_waiting_agent_asks_itself_when_the_first_one_fails(client, container, world, how):
    server = world["server"]
    server.gate, server.fail = asyncio.Event(), httpx.ReadTimeout("wolno")
    first = asyncio.create_task(_read(container, world))
    await _asked(world)
    second = asyncio.create_task(_read(container, world, run=1))
    await asyncio.sleep(0.3)
    if how == "cancel":
        first.cancel()
    gate, server.gate = server.gate, None
    if how == "error":
        gate.set()
    with pytest.raises((DomainError, asyncio.CancelledError)):
        await first
    server.fail = None
    out = await asyncio.wait_for(second, 10)
    assert out["ok"] and "trace" not in out and server.reads == 2


async def test_waiting_ends_when_the_first_node_died(client, container, world, monkeypatch):
    monkeypatch.setattr(trace, "MAX_WAIT", 0.5)
    q, _ = await trace._question(
        container.services, world["service"], "stock", {"id": "7"}, world["runs"][0]
    )
    dead = await container.services.traces.look(q, fresh=False)
    out = await asyncio.wait_for(_read(container, world, run=1), 5)
    assert out["ok"] and "trace" not in out
    [row] = await _rows(container)
    assert row.id == dead.id and row.content is None  # cudzy odczyt „w toku” zostaje nietknięty
    async with container.db.sessionmaker() as s:  # po terminie przejmuje go następny
        await s.execute(update(Trace).values(expires_at=utcnow()))
        await s.commit()
    await _read(container, world, run=1)
    assert (await _read(container, world))["trace"]


async def test_two_claims_at_once_give_one_reader(client, container, world):
    q, _ = await trace._question(
        container.services, world["service"], "stock", {"id": "7"}, world["runs"][0]
    )
    found = await asyncio.gather(
        *(container.services.traces.look(q, fresh=False) for _ in range(5))
    )
    assert sum(isinstance(f, trace.Ticket) for f in found) == 1
    assert sum(f == trace.BUSY for f in found) == 4


@pytest.mark.parametrize("failure", [None, 409])
async def test_write_clears_traces_of_the_service(client, container, world, failure):
    await _read(container, world)
    await _read(container, world, item="8")
    world["server"].write_fail = failure
    await _write(container, world)
    assert await _rows(container) == [] and await _rows(container, TraceWrite) == []
    assert (await _read(container, world))["body"]["number"] == 3
    assert (await _read(container, world))["trace"]


@pytest.mark.parametrize("failure", [httpx.ReadTimeout("wolno"), 504, 202])
async def test_uncertain_write_clears_and_blocks_traces_for_a_while(
    client, container, world, failure
):
    await _read(container, world)
    world["server"].write_fail = failure
    try:
        await _write(container, world)
    except DomainError:
        pass
    for number in (
        2,
        3,
    ):  # usługa może wykonać zapis dopiero teraz, więc nic nie zostaje na później
        out = await _read(container, world)
        assert out["body"]["number"] == number and "trace" not in out
    async with container.db.sessionmaker() as s:
        await s.execute(update(TraceWrite).values(until=utcnow()))
        await s.commit()
    await _read(container, world)
    assert (await _read(container, world))["trace"]


async def test_read_started_before_a_write_leaves_no_trace_after_it(client, container, world):
    server = world["server"]
    server.gate = asyncio.Event()
    old = asyncio.create_task(_read(container, world))
    await _asked(world)
    waiting = asyncio.create_task(_read(container, world, run=1))
    await asyncio.sleep(0.3)
    await _write(container, world)
    server.gate.set()
    assert (await old)["body"]["number"] == 1
    out = await asyncio.wait_for(waiting, 10)
    assert out["body"]["number"] == 2 and "trace" not in out  # czekający nie dostał starego stanu
    assert (await _read(container, world))["body"]["number"] == 2


async def test_read_during_a_write_leaves_no_trace(client, container, world):
    server = world["server"]
    server.write_gate = asyncio.Event()
    write = asyncio.create_task(_write(container, world))

    async def writing():
        return bool(await _rows(container, TraceWrite))

    await _until(writing)
    await _read(container, world)
    assert await _rows(container) == []
    server.write_gate.set()
    await write
    assert (await _read(container, world))["body"]["number"] == 2


async def test_read_across_the_start_of_a_write_is_dropped_even_if_the_writer_dies(
    client, container, world
):
    server = world["server"]
    server.gate = asyncio.Event()
    task = asyncio.create_task(_read(container, world))
    await _asked(world)
    await container.services.traces.begin_write(world["service"], 30)  # i na tym koniec węzła
    server.gate.set()
    await task
    assert await _rows(container) == []


async def test_definition_change_and_back_does_not_revive_a_trace(client, container, world):
    await _read(container, world)
    changed = {**OPERATIONS, "stock": {**OPERATIONS["stock"], "title": "Inny"}}
    await _change(container, world, operations=changed)
    await _change(container, world, operations=OPERATIONS)
    assert (await _read(container, world))["body"]["number"] == 2
    await _change(container, world, base_url="https://inny.example.com")
    assert (await _read(container, world))["body"]["number"] == 3


async def test_credential_change_drops_traces(client, container, world):
    body = {"name": "Klucz", "kind": "bearer", "secret": {"token": "atrapa-1"}}
    cred = (await client.post("/api/credentials", json=body)).json()["id"]
    await _change(container, world, credential_id=cred)
    await _read(container, world)
    assert (await _read(container, world))["trace"]
    secret = {"secret": {"token": "atrapa-2"}}
    r = await client.put(f"/api/credentials/{cred}/secret", json=secret)
    assert r.status_code < 300, r.text
    assert (await _read(container, world))["body"]["number"] == 2


@pytest.mark.parametrize(
    "reply",
    [
        httpx.Response(404, json={"error": "brak"}),
        httpx.Response(
            200, text="x" * (MAX_TEXT_CHARS + 5), headers={"content-type": "text/plain"}
        ),
        httpx.Response(200, json={"rows": ["y" * 1000] * 80}),
        httpx.Response(200, content=b"%PDF-1.4\x00", headers={"content-type": "application/pdf"}),
    ],
    ids=["error", "cut", "too_big", "file"],
)
async def test_results_that_leave_no_trace(client, container, world, reply):
    world["server"].reply = reply
    for _ in range(2):
        assert "trace" not in await _read(container, world, "big")
    assert world["server"].reads == 2 and await _rows(container) == []


async def test_mock_reply_leaves_no_trace(client, container, world):
    mocked = {**OPERATIONS, "stock": {**OPERATIONS["stock"], "response_example": {"number": 0}}}
    await _read(container, world)
    await _change(container, world, operations=mocked, settings={"mock": True})
    out = await _read(container, world)
    assert out["mock"] and "trace" not in out and len(await _rows(container)) == 1


async def test_content_is_sealed_and_removed_after_expiry(client, container, world):
    await _read(container, world)
    [row] = await _rows(container)
    assert row.content and "number" not in row.content and "tajne1" not in row.content
    assert store._open(row)["body"]["password"] == "***"
    assert row.expires_at - row.read_at == timedelta(seconds=60)
    async with container.db.sessionmaker() as s:
        await s.execute(update(Trace).values(expires_at=utcnow()))
        s.add(TraceWrite(service_id=world["service"], until=utcnow()))
        await s.commit()
    assert "trace" not in await _read(container, world, item="8")
    await purge_expired(container.db.sessionmaker)
    assert [r.id == row.id for r in await _rows(container)] == [False]
    assert await _rows(container, TraceWrite) == []


async def test_unreadable_content_means_asking_the_service(client, container, world):
    await _read(container, world)
    async with container.db.sessionmaker() as s:
        await s.execute(update(Trace).values(content="v2:00000000:AAAA"))
        await s.commit()
    assert (await _read(container, world))["body"]["number"] == 2


async def test_number_of_results_is_limited(client, container, world, monkeypatch):
    monkeypatch.setattr(store, "MAX_PER_SERVICE", 2)
    for item in "123":
        await _read(container, world, item=item)
    assert len(await _rows(container)) == 2
    assert (await _read(container, world, item="3"))["trace"]
    assert "trace" not in await _read(container, world, item="1")


async def test_deleting_run_or_service_removes_traces(client, container, world):
    await _read(container, world)
    async with container.db.sessionmaker() as s:
        await s.execute(update(AgentRun).values(status="succeeded"))
        await s.commit()
    assert (await client.delete(f"/api/runs/{world['runs'][0]}")).status_code == 204
    assert await _rows(container) == []
    await _read(container, world, run=1)
    assert (await client.delete(f"/api/services/{world['service']}")).status_code == 204
    assert await _rows(container) == [] and await _rows(container, TraceCounter) == []


async def test_broken_store_does_not_break_calls(client, container, world):
    class Broken:
        def __getattr__(self, name):
            async def fail(*_args, **_kwargs):
                raise RuntimeError("brak miejsca na dysku")

            return fail

    container.services.traces = Broken()
    assert (await _read(container, world))["ok"] and (await _write(container, world))["ok"]


async def test_run_without_owner_has_no_traces(client, container, world):
    world["runs"][0] = "nieznany"
    for _ in range(2):
        assert "trace" not in await _read(container, world)
    assert world["server"].reads == 2


def test_fresh_argument_name_and_limits():
    assert OperationDef.model_validate(READ).fresh_arg() is None
    assert OperationDef.model_validate({**READ, "fresh_seconds": 5}).fresh_arg() == "fresh"
    assert (
        OperationDef.model_validate({**READ, "read_only": False, "fresh_seconds": 5}).fresh_arg()
        is None
    )
    own = [*ID, {"name": "fresh", "location": "query"}]
    clash = OperationDef.model_validate({**READ, "params": own, "fresh_seconds": 5})
    assert clash.fresh_arg() == "_fresh"
    with pytest.raises(ValueError):
        OperationDef.model_validate({**READ, "fresh_seconds": 3601})
