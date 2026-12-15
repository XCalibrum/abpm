# SPDX-License-Identifier: LicenseRef-ABPM
from __future__ import annotations

from modules.identity import principal_for
from modules.identity.models import User

SPEC = {
    "name": "Klient",
    "description": "Karta klienta",
    "fields": [
        {"label": "Nazwa firmy", "type": "text", "required": True, "unique": True},
        {"label": "Obrót", "type": "number", "filterable": True},
        {"label": "Segment", "type": "choice", "options": ["A", "B"]},
    ],
}


async def _create(client, spec: dict | None = None) -> dict:
    r = await client.post("/api/objects", json=spec or SPEC)
    assert r.status_code == 201, r.text
    return r.json()


async def test_list_filters_by_folder(client):
    obj = await _create(client)
    other = await _create(client, {**SPEC, "name": "Zamówienie"})
    folder = await client.post("/api/folders", json={"scope": "objects", "name": "CRM"})
    assert folder.status_code == 201, folder.text
    fid = folder.json()["id"]
    r = await client.patch(f"/api/objects/{obj['id']}/meta", json={"folder_id": fid})
    assert r.status_code in (200, 204), r.text
    inside = (await client.get(f"/api/objects?folder_id={fid}")).json()
    root = (await client.get("/api/objects?folder_id=root")).json()
    assert [o["id"] for o in inside["items"]] == [obj["id"]] and inside["total"] == 1
    assert [o["id"] for o in root["items"]] == [other["id"]]


async def test_create_assigns_keys_and_version(client):
    obj = await _create(client)
    assert obj["key"] == "klient" and obj["version"] == 0 and obj["published_version"] is None
    live = (await client.get(f"/api/objects/{obj['id']}")).json()
    assert live["published_version"] == 1  # w testach zapis od razu publikuje (tests/fixtures.py)
    assert [f["key"] for f in obj["fields"]] == ["nazwa_firmy", "obrot", "segment"]
    listing = (await client.get("/api/objects")).json()
    assert listing["total"] == 1 and listing["items"][0]["field_count"] == 3
    assert "fields" not in listing["items"][0]


async def test_name_must_be_unique_and_field_keys_unique(client):
    await _create(client)
    dup = await client.post("/api/objects", json=SPEC)
    assert dup.status_code == 409 and dup.json()["error"]["code"] == "objects.exists"
    twice = {"name": "Dwa", "fields": [{"label": "Pole"}, {"label": "Pole"}]}
    obj = await _create(client, twice)
    assert [f["key"] for f in obj["fields"]] == ["pole", "pole_2"]
    clash = {"name": "Trzy", "fields": [{"key": "a", "label": "A"}, {"key": "a", "label": "B"}]}
    assert (await client.post("/api/objects", json=clash)).status_code == 422


async def test_explicit_api_name_on_create_is_kept_and_can_be_changed_later(client):
    obj = await _create(
        client,
        {"name": "Klient", "key": "customer", "fields": [{"key": "firma", "label": "Nazwa firmy"}]},
    )
    assert obj["key"] == "customer" and obj["fields"][0]["key"] == "firma"
    taken = await client.post("/api/objects", json={"name": "Inny", "key": "customer"})
    assert taken.status_code == 422
    same = await client.put(f"/api/objects/{obj['id']}", json={"name": "Klient", "key": "customer"})
    assert same.status_code == 200
    changed = await client.put(
        f"/api/objects/{obj['id']}", json={"name": "Klient", "key": "client"}
    )
    assert changed.status_code == 200 and changed.json()["key"] == "client"
    other = await _create(client, {"name": "Inny", "key": "other"})
    clash = await client.put(f"/api/objects/{other['id']}", json={"name": "Inny", "key": "client"})
    assert clash.status_code == 422
    assert clash.json()["error"]["issues"][0]["code"] == "objects.key_taken"
    assert clash.json()["error"]["issues"][0]["path"] == "key"
    # pusty klucz przy zapisie = bez zmiany
    kept = await client.put(f"/api/objects/{obj['id']}", json={"name": "Klient"})
    assert kept.json()["key"] == "client"


async def test_old_api_name_still_finds_object(client, container):
    from modules import objects

    obj = await _create(client, {"name": "Klient", "key": "customer"})
    await client.put(f"/api/objects/{obj['id']}", json={"name": "Klient", "key": "client"})
    await client.put(f"/api/objects/{obj['id']}", json={"name": "Klient", "key": "customer"})
    async with container.db.sessionmaker() as s:
        ids = await objects.ids_by_key(s)
        row = await objects.get(s, obj["id"])
        # powrót do dawnego klucza nie dubluje go w historii
        assert row.key_history == ["client"]
    assert ids["customer"] == obj["id"] and ids["client"] == obj["id"]


async def test_choice_field_needs_options(client):
    bad = {"name": "Zly", "fields": [{"label": "Wybór", "type": "choice"}]}
    assert (await client.post("/api/objects", json=bad)).status_code == 422
    bad = {"name": "Zly", "fields": [{"label": "Tekst", "options": ["a"]}]}
    assert (await client.post("/api/objects", json=bad)).status_code == 422
    bad = {"name": "Zly", "fields": [{"label": "Tak", "type": "boolean", "unique": True}]}
    assert (await client.post("/api/objects", json=bad)).status_code == 422


async def test_update_adds_field_and_bumps_version(client):
    obj = await _create(client)
    spec = {**SPEC, "fields": [*obj["fields"], {"label": "Miasto"}]}
    r = await client.put(f"/api/objects/{obj['id']}", json=spec)
    assert r.status_code == 200, r.text
    assert r.json()["version"] == 1 and r.json()["fields"][-1]["key"] == "miasto"
    assert (await client.get(f"/api/objects/{obj['id']}")).json()["published_version"] == 2
    versions = (await client.get(f"/api/objects/{obj['id']}/versions")).json()["items"]
    assert [v["version"] for v in versions] == [2, 1]
    # sama zmiana opisu nie tworzy wersji
    same = await client.put(f"/api/objects/{obj['id']}", json={**spec, "description": "Inny opis"})
    assert same.json()["has_unpublished_changes"] is False or same.json()["version"] == 1


async def test_incompatible_type_change_is_rejected_compatible_allowed(client):
    obj = await _create(client)
    fields = [dict(f) for f in obj["fields"]]
    fields[1]["type"] = "date"
    r = await client.put(f"/api/objects/{obj['id']}", json={**SPEC, "fields": fields})
    assert r.status_code == 422
    assert r.json()["error"]["issues"][0]["code"] == "objects.type_change"
    fields[1]["type"] = "text"
    ok = await client.put(f"/api/objects/{obj['id']}", json={**SPEC, "fields": fields})
    assert ok.status_code == 200 and ok.json()["version"] == 1


async def test_removed_field_is_hidden_and_key_stays_reserved(client):
    obj = await _create(client)
    fields = [f for f in obj["fields"] if f["key"] != "obrot"]
    r = await client.put(f"/api/objects/{obj['id']}", json={**SPEC, "fields": fields})
    assert [f["key"] for f in r.json()["fields"]] == ["nazwa_firmy", "segment"]
    # klucz usuniętego pola nie wraca dla innego pola
    again = [*fields, {"key": "obrot", "label": "Inny"}]
    bad = await client.put(f"/api/objects/{obj['id']}", json={**SPEC, "fields": again})
    assert bad.status_code == 422
    assert bad.json()["error"]["issues"][0]["code"] == "objects.key_reserved"
    versions = (await client.get(f"/api/objects/{obj['id']}/versions")).json()["items"]
    assert any(f.get("hidden") for f in versions[0]["fields"])


async def test_delete_and_audit(client):
    obj = await _create(client)
    assert (await client.delete(f"/api/objects/{obj['id']}")).status_code == 204
    assert (await client.get(f"/api/objects/{obj['id']}")).status_code == 404
    actions = [e["action"] for e in (await client.get("/api/audit")).json()["items"]]
    assert "object.create" in actions and "object.delete" in actions


async def test_executor_gets_403(client, container):
    created = await client.post("/api/users", json={"username": "ola", "roles": ["executor"]})
    async with container.db.sessionmaker() as s:
        user = await s.get(User, created.json()["id"])
        assert user is not None
        client._transport.app.state.identity_stub_principal = await principal_for(s, user)
    for method, path in (("get", "/api/objects"), ("post", "/api/objects")):
        r = await getattr(client, method)(path, **({"json": SPEC} if method == "post" else {}))
        assert r.status_code == 403, (method, r.text)


async def test_options_get_keys_from_labels_and_legacy_strings_still_load(client, container):
    spec = {
        "name": "Zgłoszenie",
        "fields": [
            {
                "label": "Priorytet",
                "type": "choice",
                "options": [
                    {"label": "Bardzo wysoki"},
                    {"label": "Bardzo  wysoki!"},
                    {"label": "Niski", "key": "low"},
                ],
            },
        ],
    }
    bad = await client.post("/api/objects", json=spec)
    assert (
        bad.status_code == 201
    )  # klucze różne (bardzo_wysoki, bardzo_wysoki_2), więc to nie jest powtórzenie
    opts = bad.json()["fields"][0]["options"]
    assert [(o["key"], o["label"]) for o in opts] == [
        ("bardzo_wysoki", "Bardzo wysoki"),
        ("bardzo_wysoki_2", "Bardzo  wysoki!"),
        ("low", "Niski"),
    ]
    dup = {
        "name": "Powtórzone",
        "fields": [{"label": "X", "type": "choice", "options": [{"label": "A"}, {"label": "A"}]}],
    }
    assert (await client.post("/api/objects", json=dup)).status_code == 422
    legacy = await client.post(
        "/api/objects",
        json={
            "name": "Stary",
            "fields": [{"label": "Segment", "type": "choice", "options": ["A", "B"]}],
        },
    )
    assert [(o["key"], o["label"]) for o in legacy.json()["fields"][0]["options"]] == [
        ("A", "A"),
        ("B", "B"),
    ]
    # definicja zapisana dawno temu w bazie (napisy zamiast opcji) wraca z API jako opcje z kluczami,
    # inaczej formularz nowego rekordu pada (slugify na undefined)
    from modules.objects.models import ObjectDef

    async with container.db.sessionmaker() as s:
        row = await s.get(ObjectDef, legacy.json()["id"])
        raw = [{**f, "options": ["A", "B"]} for f in row.fields]
        row.fields, row.published_fields = raw, raw
        await s.commit()
    for path in ("", "?live=true"):
        got = (await client.get(f"/api/objects/{legacy.json()['id']}{path}")).json()
        assert [o["key"] for o in got["fields"][0]["options"]] == ["A", "B"], path
    # wartość rekordu to klucz, ale przyjmujemy też etykietę
    oid = opts and bad.json()["id"]
    ok = await client.post(f"/api/objects/{oid}/records", json={"data": {"priorytet": "Niski"}})
    assert ok.status_code == 201 and ok.json()["data"]["priorytet"] == "low"


async def test_list_search_by_name_or_key(client):
    await _create(client)
    await _create(client, {**SPEC, "name": "Zamówienie"})
    found = (await client.get("/api/objects?q=zam")).json()
    assert [o["name"] for o in found["items"]] == ["Zamówienie"] and found["total"] == 1


async def test_sections_layout_saved_and_kept_when_omitted(client):
    obj = await _create(client)
    layout = [{"title": "Dane", "columns": 3}, {"title": "Pusta", "columns": 1}]
    fields = [{**f, "section": "Dane"} for f in obj["fields"]]
    r = await client.put(
        f"/api/objects/{obj['id']}", json={**SPEC, "fields": fields, "sections": layout}
    )
    assert r.status_code == 200, r.text
    # ułożenie elementów ma wartości domyślne, a zapisane przechodzi bez zmian
    saved = [{**s, "halign": "left", "valign": "top", "images": []} for s in layout]
    assert r.json()["sections"] == saved
    r = await client.put(f"/api/objects/{obj['id']}", json={**SPEC, "fields": fields})
    assert r.json()["sections"] == saved
    aligned = [
        {"title": "Dane", "columns": 2, "halign": "center", "valign": "bottom", "images": []}
    ]
    r = await client.put(
        f"/api/objects/{obj['id']}", json={**SPEC, "fields": fields, "sections": aligned}
    )
    assert r.json()["sections"] == aligned
    bad = await client.put(
        f"/api/objects/{obj['id']}", json={**SPEC, "sections": [{"title": "X", "columns": 5}]}
    )
    assert bad.status_code == 422


async def test_section_images_are_saved_and_limited(client):
    obj = (await client.post("/api/objects", json=SPEC)).json()
    img = {
        "image_id": "i1",
        "crop": {"x": 0.25, "y": 0.25, "w": 0.5, "h": 0.5},
        "width": 80,
        "alt": "Logo",
    }
    sections = [{"title": "Dane", "columns": 1, "images": [img]}]
    r = await client.put(f"/api/objects/{obj['id']}", json={**SPEC, "sections": sections})
    assert r.status_code == 200, r.text
    assert r.json()["sections"][0]["images"] == [img]
    many = [{"title": "Dane", "images": [{"image_id": "i1"}] * 6}]
    assert (
        await client.put(f"/api/objects/{obj['id']}", json={**SPEC, "sections": many})
    ).status_code == 422
