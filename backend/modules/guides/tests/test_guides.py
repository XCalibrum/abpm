# SPDX-License-Identifier: LicenseRef-ABPM
from __future__ import annotations

import pytest

from modules import identity
from modules.identity import sessions

PASSWORD = "Atrapa-Testowa#7x9-test"


async def _agent(client, name="Pomocnik") -> dict:
    r = await client.post(
        "/api/agents", json={"name": name, "description": "x", "runtime": "claude-cli"}
    )
    assert r.status_code == 201, r.text
    return r.json()


def _steps(agent_id: str, item_id: str) -> list[dict]:
    return [
        {"kind": "create", "title": "Utwórz agenta", "text": "Dodaj agenta", "menu": "agents"},
        {"kind": "verify", "title": "Sprawdź agenta", "menu": "agents", "item_id": item_id},
        {"kind": "talk", "title": "Zapytaj", "agent_id": agent_id, "prompt": "Opisz [temat]"},
    ]


async def test_create_and_read_guide_with_fresh_names(client):
    agent = await _agent(client)
    r = await client.post(
        "/api/guides", json={"name": "Start", "steps": _steps(agent["id"], agent["id"])}
    )
    assert r.status_code == 201, r.text
    got = (await client.get(f"/api/guides/{r.json()['id']}")).json()
    kinds = [s["kind"] for s in got["steps"]]
    assert kinds == ["create", "verify", "talk"]
    assert (
        got["steps"][1]["item_name"] == "Pomocnik" and got["steps"][2]["agent_name"] == "Pomocnik"
    )
    assert all(s["id"] for s in got["steps"])
    listed = (await client.get("/api/guides")).json()
    assert listed["total"] == 1 and listed["items"][0]["status"] == "todo"


async def test_rejects_bad_steps_and_duplicate_name(client):
    bad = await client.post(
        "/api/guides",
        json={
            "name": "Zły",
            "steps": [
                {"kind": "create", "title": "a", "menu": "nie-ma"},
                {"kind": "verify", "title": "b", "menu": "agents"},
                {"kind": "talk", "title": "c", "agent_id": "x"},
            ],
        },
    )
    assert bad.status_code == 422
    paths = {i["path"] for i in bad.json()["error"]["issues"]}
    assert {"steps.0.menu", "steps.1.item_id", "steps.2.agent_id"} <= paths
    assert (await client.post("/api/guides", json={"name": "Jeden"})).status_code == 201
    assert (await client.post("/api/guides", json={"name": "Jeden"})).status_code == 422


async def test_progress_is_detected_and_can_be_marked_and_reset(client):
    agent = await _agent(client)
    made = (
        await client.post(
            "/api/guides", json={"name": "Start", "steps": _steps(agent["id"], agent["id"])}
        )
    ).json()
    url = f"/api/guides/{made['id']}"
    assert (await client.get(f"{url}/progress")).json()["status"] == "todo"
    first = (await client.post(f"{url}/start")).json()
    assert first["status"] == "active" and first["done"] == []
    # utworzenie agenta po rozpoczęciu zalicza krok „Utwórz”
    await _agent(client, "Nowy")
    state = (await client.get(f"{url}/progress")).json()
    assert state["done"] == [made["steps"][0]["id"]]
    # edycja wskazanego agenta zalicza „Zweryfikuj”
    spec = {**agent["spec"], "rules": [{"kind": "focus", "text": "Kryteria"}]}
    put = await client.put(f"/api/agents/{agent['id']}", json=spec)
    assert put.status_code == 200, put.text
    state = (await client.get(f"{url}/progress")).json()
    assert made["steps"][1]["id"] in state["done"]
    # ręczne oznaczenie ostatniego kroku kończy przewodnik
    for step in made["steps"]:
        state = (await client.post(f"{url}/steps/{step['id']}/done")).json()
    assert state["status"] == "done" and len(state["done"]) == 3
    assert (await client.get("/api/guides")).json()["items"][0]["status"] == "done"
    reset = (await client.post(f"{url}/reset")).json()
    assert reset["status"] == "todo" and reset["done"] == []
    assert (await client.post(f"{url}/steps/obcy/done")).status_code == 404


async def test_export_and_import_resolve_items_by_name(client):
    agent = await _agent(client)
    made = (
        await client.post(
            "/api/guides", json={"name": "Start", "steps": _steps(agent["id"], agent["id"])}
        )
    ).json()
    file = (await client.get(f"/api/guides/{made['id']}/export")).json()
    assert file["format"] == "abpm.guide/1"
    assert file["steps"][1]["item_name"] == "Pomocnik" and "item_id" not in file["steps"][1]
    again = await client.post("/api/guides/import", json={"file": file})
    assert again.status_code == 201, again.text
    body = again.json()
    assert body["guide"]["name"] == "Start (2)" and body["unresolved"] == []
    assert body["guide"]["steps"][2]["agent_id"] == agent["id"]
    file["steps"][2]["agent_name"] = "Nieznany"
    odd = (await client.post("/api/guides/import", json={"file": file})).json()
    assert odd["unresolved"] == ["Zapytaj"]
    assert (
        await client.post("/api/guides/import", json={"file": {"format": "x"}})
    ).status_code == 422


async def test_targets_browse_search_and_folders(client):
    await _agent(client, "Alfa")
    await _agent(client, "Beta")
    r = (await client.get("/api/guides/targets/agents")).json()
    assert [i["name"] for i in r["items"]] == ["Alfa", "Beta"] and r["total"] == 2
    found = (await client.get("/api/guides/targets/agents?q=bet")).json()
    assert [i["name"] for i in found["items"]] == ["Beta"]
    assert (await client.get("/api/guides/targets/nie-ma")).status_code == 404
    menus = (await client.get("/api/guides/menus")).json()["items"]
    assert {"agents", "processes", "forms"} <= {m["key"] for m in menus}


async def test_folder_scope_and_delete(client):
    folder = await client.post("/api/folders", json={"name": "Wdrożenie", "scope": "guides"})
    assert folder.status_code == 201, folder.text
    made = (await client.post("/api/guides", json={"name": "Start"})).json()
    moved = await client.patch(
        f"/api/guides/{made['id']}/meta", json={"folder_id": folder.json()["id"]}
    )
    assert moved.status_code == 200 and moved.json()["folder_id"] == folder.json()["id"]
    assert (await client.delete(f"/api/guides/{made['id']}")).status_code == 204
    assert (await client.get(f"/api/guides/{made['id']}")).status_code == 404


@pytest.fixture
async def people(client, container):
    async with container.db.sessionmaker() as s:
        for name, roles in (("ola", ["process_author"]), ("jan", ["executor"])):
            user = await identity.service.create_user(s, name, name, roles)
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


async def test_only_authors_edit_but_everyone_follows_public_guides(client, people):
    ola, jan = people["ola"], people["jan"]
    made = await client.post("/api/guides", json={"name": "Start", "steps": []}, headers=ola)
    assert made.status_code == 201, made.text
    gid = made.json()["id"]
    assert (await client.get(f"/api/guides/{gid}", headers=jan)).status_code == 404
    assert (await client.post("/api/guides", json={"name": "X"}, headers=jan)).status_code == 403
    assert (await client.get("/api/guides/menus", headers=jan)).status_code == 403
    await client.patch(f"/api/guides/{gid}/meta", json={"visibility": "public"}, headers=ola)
    seen = await client.get(f"/api/guides/{gid}", headers=jan)
    assert seen.status_code == 200 and seen.json()["can_edit"] is False
    assert (
        await client.put(f"/api/guides/{gid}", json={"name": "Z"}, headers=jan)
    ).status_code == 403
    assert (await client.post(f"/api/guides/{gid}/start", headers=jan)).status_code == 200
    assert (await client.get(f"/api/guides/{gid}/export", headers=jan)).status_code == 200


async def test_shared_progress_is_common_and_otherwise_separate(client, people):
    ola, jan = people["ola"], people["jan"]
    steps = [{"kind": "talk", "title": "Zapytaj", "agent_id": "x"}]
    gid = (
        await client.post(
            "/api/guides?lenient=true", json={"name": "Wspólny", "steps": steps}, headers=ola
        )
    ).json()["id"]
    await client.patch(f"/api/guides/{gid}/meta", json={"visibility": "public"}, headers=ola)
    sid = (await client.get(f"/api/guides/{gid}", headers=ola)).json()["steps"][0]["id"]
    url = f"/api/guides/{gid}"
    # osobny stan: start Oli nie zmienia stanu Jana
    await client.post(f"{url}/start", headers=ola)
    assert (await client.get(f"{url}/progress", headers=jan)).json()["status"] == "todo"
    # wspólny stan: zmiana ustawienia zeruje postęp, potem odhaczenie widzą wszyscy
    spec = {"name": "Wspólny", "visibility": "public", "steps": steps, "shared_progress": True}
    put = await client.put(
        f"{url}?lenient=true", json={**spec, "steps": [{**steps[0], "id": sid}]}, headers=ola
    )
    assert put.status_code == 200, put.text
    assert put.json()["shared_progress"] is True
    assert (await client.get(f"{url}/progress", headers=ola)).json()["status"] == "todo"
    assert (await client.post(f"{url}/steps/{sid}/done", headers=jan)).status_code == 200
    seen = (await client.get(f"{url}/progress", headers=ola)).json()
    assert seen["status"] == "done" and seen["done"] == [sid]
    listed = (await client.get("/api/guides", headers=ola)).json()["items"][0]
    assert listed["status"] == "done"


async def _object_with_record(client) -> tuple[str, str]:
    spec = {
        "name": "Klient",
        "fields": [{"label": "Nazwa firmy", "type": "text", "required": True}],
    }
    oid = (await client.post("/api/objects", json=spec)).json()["id"]
    await client.post(f"/api/objects/{oid}/publish", json={})
    rec = await client.post(
        f"/api/objects/{oid}/records", json={"data": {"nazwa_firmy": "Atrapa SA"}}
    )
    assert rec.status_code == 201, rec.text
    return oid, rec.json()["id"]


async def test_steps_can_target_an_object_record(client):
    oid, rid = await _object_with_record(client)
    found = (await client.get(f"/api/guides/targets/objects/{oid}/records?q=atrapa")).json()
    assert [i["name"] for i in found["items"]] == ["Atrapa SA"]
    assert (await client.get(f"/api/guides/targets/objects/{oid}/records?q=nie-ma")).json()[
        "total"
    ] == 0
    steps = [
        {
            "kind": "create",
            "title": "Dodaj klienta",
            "menu": "objects",
            "on_record": True,
            "item_id": oid,
        },
        {
            "kind": "verify",
            "title": "Sprawdź klienta",
            "menu": "objects",
            "on_record": True,
            "item_id": oid,
            "record_id": rid,
        },
    ]
    made = await client.post("/api/guides", json={"name": "Rekordy", "steps": steps})
    assert made.status_code == 201, made.text
    got = made.json()["steps"]
    assert got[0]["route"] == f"/config/objects/{oid}/data"
    assert (
        got[1]["route"] == f"/config/objects/{oid}/data/{rid}"
        and got[1]["record_name"] == "Atrapa SA"
    )
    bad = await client.post(
        "/api/guides",
        json={
            "name": "Zły",
            "steps": [{**steps[1], "record_id": None}, {**steps[0], "menu": "agents"}],
        },
    )
    assert bad.status_code == 422
    paths = {i["path"] for i in bad.json()["error"]["issues"]}
    assert {"steps.0.record_id", "steps.1.on_record"} <= paths
    gid = made.json()["id"]
    await client.post(f"/api/guides/{gid}/start")
    # nowy rekord po rozpoczęciu zalicza „Utwórz”, zmiana wskazanego rekordu zalicza „Zweryfikuj”
    await client.post(f"/api/objects/{oid}/records", json={"data": {"nazwa_firmy": "Druga SA"}})
    state = (await client.get(f"/api/guides/{gid}/progress")).json()
    assert state["done"] == [got[0]["id"]]
    upd = await client.put(
        f"/api/objects/{oid}/records/{rid}", json={"data": {"nazwa_firmy": "Atrapa SA 2"}}
    )
    assert upd.status_code == 200, upd.text
    state = (await client.get(f"/api/guides/{gid}/progress")).json()
    assert state["status"] == "done"
    exported = (await client.get(f"/api/guides/{gid}/export")).json()
    assert exported["steps"][1]["on_record"] is True and exported["steps"][1]["record_name"]
    imported = (await client.post("/api/guides/import", json={"file": exported})).json()
    assert imported["unresolved"] == ["Sprawdź klienta"]


async def test_lenient_save_keeps_gaps_and_unmarked_step_stays_unmarked(client):
    steps = [
        {"kind": "create", "title": "", "menu": "agents"},
        {"kind": "verify", "title": "Sprawdź", "menu": "agents"},
    ]
    assert (
        await client.post("/api/guides", json={"name": "Z lukami", "steps": steps})
    ).status_code == 422
    made = await client.post("/api/guides?lenient=true", json={"name": "Z lukami", "steps": steps})
    assert made.status_code == 201, made.text
    gid = made.json()["id"]
    assert made.json()["steps"][1]["missing"] is True
    again = await client.put(
        f"/api/guides/{gid}?lenient=true", json={"name": "Z lukami", "steps": steps}
    )
    assert again.status_code == 200
    assert (
        await client.put(f"/api/guides/{gid}", json={"name": "Z lukami", "steps": steps})
    ).status_code == 422
    assert (
        await client.post("/api/guides?lenient=true", json={"name": "", "steps": []})
    ).status_code == 422
    sid = again.json()["steps"][0]["id"]
    resp = await client.post(f"/api/guides/{gid}/steps/{sid}/done")
    assert resp.status_code == 200, resp.text
    on = resp.json()
    assert on["done"] == [sid]
    off = (await client.delete(f"/api/guides/{gid}/steps/{sid}/done")).json()
    assert off["done"] == []
    # nowy agent po rozpoczęciu zaliczyłby krok „Utwórz”, ale odznaczony zostaje odznaczony
    await _agent(client, "Nowy")
    assert (await client.get(f"/api/guides/{gid}/progress")).json()["done"] == []
    assert (await client.post(f"/api/guides/{gid}/steps/{sid}/done")).json()["done"] == [sid]


async def test_verify_step_remembers_show_comments_through_export_and_import(client):
    agent = await _agent(client)
    steps = _steps(agent["id"], agent["id"])
    steps[1]["show_comments"] = True
    steps[0]["show_comments"] = True  # tylko Zweryfikuj ma tę opcję
    made = (
        await client.post("/api/guides", json={"name": "Z komentarzami", "steps": steps})
    ).json()
    assert made["steps"][1]["show_comments"] is True
    assert "show_comments" not in made["steps"][0]
    file = (await client.get(f"/api/guides/{made['id']}/export")).json()
    assert file["steps"][1]["show_comments"] is True
    again = (await client.post("/api/guides/import", json={"file": file})).json()
    assert again["guide"]["steps"][1]["show_comments"] is True


async def test_present_step_points_at_screen_item_or_nothing(client):
    agent = await _agent(client)
    steps = [
        {
            "kind": "present",
            "title": "Ustawienia poczty",
            "text": "<p>Tu ustawisz SMTP.</p>",
            "route": "/settings",
        },
        {
            "kind": "present",
            "title": "Agent",
            "text": "Tak wygląda agent.",
            "menu": "agents",
            "item_id": agent["id"],
        },
        {"kind": "present", "title": "Lista agentów", "text": "Tu są agenci.", "menu": "agents"},
        {"kind": "present", "title": "Sam dymek", "text": "Bez ekranu."},
    ]
    made = await client.post("/api/guides", json={"name": "Pokaz", "steps": steps})
    assert made.status_code == 201, made.text
    got = (await client.get(f"/api/guides/{made.json()['id']}")).json()["steps"]
    assert got[0]["route"] == "/settings"
    # wskazany element: krok prowadzi na listę, a UI podświetla na niej element
    assert got[1]["route"] == "/agents" and got[1]["item_id"] == agent["id"]
    assert got[1]["item_name"] == "Pomocnik"
    assert got[2]["route"] == "/agents" and not got[3].get("route")

    bad = await client.post(
        "/api/guides",
        json={
            "name": "Zły",
            "steps": [{"kind": "present", "title": "x", "text": "t", "route": "//evil.example"}],
        },
    )
    assert bad.status_code == 422
    empty = await client.post(
        "/api/guides",
        json={"name": "Pusty", "steps": [{"kind": "present", "title": "x", "text": ""}]},
    )
    assert empty.status_code == 422

    file = (await client.get(f"/api/guides/{made.json()['id']}/export")).json()
    assert [s["kind"] for s in file["steps"]] == ["present"] * 4
    assert file["steps"][1]["item_name"] == "Pomocnik" and file["steps"][0]["route"] == "/settings"
    again = await client.post("/api/guides/import", json={"file": {**file, "name": "Pokaz 2"}})
    assert again.status_code == 201, again.text
    assert again.json()["unresolved"] == []

    progress = await client.post(f"/api/guides/{made.json()['id']}/start")
    assert progress.status_code in (200, 201)
    synced = (await client.get(f"/api/guides/{made.json()['id']}/progress")).json()
    assert synced["done"] == []  # prezentacja nie zaznacza się sama


class _Speaker:
    """Udawany dodatek z odsłuchem: pamięta, co i w jakim języku miał przeczytać."""

    def __init__(self) -> None:
        self.said: list[tuple[str, str]] = []
        self.up = True

    def read_aloud(self) -> _Speaker:
        return self

    async def available(self, _language: str) -> bool:
        return self.up

    async def say(self, text: str, language: str) -> bytes:
        self.said.append((text, language))
        return b"RIFF-udawane"


def _listen_guide(name: str = "Odsłuch") -> dict:
    step = {
        "kind": "present",
        "title": "Ustawienia poczty",
        "text": "<p>Tu ustawisz <b>SMTP</b>&nbsp;i port.</p><ul><li>Zapisz</li></ul>",
        "route": "/settings",
        "listen": True,
    }
    return {"name": name, "steps": [step]}


async def test_listen_reads_only_the_saved_step(client, monkeypatch):
    speaker = _Speaker()
    monkeypatch.setattr("modules.guides.service.READ_ALOUD", [speaker])
    assert (await client.get("/api/guides/listen")).json() == {"installed": True}
    made = (await client.post("/api/guides", json=_listen_guide())).json()
    assert made["steps"][0]["listen"] is True
    url = f"/api/guides/{made['id']}/steps/{made['steps'][0]['id']}/listen"
    assert (await client.get(url)).json() == {"available": True}
    got = await client.post(url)
    assert got.status_code == 200, got.text
    text = "Ustawienia poczty.\nTu ustawisz SMTP\xa0i port.\nZapisz"
    assert speaker.said == [(text, "pl")]
    speaker.up = False  # serwer mowy nie odpowiada: ikony nie ma
    assert (await client.get(url)).json() == {"available": False}


async def test_without_speech_addon_import_skips_listen(client, monkeypatch):
    speaker = _Speaker()
    monkeypatch.setattr("modules.guides.service.READ_ALOUD", [speaker])
    made = (await client.post("/api/guides", json=_listen_guide())).json()
    file = (await client.get(f"/api/guides/{made['id']}/export")).json()
    assert file["steps"][0]["listen"] is True

    kept = (await client.post("/api/guides/import", json={"file": file})).json()
    assert kept["listen_skipped"] == [] and kept["guide"]["steps"][0]["listen"] is True

    monkeypatch.setattr("modules.guides.service.READ_ALOUD", [])
    assert (await client.get("/api/guides/listen")).json() == {"installed": False}
    plain = (await client.post("/api/guides/import", json={"file": file})).json()
    assert plain["listen_skipped"] == ["Ustawienia poczty"]
    assert "listen" not in plain["guide"]["steps"][0]
    step = made["steps"][0]["id"]
    url = f"/api/guides/{made['id']}/steps/{step}/listen"
    assert (await client.get(url)).json() == {"available": False}
    assert (await client.post(url)).status_code == 409

    sent = await client.post("/api/transfer/guide/import", json={**file, "format": "abpm.guide/1"})
    assert sent.status_code in (200, 201), sent.text
    assert "Odsłuch w krokach: Ustawienia poczty" in sent.json()["note"]
