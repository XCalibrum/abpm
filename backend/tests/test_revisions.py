# SPDX-License-Identifier: LicenseRef-ABPM
"""Konflikt zapisu (``app.core.revision``) dla agentów, skilli, wiedzy, obiektów, stron i szablonów formularzy:
zapis z nieaktualnej wersji jest odrzucany, ta sama treść i zapis bez ``base`` przechodzą."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from typing import Any

import pytest
from httpx import AsyncClient

Body = dict[str, Any]


def _agent(text: str) -> Body:
    return {"name": "Recepcja", "description": text}


def _skill(text: str) -> Body:
    return {"name": "Odpowiedzi", "instructions": text}


def _knowledge(text: str) -> Body:
    return {"kind": "text", "title": "Cennik", "value": text}


def _object(text: str) -> Body:
    return {
        "name": "Reklamacja",
        "description": text,
        "fields": [{"key": "temat", "label": "Temat", "type": "text"}],
    }


def _page(text: str) -> Body:
    return {"name": "Pulpit", "description": text, "components": []}


def _template(text: str) -> Body:
    form = {"sections": [{"fields": [{"key": "temat", "label": "Temat", "type": "text"}]}]}
    return {"name": "Zgłoszenie", "description": text, "form": form}


KINDS: list[tuple[str, str, Callable[[str], Body]]] = [
    ("agents", "/api/agents", _agent),
    ("skills", "/api/skills", _skill),
    ("knowledge", "/api/knowledge", _knowledge),
    ("objects", "/api/objects", _object),
    ("pages", "/api/pages", _page),
    ("form_library", "/api/form-templates", _template),
]


async def _make(client: AsyncClient, path: str, body: Body) -> Body:
    r = await client.post(path, json=body)
    assert r.status_code == 201, r.text
    return r.json()


async def _save(client: AsyncClient, url: str, body: Body, base: str | None):
    return await client.put(url, json=body, params={"base": base} if base else {})


@pytest.mark.parametrize(("kind", "path", "body"), KINDS, ids=[k[0] for k in KINDS])
async def test_stale_save_is_refused(client: AsyncClient, kind: str, path: str, body) -> None:
    item = await _make(client, path, body("start"))
    url = f"{path}/{item['id']}"
    assert item["revision"] == (await client.get(url)).json()["revision"]
    first = await _save(client, url, body("pierwsza"), item["revision"])
    assert first.status_code == 200, first.text
    assert first.json()["revision"] != item["revision"]

    stale = await _save(client, url, body("druga"), item["revision"])
    assert stale.status_code == 409, stale.text
    assert stale.json()["error"]["code"] == f"{kind}.stale"
    assert (await client.get(url)).json()["revision"] == first.json()["revision"]

    # ta sama treść i starsze wywołania bez base przechodzą
    assert (await _save(client, url, body("pierwsza"), item["revision"])).status_code == 200
    assert (await _save(client, url, body("trzecia"), None)).status_code == 200


@pytest.mark.parametrize(("kind", "path", "body"), KINDS, ids=[k[0] for k in KINDS])
async def test_two_saves_at_once_lose_nothing(
    client: AsyncClient, kind: str, path: str, body
) -> None:
    item = await _make(client, path, body("start"))
    url = f"{path}/{item['id']}"
    one, two = await asyncio.gather(
        _save(client, url, body("a"), item["revision"]),
        _save(client, url, body("b"), item["revision"]),
    )
    assert sorted([one.status_code, two.status_code]) == [200, 409], (one.text, two.text)


@pytest.mark.parametrize(("kind", "path", "body"), KINDS, ids=[k[0] for k in KINDS])
async def test_save_of_missing_element_is_404(
    client: AsyncClient, kind: str, path: str, body
) -> None:
    r = await _save(client, f"{path}/00000000-0000-0000-0000-000000000000", body("x"), "abc")
    assert r.status_code == 404, r.text


async def test_object_layouts_have_their_own_revision(client: AsyncClient) -> None:
    obj = await _make(client, "/api/objects", _object("start"))
    url = f"/api/objects/{obj['id']}"
    layout = {
        "key": "",
        "name": "Krótki",
        "sections": [{"title": "", "columns": 1, "fields": ["temat"]}],
    }
    saved = await _save(client, f"{url}/layouts", {"layouts": [layout]}, obj["layouts_revision"])
    assert saved.status_code == 200, saved.text
    # zapis układów nie psuje wersji pól otwartego edytora
    assert saved.json()["revision"] == obj["revision"]
    assert (await _save(client, url, _object("po"), obj["revision"])).status_code == 200
    stale = await _save(client, f"{url}/layouts", {"layouts": []}, obj["layouts_revision"])
    assert stale.status_code == 409
    assert stale.json()["error"]["code"] == "objects.stale"


async def test_recipe_written_by_server_is_not_a_foreign_edit(
    client: AsyncClient, container
) -> None:
    from modules import agents

    item = await _make(client, "/api/knowledge", _knowledge("start"))
    async with container.db.sessionmaker() as s:
        row = await s.get(agents.LibraryKnowledge, item["id"])
        row.config = {**(row.config or {}), "recipe": {"roots": {}}}
        await s.commit()
    r = await _save(client, f"/api/knowledge/{item['id']}", _knowledge("po"), item["revision"])
    assert r.status_code == 200, r.text
