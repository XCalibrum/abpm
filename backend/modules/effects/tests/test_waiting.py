# SPDX-License-Identifier: LicenseRef-ABPM
"""Poczekalnia: skutek wychodzi dokładnie raz albo wcale. Wyścigi, dwa węzły, awarie, uprawnienia i sekrety."""

# ruff: noqa: F401, F811  (fixture world importowany z test_effects)

from __future__ import annotations

import asyncio
import json
from datetime import timedelta

import httpx
import pytest
from sqlalchemy import select, update

from app import key_rotation
from app.core import crypto
from app.core.db import utcnow
from app.core.errors import DomainError
from app.core.outbound import HttpFactory
from app.core.world import World, WorldClosed, entered
from modules import mcp_gateway
from modules.audit import AuditLog
from modules.effects import Effect, ServiceSender, WaitingRoom
from modules.effects.tests.test_effects import BODY, PASSWORD, _call, _effects, world
from modules.engine import ProcessRun, StepRun
from modules.identity import User
from modules.runtime import AgentRun
from modules.services import Service

ORDER = {"body": {"sku": "A1"}}


class Shop:
    """Lokalna atrapa usługi: liczy żądania, które naprawdę wyszły."""

    def __init__(self) -> None:
        self.bodies: list[dict] = []
        self.status = 201
        self.error: Exception | None = None
        self.gate: asyncio.Event | None = None
        self.entered = asyncio.Event()

    async def handle(self, request: httpx.Request) -> httpx.Response:
        self.bodies.append(json.loads(request.content or b"{}"))
        self.entered.set()
        if self.gate is not None:
            await self.gate.wait()
        if self.error is not None:
            raise self.error
        return httpx.Response(self.status, json={"id": "Z-1", "haslo": "nie-do-dziennika"})


@pytest.fixture
async def shop(client, container, world) -> Shop:
    """Operacja nieodwracalna z poczekalnią i agent, który ma ją w skillu."""
    fake = Shop()
    container.services.http = HttpFactory(transport=httpx.MockTransport(fake.handle))
    async with container.db.sessionmaker() as s:
        svc = await s.get(Service, world["service"])
        svc.operations = {
            **svc.operations,
            "transfer": {
                "title": "Zleć przelew",
                "method": "POST",
                "path": "/transfers",
                "body_schema": BODY,
                "effect_class": "irreversible",
                "hold_minutes": 10,
            },
        }
        agent_id = (await s.get(AgentRun, world["agent"])).agent_id
        await s.commit()
    r = await client.post(
        "/api/skills",
        json={
            "name": "Przelewy",
            "tools": [{"service_id": world["service"], "operation": "transfer"}],
        },
    )
    assert r.status_code == 201, r.text
    world["skill"], world["agent_id"] = r.json()["id"], agent_id
    await _skills(client, agent_id, [r.json()["id"]])
    return fake


async def _skills(client, agent_id: str, skills: list[str]) -> None:
    spec = (await client.get(f"/api/agents/{agent_id}")).json()["spec"]
    r = await client.put(f"/api/agents/{agent_id}", json={**spec, "skills": skills})
    assert r.status_code == 200, r.text


async def _hold(container, world, args=None, **extra) -> str:
    out = await _call(container, world, "transfer", args or ORDER, **extra)
    return out["held"]["id"]


async def _due(container) -> None:
    """Mija czas czekania."""
    async with container.db.sessionmaker() as s:
        await s.execute(
            update(Effect)
            .where(Effect.outcome == "waiting")
            .values(send_at=utcnow() - timedelta(seconds=1))
        )
        await s.commit()


async def _release(container) -> None:
    await _due(container)
    await container.waiting.release_due()
    await container.waiting.drain()


async def _one(container) -> Effect:
    [e] = await _effects(container)
    return e


def _second_node(container) -> WaitingRoom:
    """Drugi węzeł na tej samej bazie. Brama usług ma jedną poczekalnię, więc dostaje własną kopię."""
    import copy

    room = WaitingRoom(container.db.sessionmaker, node_id="drugi-wezel")
    gateway = copy.copy(container.services)
    gateway.waiting = room
    room.senders = {"service": ServiceSender(gateway)}
    return room


# --- odłożenie i wysłanie --------------------------------------------------------------------------------------


async def test_effect_waits_and_then_goes_out_once(client, container, world, shop):
    out = await _call(container, world, "transfer", ORDER)
    held = out["held"]
    assert out["status"] is None and held["number"] == held["id"][:8]
    e = await _one(container)
    assert (e.outcome, e.held, e.step_title) == ("waiting", True, "Kup towar")
    assert e.send_at - e.started_at == timedelta(minutes=10)
    assert await container.waiting.release_due() == 0  # jeszcze nie czas
    assert shop.bodies == []
    for _ in range(3):
        await _release(container)
    assert shop.bodies == [{"sku": "A1"}]
    e = await _one(container)
    assert (e.outcome, e.status, e.payload, e.result) == ("done", 201, None, None)


async def test_off_by_default_and_reads_or_manual_calls_never_wait(client, container, world, shop):
    assert "held" not in await _call(container, world, "create_order", {"body": {}})
    assert "held" not in await _call(container, world, "list_orders")
    assert "held" not in await _call(container, world, "transfer", ORDER, run=None)
    assert [e.outcome for e in await _effects(container)] == ["done"]


async def test_bad_arguments_are_refused_before_waiting(client, container, world, shop):
    with pytest.raises(DomainError):
        await _call(container, world, "transfer", {"nieznany": 1})
    assert await _effects(container) == []


async def test_without_a_waiting_entry_nothing_goes_out(client, container, world, shop):
    async def broken(*_a, **_k):
        raise RuntimeError("baza zajęta")

    container.services.waiting = type("Zepsuta", (), {"hold": broken})()
    with pytest.raises(DomainError) as failed:
        await _call(container, world, "transfer", ORDER)
    assert failed.value.code == "service.hold_failed" and shop.bodies == []


async def test_trial_never_reaches_the_waiting_room(client, container, world, shop):
    with entered(World("w-test", utcnow())):
        with pytest.raises(WorldClosed):
            await _call(container, world, "transfer", ORDER)
    assert await _effects(container) == [] and shop.bodies == []


async def test_step_exception_also_covers_its_agent(client, container, world, shop):
    async with container.db.sessionmaker() as s:
        run = await s.get(ProcessRun, world["run"])
        run.spec = {
            "name": "Zakupy",
            "pools": [{"id": "a", "agent_id": world["agent_id"]}],
            "steps": [
                {"id": "kup", "pool": "a", "kind": "task", "title": "Kup", "skip_hold": True}
            ],
        }
        await s.commit()
    out = await _call(container, world, "transfer", ORDER)
    assert "held" not in out and out["status"] == 201
    e = await _one(container)
    assert (e.outcome, e.held) == ("done", False)


# --- wyścigi, dwa węzły i awarie -------------------------------------------------------------------------------


async def test_stop_wins_or_loses_but_never_both(client, container, world, shop):
    """Zatrzymanie w tej samej chwili co wysyłka. Zawsze jeden zwycięzca, zgodny z tym, co dostała usługa."""
    for _ in range(12):
        effect_id = await _hold(container, world)
        await _due(container)
        before = len(shop.bodies)
        stop, _ = await asyncio.gather(
            client.post(f"/api/effects/{effect_id}/stop"), container.waiting.release_due()
        )
        await container.waiting.drain()
        async with container.db.sessionmaker() as s:
            e = await s.get(Effect, effect_id)
        sent = len(shop.bodies) - before
        if stop.status_code == 200:
            assert (e.outcome, sent) == ("stopped", 0)
        else:
            assert stop.status_code == 409 and (e.outcome, sent) == ("done", 1)


async def test_stop_between_check_and_claim_wins(client, container, world, shop):
    """Najpóźniejsza chwila: skutek przeszedł sprawdzenie, ale nie został jeszcze zajęty."""
    effect_id = await _hold(container, world)
    claim = container.waiting.claim

    async def stopped_first(eid: str) -> None:
        assert (await client.post(f"/api/effects/{eid}/stop")).status_code == 200
        await claim(eid)

    container.waiting.claim = stopped_first
    await _release(container)
    e = await _one(container)
    assert (e.id, e.outcome) == (effect_id, "stopped") and shop.bodies == []


async def test_stop_after_claim_is_too_late(client, container, world, shop):
    effect_id = await _hold(container, world)
    shop.gate = asyncio.Event()
    await _due(container)
    await container.waiting.release_due()
    await asyncio.wait_for(shop.entered.wait(), 5)
    r = await client.post(f"/api/effects/{effect_id}/stop")
    assert r.status_code == 409 and "właśnie wychodzi" in r.json()["error"]["message"]
    shop.gate.set()
    await container.waiting.drain()
    assert (await _one(container)).outcome == "done" and len(shop.bodies) == 1


async def test_two_nodes_send_once(client, container, world, shop):
    other = _second_node(container)
    for _ in range(8):
        await _hold(container, world)
        await _due(container)
        await asyncio.gather(container.waiting.release_due(), other.release_due())
        await asyncio.gather(container.waiting.drain(), other.drain())
    assert len(shop.bodies) == 8
    assert {e.outcome for e in await _effects(container)} == {"done"}


async def test_restart_while_waiting_changes_nothing(client, container, world, shop):
    await _hold(container, world)
    fresh = _second_node(container)  # nowy proces nie zna niczego poza bazą
    await fresh.sweep()
    assert (await _one(container)).outcome == "waiting"
    await _due(container)
    await fresh.release_due()
    await fresh.drain()
    assert (await _one(container)).outcome == "done" and len(shop.bodies) == 1


async def test_crash_while_sending_is_uncertain_and_never_resent(client, container, world, shop):
    effect_id = await _hold(container, world)
    await _due(container)
    await container.waiting.claim(effect_id)  # węzeł zginął zaraz po zajęciu
    other = _second_node(container)
    await other.sweep()
    assert (await _one(container)).outcome == "sending"  # dzierżawa żyje, więc nie wolno zgadywać
    async with container.db.sessionmaker() as s:
        await s.execute(update(Effect).values(lease_until=utcnow() - timedelta(seconds=1)))
        await s.commit()
    await other.sweep()
    e = await _one(container)
    assert (e.outcome, e.payload) == ("uncertain", None) and "Serwer przestał działać" in e.error
    await other.release_due()
    await other.drain()
    assert shop.bodies == []
    listed = (await client.get(f"/api/process-runs/{world['run']}/effects")).json()
    assert listed["items"][0]["undecided"] and listed["uncertain"] == 1


async def test_shutdown_while_sending_is_uncertain(client, container, world, shop, monkeypatch):
    monkeypatch.setattr("modules.effects.waiting.SHUTDOWN_SECONDS", 0.05)
    await _hold(container, world)
    shop.gate = asyncio.Event()
    await _due(container)
    await container.waiting.release_due()
    await asyncio.wait_for(shop.entered.wait(), 5)
    await container.waiting.shutdown()
    assert (await _one(container)).outcome == "uncertain"
    shop.gate = None
    await _release(container)
    assert len(shop.bodies) == 1


async def test_late_answer_corrects_an_expired_lease_but_not_a_human(
    client, container, world, shop
):
    """Węzeł zamarł dłużej niż dzierżawa i jednak dostał odpowiedź."""
    for decided in (False, True):
        shop.gate, shop.entered = asyncio.Event(), asyncio.Event()
        effect_id = await _hold(container, world)
        await _due(container)
        await container.waiting.release_due()
        await asyncio.wait_for(shop.entered.wait(), 5)
        async with container.db.sessionmaker() as s:
            await s.execute(
                update(Effect)
                .where(Effect.id == effect_id)
                .values(lease_until=utcnow() - timedelta(seconds=1))
            )
            await s.commit()
        await _second_node(container).sweep()
        if decided:
            r = await client.post(f"/api/effects/{effect_id}/resolve", json={"happened": False})
            assert r.status_code == 200, r.text
        shop.gate.set()
        await container.waiting.drain()
        async with container.db.sessionmaker() as s:
            e = await s.get(Effect, effect_id)
        assert e.outcome == ("unsent" if decided else "done")


@pytest.mark.parametrize(
    ("status", "error", "undecided"),
    [
        (409, None, False),
        (500, None, True),
        (202, None, False),
        (201, httpx.ReadTimeout("wolno"), True),
    ],
)
async def test_unclear_answer_waits_for_a_human(
    client, container, world, shop, status, error, undecided
):
    shop.status, shop.error = status, error
    effect_id = await _hold(container, world)
    await _release(container)
    item = (await client.get(f"/api/process-runs/{world['run']}/effects")).json()["items"][0]
    assert item["undecided"] is undecided, item
    r = await client.post(f"/api/effects/{effect_id}/resolve", json={"happened": True})
    assert r.status_code == (200 if undecided else 409), r.text
    if undecided:
        assert r.json()["outcome"] == "done" and not r.json()["undecided"]
        again = await client.post(f"/api/effects/{effect_id}/resolve", json={"happened": False})
        assert again.status_code == 409
    await _release(container)
    assert len(shop.bodies) == 1


async def test_connection_refused_means_nothing_went_out(client, container, world, shop):
    shop.error = httpx.ConnectError("odmowa")
    await _hold(container, world)
    await _release(container)
    e = await _one(container)
    assert e.outcome == "unsent" and e.error.startswith("Nie wysłano")


async def test_effects_of_one_run_go_out_in_order(client, container, world, shop):
    for n in range(4):
        await _hold(container, world, {"body": {"n": n}})
    await _release(container)
    assert [b["n"] for b in shop.bodies] == [0, 1, 2, 3]


# --- ponowne sprawdzenie przed wysłaniem -----------------------------------------------------------------------


async def _change(container, world, change) -> None:
    async with container.db.sessionmaker() as s:
        svc = await s.get(Service, world["service"])
        change(svc)
        await s.commit()


def _address(svc) -> None:
    svc.base_url = "https://inny.example.com"


def _path(svc) -> None:
    svc.operations = {
        **svc.operations,
        "transfer": {**svc.operations["transfer"], "path": "/wszystko"},
    }


def _gone(svc) -> None:
    svc.operations = {k: v for k, v in svc.operations.items() if k != "transfer"}


def _mock(svc) -> None:
    svc.settings = {**(svc.settings or {}), "mock": True}


@pytest.mark.parametrize("change", [_address, _path, _gone, _mock])
async def test_changed_service_stops_the_effect(client, container, world, shop, change):
    await _hold(container, world)
    await _change(container, world, change)
    await _release(container)
    e = await _one(container)
    assert (e.outcome, e.payload) == ("unsent", None) and e.error.startswith("Nie wysłano")
    assert shop.bodies == []


async def test_other_credential_stops_the_effect(client, container, world, shop):
    r = await client.post(
        "/api/credentials", json={"name": "Inne", "kind": "bearer", "secret": {"token": "t-inne"}}
    )
    await _hold(container, world)
    await _change(container, world, lambda svc: setattr(svc, "credential_id", r.json()["id"]))
    await _release(container)
    assert (await _one(container)).outcome == "unsent" and shop.bodies == []


async def test_deleted_service_stops_the_effect(client, container, world, shop):
    await _hold(container, world)
    async with container.db.sessionmaker() as s:
        await s.delete(await s.get(Service, world["service"]))
        await s.commit()
    await _release(container)
    assert (await _one(container)).outcome == "unsent" and shop.bodies == []


async def test_agent_that_lost_the_tool_does_not_send(client, container, world, shop):
    await _hold(container, world)
    await _skills(client, world["agent_id"], [])
    await _release(container)
    e = await _one(container)
    assert e.outcome == "unsent" and "nie ma już dostępu" in e.error and shop.bodies == []


async def test_disabled_account_stops_effects_of_its_own_runs(client, container, world, shop):
    await _hold(container, world, run="chat")
    async with container.db.sessionmaker() as s:
        await s.execute(update(User).where(User.username == "ola").values(is_active=False))
        await s.commit()
    await _release(container)
    assert (await _one(container)).outcome == "unsent" and shop.bodies == []


# --- koniec przebiegu ------------------------------------------------------------------------------------------


@pytest.mark.parametrize("which", ["run", "agent", "step"])
async def test_interrupted_run_takes_its_effects_along(client, container, world, shop, which):
    """Przerwany proces, przerwany agent i krok unieważniony cofnięciem: nic nie wychodzi, nawet po czasie."""
    await _hold(container, world)
    async with container.db.sessionmaker() as s:
        if which == "step":
            await s.execute(update(StepRun).where(StepRun.id == world["step"]).values(voided=True))
        else:
            table = ProcessRun if which == "run" else AgentRun
            await s.execute(
                update(table).where(table.id == world[which]).values(status="cancelled")
            )
        await s.commit()
    await _due(container)
    with pytest.raises(DomainError):  # nawet z pominięciem wszystkich wcześniejszych sprawdzeń
        await container.waiting.claim((await _one(container)).id)
    await _release(container)
    e = await _one(container)
    assert (e.outcome, e.payload) == ("stopped", None) and shop.bodies == []
    with pytest.raises(DomainError) as refused:
        await _hold(container, world)
    assert refused.value.code == "effects.run_ended"


async def test_parent_run_ending_stops_a_branch(client, container, world, shop):
    await _hold(container, world, run="branch")
    async with container.db.sessionmaker() as s:
        await s.execute(
            update(ProcessRun).where(ProcessRun.id == world["run"]).values(status="failed")
        )
        await s.commit()
    await _release(container)
    assert (await _one(container)).outcome == "stopped" and shop.bodies == []


async def test_deleted_run_never_sends(client, container, world, shop):
    await _hold(container, world)
    assert (await client.delete(f"/api/process-runs/{world['run']}")).status_code == 204
    await _release(container)
    assert await _effects(container) == [] and shop.bodies == []


# --- sekrety ---------------------------------------------------------------------------------------------------


async def test_arguments_are_sealed_shown_redacted_and_removed(client, container, world, shop):
    secret = "Tajne-Haslo-" + "x" * 20
    sku = "SKU-A1"  # z myślnikiem: losowy szyfrogram (base64) nie może go zawierać przypadkiem
    args = {"body": {"password": secret, "sku": sku}}
    for ending in ("stop", "send"):
        effect_id = await _hold(container, world, args)
        async with container.db.sessionmaker() as s:
            e = await s.get(Effect, effect_id)
            assert e.payload is not None and secret not in json.dumps(e.payload)
            assert sku not in json.dumps(e.payload) and secret not in e.args
        listed = await client.get(f"/api/process-runs/{world['run']}/effects")
        assert secret not in listed.text and sku in listed.text
        if ending == "stop":
            await client.post(f"/api/effects/{effect_id}/stop")
        else:
            await _release(container)
            assert shop.bodies == [{"password": secret, "sku": sku}]
        async with container.db.sessionmaker() as s:
            e = await s.get(Effect, effect_id)
            assert e.payload is None and e.result is None
            audits = await s.scalars(select(AuditLog))
            assert secret not in json.dumps([a.data for a in audits], default=str)


async def test_key_rotation_keeps_waiting_effects_readable(client, container, world, shop):
    old, new = "stary-klucz-" + "a" * 40, "nowy-klucz-" + "b" * 40
    crypto.configure(old)
    await _hold(container, world)
    crypto.configure(new, [old])
    assert (await key_rotation.rotate_all(container.db.sessionmaker))["effects"] == 1
    assert (await key_rotation.rotate_all(container.db.sessionmaker))["effects"] == 0
    crypto.configure(new)
    await _release(container)
    assert shop.bodies == [{"sku": "A1"}]


# --- agent -----------------------------------------------------------------------------------------------------


async def test_agent_gets_a_number_and_no_promise(client, container, world, shop):
    async with container.db.sessionmaker() as s:
        token = await mcp_gateway.issue(
            s,
            tools=[mcp_gateway.ToolRef(world["service"], "transfer")],
            builtins=[],
            run_id=world["agent"],
            agent_id=world["agent_id"],
            ttl=timedelta(hours=1),
        )
        await s.commit()
    h = {"Authorization": f"Bearer {token}"}

    async def rpc(method: str, params: dict) -> dict:
        r = await client.post(
            "/api/mcp",
            json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
            headers=h,
        )
        assert r.status_code == 200, r.text
        return r.json()["result"]

    [tool] = (await rpc("tools/list", {}))["tools"]
    assert "poczekalni" in tool["description"]
    out = await rpc("tools/call", {"name": tool["name"], "arguments": ORDER})
    answer = json.loads(out["content"][0]["text"])
    e = await _one(container)
    assert answer["status"] == "held" and answer["held"]["number"] == e.id[:8]
    assert "Nie powtarzaj" in answer["message"] and shop.bodies == []


async def test_waiting_and_unclear_come_first_and_cover_chats(client, container, world, shop):
    await _call(container, world, "create_order", {"body": {}})
    shop.status = 500
    await _hold(container, world)
    await _release(container)
    await _hold(container, world)
    await _hold(container, world, run="chat")
    page = (await client.get(f"/api/process-runs/{world['run']}/effects")).json()
    assert [i["outcome"] for i in page["items"]] == ["uncertain", "waiting", "done"]
    mine = (await client.get("/api/effects/waiting")).json()
    assert sorted(i["outcome"] for i in mine["items"]) == ["uncertain", "waiting", "waiting"]
    assert None in [i["process_run_id"] for i in mine["items"]]


# --- dostęp ----------------------------------------------------------------------------------------------------


async def _headers(client, who: str) -> dict[str, str]:
    r = await client.post(
        "/api/auth/login", json={"username": who, "password": PASSWORD, "bearer": True}
    )
    client.cookies.clear()
    return {"Authorization": f"Bearer {r.json()['token']}"}


async def test_who_can_stop_and_resolve(client, container, world, shop):
    """Właściciel procesu i osoba prowadząca przebieg tak, obcy 404, niezalogowany 401."""
    async with container.db.sessionmaker() as s:
        jan = await s.scalar(select(User.id).where(User.username == "jan"))
    first, second = [await _hold(container, world) for _ in range(2)]
    container.settings.auth_enabled = True
    for path, body in ((f"{first}/stop", None), (f"{first}/resolve", {"happened": True})):
        assert (await client.post(f"/api/effects/{path}", json=body)).status_code == 401
    as_jan, as_ola = await _headers(client, "jan"), await _headers(client, "ola")
    for path, body in ((f"{first}/stop", None), (f"{first}/resolve", {"happened": True})):
        r = await client.post(f"/api/effects/{path}", json=body, headers=as_jan)
        assert r.status_code == 404, r.text
    assert (await client.post("/api/effects/brak/stop", headers=as_ola)).status_code == 404
    assert (await client.get("/api/effects/waiting")).status_code == 401
    for headers, seen in ((as_jan, 0), (as_ola, 2)):
        listed = await client.get("/api/effects/waiting", headers=headers)
        assert listed.status_code == 200 and listed.json()["total"] == seen
    page = await client.get(f"/api/process-runs/{world['run']}/effects", headers=as_ola)
    assert page.json()["can_decide"] and page.json()["waiting"] == 2
    r = await client.post(f"/api/effects/{first}/stop", headers=as_ola)
    assert r.status_code == 200 and r.json()["outcome"] == "stopped" and "ola" in r.json()["error"]
    assert (await client.post(f"/api/effects/{first}/stop", headers=as_ola)).status_code == 409
    # Jan prowadzi przebieg cudzego procesu
    async with container.db.sessionmaker() as s:
        await s.execute(
            update(ProcessRun).where(ProcessRun.id == world["run"]).values(owner_id=jan)
        )
        await s.commit()
    r = await client.post(f"/api/effects/{second}/stop", headers=as_jan)
    assert r.status_code == 200, r.text
    async with container.db.sessionmaker() as s:
        stops = list(await s.scalars(select(AuditLog).where(AuditLog.action == "effect.stop")))
    assert len(stops) == 2 and all(a.actor_id for a in stops)
