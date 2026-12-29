# SPDX-License-Identifier: LicenseRef-ABPM
"""Strony publiczne po przeglądzie bezpieczeństwa: drogi, którymi coś stawało się publiczne bez zgody człowieka."""

from __future__ import annotations

from modules import identity, mcp_gateway
from modules.builder.pages import PAGE_TOOLS
from modules.builder.tests.test_builder_resources import _call
from modules.objects import ObjectRecord
from modules.objects.models import RecordLock
from modules.pages.tests.test_apps import _object, _record
from modules.pages.tests.test_navigation import _page
from modules.pages.tests.test_public import (  # noqa: F401  (fixtury)
    _enable,
    _fresh_limits,
    _preview,
    _url,
    clinic,
)


async def _change_page(client, page_id: str, components: list[dict], **extra) -> None:
    now = (await client.get(f"/api/pages/{page_id}?draft=true")).json()
    body = {"name": now["name"], "components": components, **extra}
    r = await client.put(f"/api/pages/{page_id}", json=body)
    assert r.status_code == 200, r.text


async def _headers(container, client) -> dict[str, str]:
    await client.get("/api/agents")  # tworzy administratora
    async with container.db.sessionmaker() as s:
        uid = (await identity.resolve_principal(s)).user_id
        token = await mcp_gateway.issue(
            s, tools=[], builtins=list(PAGE_TOOLS), run_id="run-pub", agent_id="a", user_id=uid
        )
        await s.commit()
    return {"Authorization": f"Bearer {token}"}


async def _guest_ids(client, token: str) -> list[str]:
    page = (await client.get(f"/api/public-pages/{token}")).json()["page"]
    return [c["id"] for c in page["components"]]


async def test_new_text_or_link_needs_consent_like_new_data(client):
    components = [{"id": "a", "type": "markdown", "text": "Cennik"}]
    page = await _page(client, "Oferta", components)
    token = await _enable(client, page["id"])
    assert await _guest_ids(client, token) == ["a"]
    components += [
        {"id": "b", "type": "markdown", "text": "Notatka tylko dla zespołu"},
        {"id": "c", "type": "button", "action": "url", "url": "https://wewnetrzne.example/x"},
    ]
    await _change_page(client, page["id"], components)
    assert await _guest_ids(client, token) == ["a"]
    rows = (await _preview(client, page["id"]))["pages"][0]["components"]
    assert [(c["id"], c["on"]) for c in rows] == [("a", True), ("b", False), ("c", False)]
    await _enable(client, page["id"])
    assert await _guest_ids(client, token) == ["a", "b", "c"]


async def test_agent_cannot_publish_or_rename_what_guests_see(client, container):
    page = await _page(client, "Oferta", [{"id": "a", "type": "markdown", "text": "Cennik"}])
    child = await _page(client, "Podstrona", [], parent_id=page["id"])
    token = await _enable(client, child["id"])
    h = await _headers(container, client)

    async def edit(page_id: str, **changes) -> tuple[bool, str]:
        return await _call(client, h, "builder_edit_page", id=page_id, **changes)

    # szkic agent może zmieniać, publikuje człowiek
    css = ".xpage::after { content: 'x' }"
    err, text = await _call(client, h, "builder_set_page_style", id=page["id"], css=css)
    assert not err, text
    # styl strony nadrzędnej trafia do publicznej podstrony
    err, text = await _call(client, h, "builder_publish_page", id=page["id"])
    assert err and "publiczn" in text, text
    err, text = await edit(child["id"], components=[{"id": "n", "type": "markdown", "text": "x"}])
    assert not err, text
    err, text = await _call(client, h, "builder_publish_page", id=child["id"])
    assert err and "publiczn" in text, text
    err, text = await edit(child["id"], name="Dane klienta")
    assert err and "publiczn" in text, text
    assert (await client.get(f"/api/public-pages/{token}")).json()["name"] == "Podstrona"


async def test_description_stays_inside(client):
    page = await _page(client, "Oferta", [], description="Notatka: cennik od maja w górę")
    token = await _enable(client, page["id"])
    r = await client.get(f"/api/public-pages/{token}")
    assert "cennik od maja" not in r.text


async def test_reordered_referenced_object_needs_consent_again(client, clinic):  # noqa: F811
    await _record(
        client, clinic["visit"], pacjent="P", lekarz=clinic["anna"], od="2026-01-05T10:00"
    )
    page = await _page(
        client,
        "Grafik",
        [
            {
                "id": "g",
                "type": "gallery",
                "object_id": clinic["visit"],
                "columns": ["od", "lekarz"],
            }
        ],
    )
    token = await _enable(client, page["id"])
    url = _url(token, page["id"], "g", "data")
    assert "Anna" in (await client.get(url)).text
    doctor = (await client.get(f"/api/objects/{clinic['doctor']}")).json()
    fields = sorted(doctor["fields"], key=lambda f: f["key"] != "telefon_prywatny")
    r = await client.put(
        f"/api/objects/{clinic['doctor']}", json={"name": doctor["name"], "fields": fields}
    )
    assert r.status_code == 200, r.text
    # nazwą lekarza byłby teraz jego prywatny telefon
    after = await client.get(url)
    assert "600100200" not in after.text and after.status_code == 404


async def _task(client) -> tuple[str, str, str, str]:
    task = await _object(
        client,
        {
            "name": "Zadanie",
            "fields": [
                {"label": "Tytuł", "type": "text", "required": True},
                {"label": "Etap", "type": "choice", "options": ["a", "b"]},
            ],
        },
    )
    mine = await _record(client, task, tytul="Jawne", etap="a")
    page = await _page(
        client,
        "Tablica",
        [
            {"id": "k", "type": "kanban", "object_id": task, "group_by": "etap"}
            | {"columns": ["tytul"]}
        ],
    )
    edit = await _page(
        client,
        "Zmiana",
        [
            {"id": "f", "type": "form", "object_id": task, "form_mode": "edit"}
            | {"param": "_record", "columns": ["tytul"]}
        ],
    )
    now = (await client.get(f"/api/pages/{page['id']}?draft=true")).json()["components"]
    now[0]["open_page_id"] = edit["id"]
    await _change_page(client, page["id"], now)
    return task, mine, page["id"], edit["id"]


async def test_locked_record_does_not_name_the_run(client, container):
    task, mine, board, edit = await _task(client)
    token = await _enable(client, board)
    async with container.db.sessionmaker() as s:
        assert await s.get(ObjectRecord, mine)
        s.add(
            RecordLock(
                record_id=mine,
                object_id=task,
                scope_run_id="run-1",
                fork_id="",
                owner_run_id="run-1",
                holder="Windykacja Kowalskiego",
            )
        )
        await s.commit()
    for r in (
        await client.put(_url(token, board, "k", f"cards/{mine}"), json={"to": "b"}),
        await client.put(
            _url(token, edit, "f", f"form/{mine}", _record=mine), json={"data": {"tytul": "N"}}
        ),
    ):
        assert r.status_code == 409 and "Kowalskiego" not in r.text, r.text


async def test_errors_about_fields_outside_the_form_stay_inside(client):
    task, mine, board, edit = await _task(client)
    token = await _enable(client, board)
    obj = (await client.get(f"/api/objects/{task}")).json()
    extra = {"label": "Marża wewnętrzna", "type": "number", "required": True}
    r = await client.put(
        f"/api/objects/{task}", json={"name": obj["name"], "fields": [*obj["fields"], extra]}
    )
    assert r.status_code == 200, r.text
    r = await client.put(
        _url(token, edit, "f", f"form/{mine}", _record=mine), json={"data": {"tytul": "N"}}
    )
    assert r.status_code == 422 and "Marża" not in r.text and "marza" not in r.text, r.text
