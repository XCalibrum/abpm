# SPDX-License-Identifier: LicenseRef-ABPM
from __future__ import annotations

import pytest

from modules import identity
from modules.identity import sessions

PASSWORD = "Atrapa-Testowa#7x9-test"
FORM = {
    "sections": [
        {
            "title": "Wniosek",
            "fields": [
                {"label": "Klient", "type": "text"},
                {"label": "Kwota", "type": "number"},
                {"label": "Pilne", "type": "boolean", "required": False},
                {"label": "Rodzaj", "type": "choice", "options": ["Zakup", "Zwrot"]},
                {"label": "Faktury", "type": "table", "columns": [{"label": "Numer"}]},
                {"label": "Podsumowanie", "type": "text", "source": "step", "step": "s1"},
            ],
        }
    ]
}


def _body(**extra) -> dict:
    return {
        "name": "Zakup biurowy",
        "form": FORM,
        "values": {"klient": "Atrapa Sp. z o.o.", "kwota": "120,5", "rodzaj": "Zakup", "x": "?"},
        **extra,
    }


async def test_keeps_only_fields_filled_by_a_human_and_cleans_values(client):
    r = await client.post("/api/form-templates", json=_body())
    assert r.status_code == 201, r.text
    saved = r.json()
    fields = saved["form"]["sections"][0]["fields"]
    assert [f["key"] for f in fields] == ["klient", "kwota", "pilne", "rodzaj", "podsumowanie"]
    assert fields[-1]["source"] == "manual" and fields[-1]["step"] == ""
    assert fields[0]["options"] == []  # kreator w UI oczekuje pełnych pól
    assert saved["values"] == {"klient": "Atrapa Sp. z o.o.", "kwota": 120.5, "rodzaj": "Zakup"}


async def test_rejects_bad_value_duplicate_name_and_form_without_fields(client):
    assert (await client.post("/api/form-templates", json=_body())).status_code == 201
    again = await client.post("/api/form-templates", json=_body())
    assert again.status_code == 422 and "nazwie" in again.text
    bad = await client.post("/api/form-templates", json=_body(name="Inny", values={"kwota": "sto"}))
    assert bad.status_code == 422
    table_only = {"sections": [{"fields": [FORM["sections"][0]["fields"][4]]}]}
    empty = await client.post("/api/form-templates", json=_body(name="Pusty", form=table_only))
    assert empty.status_code == 422


async def test_fits_returns_only_templates_that_fill_something(client):
    await client.post("/api/form-templates", json=_body())
    await client.post(
        "/api/form-templates", json=_body(name="Pełniejszy", values={"klient": "B", "kwota": 1})
    )
    await client.post("/api/form-templates", json=_body(name="Bez danych", values={}))
    r = await client.get("/api/form-templates?fits=klient:text,kwota:number,rodzaj:choice")
    assert [(t["name"], t["matches"]) for t in r.json()["items"]] == [
        ("Zakup biurowy", 3),
        ("Pełniejszy", 2),
    ]
    other = await client.get("/api/form-templates?fits=klient:number")
    assert other.json()["total"] == 0


@pytest.fixture
async def people(client, container):
    async with container.db.sessionmaker() as s:
        for name in ("ola", "jan"):
            user = await identity.service.create_user(s, name, name, ["executor"])
            await sessions.set_password(s, user, PASSWORD)
        await s.commit()
    container.settings.auth_enabled = True
    headers = {}
    for name in ("ola", "jan"):
        r = await client.post(
            "/api/auth/login", json={"username": name, "password": PASSWORD, "bearer": True}
        )
        headers[name] = {"Authorization": f"Bearer {r.json()['token']}"}
    client.cookies.clear()
    return headers


async def test_private_is_hidden_and_public_is_read_only_for_others(client, people):
    ola, jan = people["ola"], people["jan"]
    made = (await client.post("/api/form-templates", json=_body(), headers=ola)).json()
    url = f"/api/form-templates/{made['id']}"
    assert (await client.get(url, headers=jan)).status_code == 404
    assert (await client.get("/api/form-templates", headers=jan)).json()["total"] == 0
    shared = await client.patch(f"{url}/meta", json={"visibility": "public"}, headers=ola)
    assert shared.status_code == 200, shared.text
    seen = await client.get(url, headers=jan)
    assert seen.status_code == 200 and seen.json()["can_edit"] is False
    assert (await client.put(url, json=_body(), headers=jan)).status_code == 403
    assert (await client.delete(url, headers=jan)).status_code == 403
    assert (await client.delete(url, headers=ola)).status_code == 204


async def test_folder_of_its_own_kind(client):
    folder = await client.post("/api/folders", json={"name": "Zakupy", "scope": "forms"})
    assert folder.status_code == 201, folder.text
    made = (await client.post("/api/form-templates", json=_body())).json()
    moved = await client.patch(
        f"/api/form-templates/{made['id']}/meta", json={"folder_id": folder.json()["id"]}
    )
    assert moved.json()["folder_id"] == folder.json()["id"]
