# SPDX-License-Identifier: LicenseRef-ABPM
from __future__ import annotations


async def test_defaults_have_two_builtin_main_languages(client):
    data = (await client.get("/api/translations")).json()
    assert [(x["code"], x["slot"], x["builtin"]) for x in data["languages"]] == [
        ("pl", 1, True),
        ("en", 2, True),
    ]
    assert data["overrides"] == {}


async def test_add_language_edit_text_and_reset(client):
    assert (
        await client.post("/api/translations/languages", json={"code": "de", "name": "Deutsch"})
    ).status_code == 201
    dup = await client.post("/api/translations/languages", json={"code": "DE", "name": "x"})
    assert dup.status_code == 409
    bad = await client.post("/api/translations/languages", json={"code": "d!", "name": "x"})
    assert bad.status_code == 422
    assert (
        await client.put("/api/translations/de/common.save", json={"value": "Speichern"})
    ).status_code == 204
    assert (
        await client.put("/api/translations/pl/common.save", json={"value": "Zachowaj"})
    ).status_code == 204
    over = (await client.get("/api/translations")).json()["overrides"]
    assert over == {"de": {"common.save": "Speichern"}, "pl": {"common.save": "Zachowaj"}}
    assert (await client.delete("/api/translations/pl/common.save")).status_code == 204
    assert "pl" not in (await client.get("/api/translations")).json()["overrides"]
    assert (
        await client.put("/api/translations/xx/common.save", json={"value": "a"})
    ).status_code == 404
    assert (await client.put("/api/translations/de/bad key", json={"value": "a"})).status_code in (
        404,
        422,
    )


async def test_main_languages_and_delete_rules(client):
    await client.post("/api/translations/languages", json={"code": "de", "name": "Deutsch"})
    await client.put("/api/translations/de/common.save", json={"value": "Speichern"})
    assert (
        await client.put("/api/translations/main", json={"first": "pl", "second": "pl"})
    ).status_code == 422
    r = await client.put("/api/translations/main", json={"first": "pl", "second": "de"})
    out = r.json()
    assert {x["code"]: x["slot"] for x in out["languages"]} == {"pl": 1, "de": 2, "en": None}
    assert (await client.delete("/api/translations/languages/pl")).status_code == 409  # wbudowany
    await client.put("/api/translations/fields/de?ref=agent:a1:name", json={"value": "Assistent"})
    # główny język dodany przez administratora też da się usunąć, miejsce zajmuje angielski
    assert (await client.delete("/api/translations/languages/de")).status_code == 204
    data = (await client.get("/api/translations")).json()
    assert [(x["code"], x["slot"]) for x in data["languages"]] == [("pl", 1), ("en", 2)]
    assert data["overrides"] == {}
    assert (await client.get("/api/translations/fields?ref=agent:a1:name")).json() == {}
    assert (await client.delete("/api/translations/languages/de")).status_code == 404


async def test_delete_language_in_both_main_slots(client):
    await client.post("/api/translations/languages", json={"code": "de", "name": "Deutsch"})
    await client.post("/api/translations/languages", json={"code": "it", "name": "Italiano"})
    await client.put("/api/translations/main", json={"first": "de", "second": "it"})
    assert (await client.delete("/api/translations/languages/de")).status_code == 204
    assert (await client.delete("/api/translations/languages/it")).status_code == 204
    data = (await client.get("/api/translations")).json()
    assert sorted((x["code"], x["slot"]) for x in data["languages"]) == [("en", 2), ("pl", 1)]


async def test_field_values_save_resolve_and_clear(client):
    await client.post("/api/translations/languages", json={"code": "de", "name": "Deutsch"})
    ref = "agent:a1:name"
    put = await client.put(f"/api/translations/fields/de?ref={ref}", json={"value": "Assistent"})
    assert put.status_code == 204
    await client.put("/api/translations/fields/en?ref=agent:a2:name", json={"value": "Other"})
    assert (await client.get(f"/api/translations/fields?ref={ref}")).json() == {"de": "Assistent"}
    got = await client.post(
        "/api/translations/fields/resolve",
        json={"refs": [ref, "agent:a2:name", "bad ref"], "locale": "de"},
    )
    assert got.json() == {ref: "Assistent"}
    await client.put(f"/api/translations/fields/de?ref={ref}", json={"value": "  "})
    assert (await client.get(f"/api/translations/fields?ref={ref}")).json() == {}
    bad = await client.put("/api/translations/fields/de?ref=bad ref", json={"value": "x"})
    assert bad.status_code == 422
    missing = await client.put("/api/translations/fields/xx?ref=agent:a1:name", json={"value": "x"})
    assert missing.status_code == 404


async def test_translate_uses_assist_and_names_language(client, monkeypatch):
    seen: dict[str, str] = {}

    async def fake(self, instruction, text, fmt, owner_id):
        seen.update(instruction=instruction, text=text, fmt=fmt)
        return "Hallo"

    monkeypatch.setattr("modules.runtime.manager.RunManager.assist_text", fake, raising=False)
    await client.post("/api/translations/languages", json={"code": "de", "name": "Deutsch"})
    r = await client.post(
        "/api/translations/fields/translate", json={"text": "Cześć", "locale": "de"}
    )
    assert r.status_code == 200, r.text
    assert r.json() == {"text": "Hallo"}
    assert "Deutsch" in seen["instruction"] and seen["text"] == "Cześć"


async def test_deleting_element_removes_its_field_values(client):
    made = await client.post("/api/skills", json={"name": "Do sprzątania", "instructions": "x"})
    assert made.status_code in (200, 201), made.text
    sid = made.json()["id"]
    ref = f"skill:{sid}:name"
    other = "skill:inny:name"
    await client.put(f"/api/translations/fields/en?ref={ref}", json={"value": "To clean"})
    await client.put(f"/api/translations/fields/en?ref={other}", json={"value": "Keep"})
    assert (await client.delete(f"/api/skills/{sid}")).status_code == 204
    assert (await client.get(f"/api/translations/fields?ref={ref}")).json() == {}
    assert (await client.get(f"/api/translations/fields?ref={other}")).json() == {"en": "Keep"}


async def test_deleting_object_removes_values_of_its_views(client):
    """Widok obiektu ginie kaskadą w bazie, więc jego tłumaczenia sprząta usunięcie obiektu."""
    fields = [{"label": "Nazwa", "type": "text", "required": True}]
    made = await client.post("/api/objects", json={"name": "Do sprzątania", "fields": fields})
    assert made.status_code == 201, made.text
    oid = made.json()["id"]
    view = await client.post(
        f"/api/objects/{oid}/views", json={"name": "Wszystkie", "columns": ["nazwa"]}
    )
    assert view.status_code == 201, view.text
    ref = f"objview:{view.json()['id']}:name"
    await client.put(f"/api/translations/fields/en?ref={ref}", json={"value": "All"})
    assert (await client.delete(f"/api/objects/{oid}")).status_code == 204
    assert (await client.get(f"/api/translations/fields?ref={ref}")).json() == {}
