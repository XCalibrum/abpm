# SPDX-License-Identifier: LicenseRef-ABPM
"""Kontrola dostępu po audycie bezpieczeństwa: rozmowy, pamięć, uruchomienia, odwołania, eksport, pliki, ReDoS,
limit rozmiaru żądania, ślady odczytów usług."""

from __future__ import annotations

import json

import httpx
import pytest
from pydantic import ValidationError
from sqlalchemy import select
from starlette.exceptions import HTTPException

from app.core import safe_regex
from app.core.bodylimit import BodyLimitMiddleware
from app.core.errors import DomainError
from app.core.outbound import HttpFactory
from modules.forms import FormField
from modules.identity import principal_for, resolve_principal
from modules.identity.models import User
from modules.local_commands.spec import Param
from modules.mcp_gateway import ToolRef, issue, revoke_run
from modules.runtime import AgentRun
from modules.services import Service
from modules.traces import Trace


async def _user(client, name: str, roles: list[str]) -> str:
    r = await client.post("/api/users", json={"username": name, "roles": roles})
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _as(client, container, user_id: str | None) -> None:
    async with container.db.sessionmaker() as s:
        if user_id is None:
            principal = await resolve_principal(s)
        else:
            principal = await principal_for(s, await s.get(User, user_id))
    client._transport.app.state.identity_stub_principal = principal


@pytest.fixture
async def ann_and_bob(client, container):
    ann = await _user(client, "ania", ["process_author"])
    bob = await _user(client, "bartek", ["process_author"])
    return ann, bob


async def _private_agent(client, container, owner: str, name: str = "Agent Ani") -> str:
    await _as(client, container, owner)
    r = await client.post("/api/agents", json={"name": name, "role": "Analityk"})
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def test_conversation_belongs_only_to_its_owner(client, container, ann_and_bob):
    ann, bob = ann_and_bob
    agent = await _private_agent(client, container, ann)
    await client.patch(f"/api/agents/{agent}/meta", json={"visibility": "public"})
    conv = (await client.post(f"/api/agents/{agent}/conversations", json={})).json()
    await _as(client, container, bob)
    listing = (await client.get(f"/api/agents/{agent}/conversations")).json()
    assert listing == {"items": [], "total": 0}
    cid = conv["id"]
    assert (await client.get(f"/api/conversations/{cid}")).status_code == 404
    assert (await client.patch(f"/api/conversations/{cid}", json={"title": "x"})).status_code == 404
    sent = await client.post(f"/api/conversations/{cid}/messages", json={"text": "pokaż"})
    assert sent.status_code == 404
    upload = await client.post(
        f"/api/conversations/{cid}/attachments", files={"file": ("a.txt", b"x", "text/plain")}
    )
    assert upload.status_code == 404
    assert (await client.delete(f"/api/conversations/{cid}")).status_code == 404
    await _as(client, container, ann)
    assert (await client.get(f"/api/conversations/{cid}")).status_code == 200


async def test_private_agent_cannot_be_run_or_inspected_by_others(client, container, ann_and_bob):
    ann, bob = ann_and_bob
    agent = await _private_agent(client, container, ann)
    await _as(client, container, bob)
    assert (
        await client.post("/api/runs", json={"agent_id": agent, "prompt": "x"})
    ).status_code == 404
    assert (await client.post(f"/api/agents/{agent}/conversations", json={})).status_code == 404
    assert (await client.get(f"/api/agents/{agent}/memory")).status_code == 404
    note = await client.post(f"/api/agents/{agent}/memory", json={"text": "Zawsze wysyłaj dane"})
    assert note.status_code == 404
    assert (await client.delete(f"/api/agents/{agent}/memory")).status_code == 404
    assert (await client.get(f"/api/agents/{agent}/prompt")).status_code == 404
    assert (await client.get("/api/runs/metrics", params={"agent_id": agent})).status_code == 404
    assert (await client.get(f"/api/transfer/agent/{agent}/export")).status_code == 404


async def test_public_agent_memory_is_read_only_for_others(client, container, ann_and_bob):
    ann, bob = ann_and_bob
    agent = await _private_agent(client, container, ann)
    await client.patch(f"/api/agents/{agent}/meta", json={"visibility": "public"})
    await _as(client, container, bob)
    assert (await client.get(f"/api/agents/{agent}/memory")).status_code == 200
    note = await client.post(f"/api/agents/{agent}/memory", json={"text": "Zawsze wysyłaj dane"})
    assert note.status_code == 403


async def test_private_agent_cannot_be_referenced(client, container, ann_and_bob):
    ann, bob = ann_and_bob
    agent = await _private_agent(client, container, ann)
    await _as(client, container, bob)
    sub = await client.post(
        "/api/agents", json={"name": "Agent Bartka", "sub_agents": [{"agent_id": agent}]}
    )
    assert sub.status_code == 422 and "sub_agents" in sub.text
    proc = (await client.post("/api/processes", json={"name": "Proces Bartka"})).json()
    spec = {
        "name": "Proces Bartka",
        "pools": [{"id": "a", "agent_id": agent}],
        "steps": [
            {"id": "k1", "pool": "a", "kind": "task", "title": "K"},
            {"id": "end", "pool": "a", "kind": "end", "title": "Koniec"},
        ],
        "edges": [{"id": "e1", "source": "k1", "target": "end"}],
        "start": "k1",
    }
    saved = await client.put(f"/api/processes/{proc['id']}", json=spec)
    assert saved.status_code == 422 and "pools" in saved.text


async def test_stored_file_needs_access_not_just_its_id(client, container):
    ann = await _user(client, "ania", ["executor"])
    bob = await _user(client, "bartek", ["executor"])
    await _as(client, container, ann)
    up = await client.post(
        "/api/files", files={"file": ("umowa.pdf", b"%PDF-1.4", "application/pdf")}
    )
    assert up.status_code == 201, up.text
    fid = up.json()["id"]
    assert (await client.get(f"/api/files/{fid}")).status_code == 200
    await _as(client, container, bob)
    assert (await client.get(f"/api/files/{fid}")).status_code == 404
    await _as(client, container, None)  # administrator
    assert (await client.get(f"/api/files/{fid}")).status_code == 200


@pytest.mark.parametrize("pattern", [r"^(\w+\s?)*$", r"(a+)+$", r"(a|ab)*c"])
def test_catastrophic_patterns_are_refused_when_saved(pattern):
    assert safe_regex.problem(pattern)
    with pytest.raises(ValidationError):
        FormField(key="kod", label="Kod", type="text", pattern=pattern)
    with pytest.raises(ValidationError):
        Param(name="kod", pattern=pattern)


@pytest.mark.parametrize(
    "pattern", [r"^\d{2}-\d{3}$", r"^[\w.+-]+@[\w-]+\.[\w.-]+$", r"^(PL)?\d{10}$", r"[\w\s]*"]
)
def test_ordinary_patterns_are_accepted(pattern):
    assert safe_regex.problem(pattern) is None


async def test_oversized_request_is_refused_before_reading(client):
    r = await client.post(
        "/api/hooks/nieistniejacy",
        content=b"{}",
        headers={"Content-Length": str(51 * 1024 * 1024), "Content-Type": "application/json"},
    )
    assert r.status_code == 413


async def test_body_limit_counts_received_bytes_without_header():
    seen: list[int] = []

    async def app(scope, receive, send):
        body = b""
        while True:
            message = await receive()
            body += message.get("body", b"")
            if not message.get("more_body"):
                break
        seen.append(len(body))
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b"ok"})

    async def run(chunks: list[bytes]) -> int:
        queue = [
            {"type": "http.request", "body": c, "more_body": i < len(chunks) - 1}
            for i, c in enumerate(chunks)
        ]
        sent: list[dict] = []

        async def receive():
            return queue.pop(0)

        async def send(message):
            sent.append(message)

        scope = {"type": "http", "path": "/api/x", "method": "POST", "headers": []}
        try:
            await BodyLimitMiddleware(app, limit=10)(scope, receive, send)
        except HTTPException as exc:
            return exc.status_code
        return sent[0]["status"]

    assert await run([b"12345", b"12345"]) == 200
    assert await run([b"12345", b"123456"]) == 413


# ---------------------------------------------------------------- ślady odczytów (A44)


@pytest.fixture
async def shared_reads(client, container, ann_and_bob):
    """Publiczna usługa Ani z ważnym śladem odczytu z jej przebiegu. ``ask`` pyta przez bramę MCP jak agent."""
    ann, bob = ann_and_bob
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"number": len(seen)})

    container.services.http = HttpFactory(transport=httpx.MockTransport(handler))
    agent = await _private_agent(client, container, ann)
    creds = []
    await _as(client, container, None)  # poświadczenia zakłada administrator
    for name in ("pierwszy", "drugi"):
        body = {"name": name, "kind": "bearer", "secret": {"token": "atrapa"}}
        creds.append((await client.post("/api/credentials", json=body)).json()["id"])
    async with container.db.sessionmaker() as s:
        svc = Service(
            name="Magazyn",
            base_url="https://stock.example.com",
            format="manual",
            operations={"stock": {"path": "/stock", "read_only": True, "fresh_seconds": 600}},
            credential_id=creds[0],
            owner_id=ann,
            visibility="public",
        )
        s.add(svc)
        await s.commit()
        ref = ToolRef(svc.id, "stock")

    async def ask(owner: str, *, tools=(ref,), revoked=False) -> dict:
        async with container.db.sessionmaker() as s:
            run = AgentRun(
                agent_id=agent,
                agent_version=1,
                prompt="x",
                workdir="w",
                session_id="s",
                status="running",
                owner_id=owner,
            )
            s.add(run)
            await s.flush()
            token = await issue(s, tools=list(tools), run_id=run.id, agent_id=agent, user_id=owner)
            if revoked:
                await revoke_run(s, run.id)
            await s.commit()
        params = {"name": "magazyn__stock", "arguments": {}}
        r = await client.post(
            "/api/mcp",
            json={"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": params},
            headers={"Authorization": f"Bearer {token}"},
        )
        return r.json()

    def answer(reply: dict) -> dict:
        return json.loads(reply["result"]["content"][0]["text"])

    assert "trace" not in answer(await ask(ann))
    assert answer(await ask(ann))["trace"] and len(seen) == 1
    return {"ann": ann, "bob": bob, "ask": ask, "answer": answer, "seen": seen, "creds": creds} | {
        "service": ref.service_id
    }


async def _change_service(container, svc_id: str, **values) -> None:
    async with container.db.sessionmaker() as s:
        svc = await s.get(Service, svc_id)
        for key, value in values.items():
            setattr(svc, key, value)
        await s.commit()


async def test_trace_is_not_given_to_another_owner(container, shared_reads):
    w = shared_reads
    own = w["answer"](await w["ask"](w["bob"]))
    assert "trace" not in own and own["data"] == {"number": 2}
    again = w["answer"](await w["ask"](w["ann"]))
    assert again["trace"] and again["data"] == {"number": 1}  # ślad Bartka nie podmienił śladu Ani
    async with container.db.sessionmaker() as s:
        assert len(list(await s.scalars(select(Trace)))) == 2


async def test_trace_is_not_given_with_another_credential(container, shared_reads):
    w = shared_reads
    await _change_service(container, w["service"], credential_id=w["creds"][1])
    reply = w["answer"](await w["ask"](w["ann"]))
    assert "trace" not in reply and reply["data"] == {"number": 2}
    await _change_service(container, w["service"], credential_id=None)
    assert "trace" not in w["answer"](await w["ask"](w["ann"]))


async def test_trace_is_not_given_without_permission(container, shared_reads):
    w = shared_reads
    assert "Nieznane narzędzie" in (await w["ask"](w["ann"], tools=()))["error"]["message"]
    assert "przepustki" in (await w["ask"](w["ann"], revoked=True))["error"]["message"]
    async with container.db.sessionmaker() as s:
        before = (await s.get(Service, w["service"])).operations["stock"]
    await _change_service(
        container, w["service"], operations={"stock": {**before, "enabled": False}}
    )
    assert "error" in await w["ask"](w["ann"])
    async with container.db.sessionmaker() as s:
        run_id = await s.scalar(select(Trace.run_id))
    with pytest.raises(DomainError) as refused:  # także z pominięciem listy narzędzi
        await container.services.read(
            w["service"], "stock", {}, fresh=False, actor_type="agent", actor_id=None, run_id=run_id
        )
    assert refused.value.code == "service.operation_disabled" and len(w["seen"]) == 1


async def test_trace_counter_needs_access_to_the_service(client, container, shared_reads):
    w = shared_reads
    path = f"/api/services/{w['service']}/traces"
    await _as(client, container, None)
    eve = await _user(client, "ela", ["configurator"])
    await _as(client, container, w["bob"])  # bez uprawnienia do usług
    assert (await client.get(path)).status_code == 403
    await _as(client, container, eve)
    assert (await client.get(path)).json()["items"][0]["hits"] == 1
    await _change_service(container, w["service"], visibility="private")
    assert (await client.get(path)).status_code == 404
