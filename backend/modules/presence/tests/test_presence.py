# SPDX-License-Identifier: LicenseRef-ABPM
"""Obecność przy procesie i zdarzenia o zmianach."""

from __future__ import annotations

import asyncio
from datetime import timedelta

from sqlalchemy import update

from app.core.db import utcnow
from app.wiring import Container
from modules import presence, processes
from modules.identity import Principal, User
from modules.processes import ProcessSpec


def person(user_id: str, *, admin: bool = False) -> Principal:
    perms = {"*"} if admin else {"process.manage", "task.work"}
    return Principal(
        user_id=user_id,
        username=user_id,
        display_name=user_id.title(),
        permissions=frozenset(perms),
    )


async def users(c: Container, *names: str) -> None:
    async with c.db.sessionmaker() as s:
        for n in names:
            s.add(User(id=n, username=n, display_name=n.title()))
        await s.commit()


async def make_process(c: Container, owner: str, *, public: bool = False) -> str:
    async with c.db.sessionmaker() as s:
        p = await processes.create_process(s, person(owner), ProcessSpec(name="Faktury"))
        if public:
            p.visibility = "public"
        await s.commit()
        return p.id


async def beat(c: Container, who: Principal, pid: str) -> list[dict[str, str]]:
    async with c.db.sessionmaker() as s:
        found = await presence.heartbeat(s, who, "process", pid)
        await s.commit()
        return found


async def test_heartbeat_shows_other_editors_and_expires(container: Container) -> None:
    await users(container, "anna", "jan")
    pid = await make_process(container, "anna", public=True)
    anna, boss = person("anna"), person("jan", admin=True)
    assert await beat(container, anna, pid) == []
    assert [o["name"] for o in await beat(container, boss, pid)] == ["Anna"]
    assert [o["name"] for o in await beat(container, anna, pid)] == ["Jan"]
    async with container.db.sessionmaker() as s:
        stale = utcnow() - presence.PRESENCE_TTL - timedelta(seconds=1)
        await s.execute(
            update(presence.ElementPresence)
            .where(presence.ElementPresence.user_id == "anna")
            .values(seen_at=stale)
        )
        await s.commit()
    assert await beat(container, boss, pid) == []


async def test_private_element_is_hidden_and_viewer_leaves_no_trace(container: Container) -> None:
    await users(container, "anna", "jan", "ola")
    private = await make_process(container, "anna")
    async with container.db.sessionmaker() as s:
        assert not await presence.allowed(s, person("jan"), "process", private)
        assert not await presence.allowed(s, person("jan"), "unknown", private)
    async with container.db.sessionmaker() as s:
        try:
            await presence.heartbeat(s, person("jan"), "process", private)
        except Exception as exc:
            assert getattr(exc, "status_code", None) == 404
        else:
            raise AssertionError("cudzy prywatny proces nie przyjmuje pulsu")


async def test_public_viewer_without_edit_right_sees_but_is_not_listed(
    container: Container,
) -> None:
    await users(container, "anna", "jan")
    pid = await make_process(container, "anna", public=True)
    viewer = Principal(user_id="jan", username="jan", display_name="Jan", permissions=frozenset())
    anna = person("anna")
    await beat(container, anna, pid)
    assert [o["name"] for o in await beat(container, viewer, pid)] == ["Anna"]
    assert await beat(container, anna, pid) == []


async def test_live_stream_sends_change_only_to_people_with_access(container: Container) -> None:
    await users(container, "anna", "jan")
    hub = container.runs.live
    mine, other = hub.subscribe(person("anna")), hub.subscribe(person("jan"))
    try:
        await asyncio.sleep(0.01)
        pid = await make_process(container, "anna")
        await hub.push_changes()
        sent = mine.queue.get_nowait()
        assert sent == {"kind": "element.changed", "element": "process", "id": pid}
        assert other.queue.empty()
        await hub.push_changes()  # ta sama zmiana nie idzie drugi raz
        assert mine.queue.empty()
    finally:
        hub.unsubscribe(mine)
        hub.unsubscribe(other)


async def test_looking_does_not_announce(container: Container) -> None:
    await users(container, "anna", "jan")
    pid = await make_process(container, "anna", public=True)
    anna, boss = person("anna"), person("jan", admin=True)
    async with container.db.sessionmaker() as s:
        assert await presence.look(s, boss, "process", pid) == []
    assert await beat(container, anna, pid) == []


NEW_KINDS = [
    ("agent", "/api/agents", {"name": "Recepcja"}),
    ("skill", "/api/skills", {"name": "Odpowiedzi"}),
    ("knowledge", "/api/knowledge", {"kind": "text", "title": "Cennik", "value": "x"}),
    ("object", "/api/objects", {"name": "Reklamacja", "fields": []}),
    ("page", "/api/pages", {"name": "Pulpit", "components": []}),
    (
        "form_template",
        "/api/form-templates",
        {
            "name": "Zgłoszenie",
            "form": {"sections": [{"fields": [{"key": "t", "label": "T", "type": "text"}]}]},
        },
    ),
]


async def test_new_kinds_are_watched_and_hidden_from_strangers(
    client, container: Container
) -> None:
    """Obecność i znacznik zmiany dla agentów, skilli, wiedzy, obiektów, stron i szablonów."""
    since = utcnow()
    stranger = Principal(
        user_id="obcy", username="obcy", display_name="Obcy", permissions=frozenset()
    )
    await users(container, "obcy", "jan")
    for kind, path, body in NEW_KINDS:
        r = await client.post(path, json=body)
        assert r.status_code == 201, r.text
        item = r.json()["id"]
        r = await client.put(f"/api/presence/{kind}/{item}")
        assert r.status_code == 200, (kind, r.text)
        async with container.db.sessionmaker() as s:
            assert [o["name"] for o in await presence.others(s, stranger, kind, item)], kind
            assert not await presence.allowed(s, stranger, kind, item), kind
            assert not await presence.allowed(s, stranger, kind, item, edit=True), kind
            assert await presence.allowed(s, person("jan", admin=True), kind, item, edit=True), kind
            changed = [(k, i) for k, i, _ in await presence.changes_since(s, since)]
            assert (kind, item) in changed
