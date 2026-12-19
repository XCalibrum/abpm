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
    assert (await client.delete("/api/translations/languages/de")).status_code == 409  # główny
    assert (await client.delete("/api/translations/languages/pl")).status_code == 409  # wbudowany
    await client.put("/api/translations/main", json={"first": "pl", "second": "en"})
    assert (await client.delete("/api/translations/languages/de")).status_code == 204
    data = (await client.get("/api/translations")).json()
    assert [x["code"] for x in data["languages"]] == ["pl", "en"] and data["overrides"] == {}
