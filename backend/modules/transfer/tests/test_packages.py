# SPDX-License-Identifier: LicenseRef-ABPM
from __future__ import annotations

from sqlalchemy.exc import OperationalError

from modules.transfer import service


async def _make_chain(client):
    know = (
        await client.post(
            "/api/knowledge", json={"kind": "text", "title": "Regulamin", "value": "x"}
        )
    ).json()
    skill = (
        await client.post(
            "/api/skills", json={"name": "Analiza", "instructions": "x", "knowledge": [know["id"]]}
        )
    ).json()
    agent = (
        await client.post(
            "/api/agents", json={"name": "Analityk", "role": "R", "skills": [skill["id"]]}
        )
    ).json()
    return know, skill, agent


async def test_package_collects_dependencies_and_can_be_downloaded_again(client):
    _know, _skill, agent = await _make_chain(client)

    found = await client.post(
        "/api/transfer/resolve", json={"items": [{"kind": "agent", "id": agent["id"]}]}
    )
    assert found.status_code == 200, found.text
    kinds = [(i["kind"], i["name"], i["dependency"]) for i in found.json()["items"]]
    assert kinds == [
        ("knowledge", "Regulamin", True),
        ("skill", "Analiza", True),
        ("agent", "Analityk", False),
    ]

    alone = await client.post(
        "/api/transfer/resolve",
        json={"items": [{"kind": "agent", "id": agent["id"]}], "with_dependencies": False},
    )
    assert [i["name"] for i in alone.json()["items"]] == ["Analityk"]

    made = await client.post(
        "/api/transfer/packages",
        json={"name": "Zestaw analityka", "items": [{"kind": "agent", "id": agent["id"]}]},
    )
    assert made.status_code == 201, made.text
    pid = made.json()["id"]
    assert len(made.json()["items"]) == 3
    assert [p["id"] for p in (await client.get("/api/transfer/packages")).json()["items"]] == [pid]

    first = await client.get(f"/api/transfer/packages/{pid}/download")
    second = await client.get(f"/api/transfer/packages/{pid}/download")
    assert first.status_code == 200 and first.json() == second.json()
    assert first.json()["format"] == "abpm.package/1"
    assert "attachment" in first.headers["content-disposition"]

    assert (await client.delete(f"/api/transfer/packages/{pid}")).status_code == 204
    assert (await client.get(f"/api/transfer/packages/{pid}")).status_code == 404


async def test_import_package_keeps_references_and_reports_each_item(client):
    know, skill, agent = await _make_chain(client)
    pid = (
        await client.post(
            "/api/transfer/packages",
            json={"name": "Zestaw", "items": [{"kind": "agent", "id": agent["id"]}]},
        )
    ).json()["id"]
    package = (await client.get(f"/api/transfer/packages/{pid}/download")).json()

    # wszystko już jest: nic się nie tworzy i nic nie jest nadpisywane
    again = await client.post("/api/transfer/packages/import", json=package)
    assert again.status_code == 201, again.text
    assert {r["status"] for r in again.json()["results"]} == {"skipped"}

    # „druga instalacja”: usuwamy elementy i importujemy paczkę, odwołania mają trafić w nowe elementy
    for path, item in (("agents", agent), ("skills", skill), ("knowledge", know)):
        assert (await client.delete(f"/api/{path}/{item['id']}")).status_code in (200, 204)
    preview = await client.post("/api/transfer/packages/inspect", json=package)
    assert [i["status"] for i in preview.json()["items"]] == ["new", "new", "new"]
    assert preview.json()["missing"] == []

    done = await client.post("/api/transfer/packages/import", json=package)
    assert done.status_code == 201, done.text
    assert [(r["kind"], r["status"]) for r in done.json()["results"]] == [
        ("knowledge", "created"),
        ("skill", "created"),
        ("agent", "created"),
    ]
    agents = (await client.get("/api/agents")).json()["items"]
    new_agent = next(a for a in agents if a["name"] == "Analityk")
    skills = (await client.get("/api/skills")).json()["items"]
    new_skill = next(s for s in skills if s["name"] == "Analiza")
    detail = (await client.get(f"/api/agents/{new_agent['id']}")).json()
    assert detail["spec"]["skills"] == [new_skill["id"]]


async def test_failed_item_does_not_stop_the_rest(client):
    know, skill, agent = await _make_chain(client)
    pid = (
        await client.post(
            "/api/transfer/packages",
            json={"name": "Zestaw", "items": [{"kind": "agent", "id": agent["id"]}]},
        )
    ).json()["id"]
    package = (await client.get(f"/api/transfer/packages/{pid}/download")).json()
    for path, item in (("agents", agent), ("skills", skill), ("knowledge", know)):
        assert (await client.delete(f"/api/{path}/{item['id']}")).status_code in (200, 204)
    # zepsuta definicja skilla: agent nie ma do czego się odwołać
    for entry in package["items"]:
        if entry["kind"] == "skill":
            entry["file"]["name"] = ""
    done = (await client.post("/api/transfer/packages/import", json=package)).json()["results"]
    by_kind = {r["kind"]: r for r in done}
    assert by_kind["knowledge"]["status"] == "created"
    assert by_kind["skill"]["status"] == "failed" and by_kind["skill"]["message"]
    assert by_kind["agent"]["status"] == "failed"


async def test_items_listing_searches_and_pages_and_rejects_bad_input(client):
    for n in range(3):
        await client.post("/api/skills", json={"name": f"Skill {n}", "instructions": "x"})
    page = (await client.get("/api/transfer/items?kind=skill&limit=2")).json()
    assert page["total"] == 3 and len(page["items"]) == 2
    hit = (await client.get("/api/transfer/items?kind=skill&q=skill 2")).json()
    assert [i["name"] for i in hit["items"]] == ["Skill 2"]
    assert (await client.get("/api/transfer/items?kind=nic")).status_code == 404
    bad = await client.post("/api/transfer/packages/import", json={"format": "x"})
    assert bad.status_code == 422
    empty = await client.post("/api/transfer/packages", json={"name": "A", "items": []})
    assert empty.status_code == 422


async def test_object_and_page_travel_together(client):
    obj = await client.post(
        "/api/objects",
        json={
            "key": "klient",
            "name": "Klient",
            "fields": [{"key": "nazwa", "label": "Nazwa", "type": "text"}],
        },
    )
    assert obj.status_code == 201, obj.text
    oid = obj.json()["id"]
    page = await client.post(
        "/api/pages",
        json={
            "name": "Lista klientów",
            "components": [{"id": "c1", "type": "table", "object_id": oid, "title": "Klienci"}],
        },
    )
    assert page.status_code == 201, page.text
    found = (
        await client.post(
            "/api/transfer/resolve", json={"items": [{"kind": "page", "id": page.json()["id"]}]}
        )
    ).json()
    assert [(i["kind"], i["dependency"]) for i in found["items"]] == [
        ("object", True),
        ("page", False),
    ]

    # import do „pustej” instalacji: obiekt i strona powstają i są opublikowane
    package = (
        await client.post(
            "/api/transfer/packages",
            json={"name": "Klienci", "items": [{"kind": "page", "id": page.json()["id"]}]},
        )
    ).json()
    file = (await client.get(f"/api/transfer/packages/{package['id']}/download")).json()
    assert (await client.delete(f"/api/pages/{page.json()['id']}")).status_code in (200, 204)
    assert (await client.delete(f"/api/objects/{oid}")).status_code in (200, 204)
    done = (await client.post("/api/transfer/packages/import", json=file)).json()["results"]
    assert [(r["kind"], r["status"]) for r in done] == [
        ("object", "created"),
        ("page", "created"),
    ], done


async def test_package_can_be_edited_after_creation(client):
    know, _skill, agent = await _make_chain(client)
    made = await client.post(
        "/api/transfer/packages",
        json={"name": "Stara", "items": [{"kind": "agent", "id": agent["id"]}]},
    )
    pkg = made.json()
    assert [i["name"] for i in pkg["items"]] == ["Regulamin", "Analiza", "Analityk"]

    edited = await client.put(
        f"/api/transfer/packages/{pkg['id']}",
        json={"name": "Nowa", "description": "opis", "items": [], "remove": [0]},
    )
    assert edited.status_code == 200, edited.text
    assert [i["name"] for i in edited.json()["items"]] == ["Analiza", "Analityk"]

    added = await client.put(
        f"/api/transfer/packages/{pkg['id']}",
        json={"name": "Nowa", "items": [{"kind": "knowledge", "id": know["id"]}], "remove": []},
    )
    assert [i["name"] for i in added.json()["items"]] == ["Analiza", "Analityk", "Regulamin"]
    payload = (await client.get(f"/api/transfer/packages/{pkg['id']}/download")).json()
    assert payload["name"] == "Nowa"
    assert [i["name"] for i in payload["items"]] == ["Analiza", "Analityk", "Regulamin"]

    empty = await client.put(
        f"/api/transfer/packages/{pkg['id']}",
        json={"name": "Nowa", "items": [], "remove": [0, 1, 2]},
    )
    assert empty.status_code == 422


async def test_unknown_kind_names_item_and_version(client):
    r = await client.post(
        "/api/transfer/packages/inspect",
        json={
            "format": "abpm.package/1",
            "name": "x",
            "items": [{"kind": "hologram", "name": "Coś", "file": {}}],
        },
    )
    assert r.status_code == 422
    msg = r.json()["error"]["issues"][0]["message"]
    assert "„Coś”" in msg and "hologram" in msg and "Zaktualizuj" in msg


async def test_min_version_too_new_is_rejected(client):
    r = await client.post(
        "/api/transfer/packages/inspect",
        json={"format": "abpm.package/1", "name": "x", "min_version": "99.0.0", "items": []},
    )
    assert r.json()["error"]["issues"][0]["code"] == "transfer.too_new"


def test_min_version_by_kind():
    from modules.transfer.packages import min_version

    assert min_version(["skill", "agent"]) == "0.1.0"
    assert min_version(["skill", "guide"]) == "0.1.8"


async def test_import_package_is_all_or_nothing_when_the_database_fails(client, monkeypatch):
    real = service.import_item
    seen: list[str] = []

    async def failing(s, actor, kind, payload):
        seen.append(kind)
        if len(seen) == 2:
            raise OperationalError("INSERT", {}, Exception("database is locked"))
        return await real(s, actor, kind, payload)

    monkeypatch.setattr(service, "import_item", failing)
    item = {"format": "abpm.knowledge/1", "kind": "text", "title": "Pierwsza", "value": "x"}
    package = {
        "format": "abpm.package/1",
        "name": "Zestaw",
        "items": [
            {"kind": "knowledge", "name": "Pierwsza", "file": item},
            {"kind": "knowledge", "name": "Druga", "file": {**item, "title": "Druga"}},
        ],
    }
    done = await client.post("/api/transfer/packages/import", json=package)
    assert done.status_code == 503, done.text
    assert (await client.get("/api/knowledge")).json()["items"] == []
