# SPDX-License-Identifier: LicenseRef-ABPM
"""Przyciski, przejścia z rekordem, podstrony i uruchamianie procesu ze strony."""

from __future__ import annotations

import json

from sqlalchemy import select

from modules.audit import AuditLog
from modules.engine.tests.test_engine import _agent, _end, _pub, _task, agent_reply  # noqa: F401
from modules.pages.spec import web_url
from modules.pages.tests.test_pages import _act_as, world  # noqa: F401


async def _page(client, name: str, components: list | None = None, **extra) -> dict:
    r = await client.post(
        "/api/pages", json={"name": name, "components": components or [], **extra}
    )
    assert r.status_code == 201, r.text
    return r.json()


async def _share(client, page: dict, user: str) -> None:
    r = await client.put(f"/api/pages/{page['id']}/shares", json={"users": [user], "roles": []})
    assert r.status_code == 200, r.text


async def _user(client, name: str, role: str = "auditor") -> str:
    return (await client.post("/api/users", json={"username": name, "roles": [role]})).json()["id"]


async def _records(client, object_id: str) -> dict[str, str]:
    rows = (await client.get(f"/api/objects/{object_id}/records")).json()["items"]
    return {r["data"]["nazwa_firmy"]: r["id"] for r in rows}


def _q(**params: str) -> str:
    return f"params={json.dumps(params)}"


def test_only_http_addresses_are_accepted():
    assert web_url("https://example.com/a?b=1") and web_url("http://10.0.0.1:8080/")
    for bad in (
        "javascript:alert(1)",
        "data:text/html,x",
        "//example.com",
        "example.com",
        "https://",
        "https://a b.com",
        "https:\\\\example.com",
        "ftp://example.com",
        "https://example.com:99999",
    ):
        assert not web_url(bad), bad


async def test_button_url_is_validated_and_unused_settings_are_cleared(client):
    bad = {"id": "p", "type": "button", "action": "url", "url": "javascript:alert(1)"}
    r = await client.post("/api/pages", json={"name": "Zła", "components": [bad]})
    assert r.status_code == 422
    ok = {
        "id": "p",
        "type": "button",
        "action": "url",
        "url": "https://example.com",
        "process_id": "x",
        "open_page_id": "y",
    }
    page = await _page(client, "Dobra", [ok])
    saved = page["components"][0]
    assert saved["url"] == "https://example.com"
    assert saved["process_id"] == "" and saved["open_page_id"] == ""


async def test_missing_target_page_is_reported(client):
    button = {"id": "p", "type": "button", "open_page_id": "nie-ma"}
    r = await client.post("/api/pages", json={"name": "AA", "components": [button]})
    assert r.status_code == 422
    assert r.json()["error"]["issues"][0]["code"] == "pages.page_missing"


async def test_record_from_link_is_shown_and_respects_filters(client, world):  # noqa: F811
    ids = await _records(client, world["client"])
    record = {
        "id": "karta",
        "type": "record",
        "object_id": world["client"],
        "param": "_record",
        "filters": {"op": "and", "items": [{"field": "segment", "op": "eq", "value": "A"}]},
    }
    form = {**record, "id": "edycja", "type": "form", "form_mode": "edit"}
    page = await _page(client, "Klient", [record, form])
    base = f"/api/pages/{page['id']}/components"
    assert (await client.get(f"{base}/karta/data")).json() == {"empty": True}
    shown = (await client.get(f"{base}/karta/data?{_q(_record=ids['Acme'])}")).json()
    assert shown["id"] == ids["Acme"]
    for wrong in (ids["Gamma"], "nie-ma"):  # spoza filtra komponentu albo nieznany
        out = (await client.get(f"{base}/karta/data?{_q(_record=wrong)}")).json()
        assert out == {"empty": True, "missing": True}
        out = (await client.get(f"{base}/edycja/form?{_q(_record=wrong)}")).json()
        assert out["empty"] is True
    view = (await client.get(f"{base}/edycja/form?{_q(_record=ids['Beta'])}")).json()
    assert view["record_id"] == ids["Beta"] and view["pick"] is False
    r = await client.put(
        f"{base}/edycja/form/{ids['Gamma']}?{_q(_record=ids['Gamma'])}",
        json={"data": {"obrot": 1}},
    )
    assert r.status_code == 404
    # nazwa parametru rekordu z linku nie może być zajęta przez filtr strony
    taken = {
        "id": "f",
        "type": "filter",
        "object_id": world["client"],
        "param": "_record",
        "field": "segment",
    }
    r = await client.post("/api/pages", json={"name": "Zajęta", "components": [taken]})
    assert r.status_code == 422


async def test_subpages_menu_crumbs_and_visibility(client, container):
    root = await _page(client, "Przychodnia")
    visits = await _page(client, "Wizyty", parent_id=root["id"])
    doctors = await _page(client, "Lekarze", parent_id=root["id"])
    detail = await _page(client, "Lekarz", parent_id=doctors["id"], in_menu=False)
    nav = (await client.get(f"/api/pages/{root['id']}/nav")).json()
    assert [m["name"] for m in nav["menu"]] == ["Przychodnia", "Lekarze", "Wizyty"]
    assert nav["crumbs"] == []
    nav = (await client.get(f"/api/pages/{detail['id']}/nav")).json()
    assert [c["name"] for c in nav["crumbs"]] == ["Przychodnia", "Lekarze"]
    assert nav["menu"] == []  # ukryta w menu, więc „Lekarze” nie ma czego pokazać
    nav = (await client.get(f"/api/pages/{visits['id']}/nav")).json()
    assert [m["name"] for m in nav["menu"]] == ["Przychodnia", "Lekarze", "Wizyty"]
    assert [m["current"] for m in nav["menu"]] == [False, False, True]

    ola = await _user(client, "ola")
    await _share(client, visits, ola)
    await _share(client, root, ola)
    await _act_as(client, container, ola)
    nav = (await client.get(f"/api/pages/{visits['id']}/nav")).json()
    assert [m["name"] for m in nav["menu"]] == ["Przychodnia", "Wizyty"]  # bez nieudostępnionej
    assert (await client.get(f"/api/pages/{doctors['id']}/nav")).status_code == 404


async def test_parent_cannot_loop_go_too_deep_or_vanish(client):
    pages = [await _page(client, "P0")]
    for n in range(1, 5):
        pages.append(await _page(client, f"P{n}", parent_id=pages[-1]["id"]))
    r = await client.post("/api/pages", json={"name": "P5", "parent_id": pages[-1]["id"]})
    assert r.status_code == 422
    r = await client.put(
        f"/api/pages/{pages[0]['id']}", json={"name": "P0", "parent_id": pages[2]["id"]}
    )
    assert r.json()["error"]["issues"][0]["code"] == "pages.parent"
    r = await client.post("/api/pages", json={"name": "X", "parent_id": "nie-ma"})
    assert r.status_code == 422
    assert (await client.delete(f"/api/pages/{pages[0]['id']}")).status_code == 204
    assert (await client.get(f"/api/pages/{pages[1]['id']}")).json()["parent_id"] is None


async def test_export_and_import_use_names_for_pages(client):
    root = await _page(client, "Start")
    child = await _page(client, "Dalej", parent_id=root["id"])
    button = {"id": "idz", "type": "button", "open_page_id": child["id"]}
    await client.put(f"/api/pages/{root['id']}", json={"name": "Start", "components": [button]})
    file = (await client.get(f"/api/pages/{root['id']}/export")).json()
    assert file["components"][0]["open_page_name"] == "Dalej"
    assert child["id"] not in json.dumps(file)
    child_file = (await client.get(f"/api/pages/{child['id']}/export")).json()
    assert child_file["parent_name"] == "Start" and root["id"] not in json.dumps(child_file)
    await client.delete(f"/api/pages/{root['id']}")
    await client.delete(f"/api/pages/{child['id']}")

    # strony wskazują na siebie nawzajem: paczka uzupełnia odwołania po zaimportowaniu obu
    r = await client.post(
        "/api/transfer/bundle/import",
        json={"format": "abpm.bundle/1", "pages": [file, child_file]},
    )
    assert r.status_code == 201, r.text
    listed = {p["name"]: p for p in (await client.get("/api/pages")).json()["items"]}
    start = (await client.get(f"/api/pages/{listed['Start']['id']}")).json()
    assert start["components"][0]["open_page_id"] == listed["Dalej"]["id"]
    dalej = (await client.get(f"/api/pages/{listed['Dalej']['id']}")).json()
    assert dalej["parent_id"] == listed["Start"]["id"]


async def _process(client, agent: str, name: str, **inputs) -> str:
    spec = {
        "name": name,
        "pools": [{"id": "a", "agent_id": agent}],
        "steps": [_task("k1"), _end()],
        "edges": [{"id": "e1", "source": "k1", "target": "end"}],
        "start": "k1",
        **inputs,
    }
    pid = (await client.post("/api/processes", json={"name": name})).json()["id"]
    r = await client.put(f"/api/processes/{pid}", json=spec)
    assert r.status_code == 200, r.text
    await _pub(client, pid)
    return pid


def _fields(*fields: dict) -> dict:
    return {"inputs": {"sections": [{"fields": list(fields)}]}}


async def test_button_runs_process_for_viewer_from_published_version_with_audit(
    client,
    container,
    agent_reply,  # noqa: F811
):
    fake = agent_reply(lambda p: "Zrobione")
    agent = await _agent(client, "Asystent")
    pid = await _process(
        client,
        agent,
        "Przypomnienie",
        **_fields(
            {"key": "klient", "label": "Klient", "type": "text", "required": True},
            {"key": "uwagi", "label": "Uwagi", "type": "text"},
        ),
    )
    other = await _process(client, agent, "Inny")
    button = {
        "id": "uruchom",
        "type": "button",
        "action": "process",
        "process_id": pid,
        "process_inputs": [{"key": "klient", "param": "firma"}],
    }
    page = await _page(client, "Pulpit", [button])
    ola = await _user(client, "ola")
    await _share(client, page, ola)
    # szkic wskazuje inny proces: oglądający nadal uruchamiają opublikowany
    await client.put(
        f"/api/pages/{page['id']}",
        json={
            "name": "Pulpit",
            "components": [{**button, "process_id": other, "process_inputs": []}],
        },
        headers={"x-test-draft": "1"},
    )
    await _act_as(client, container, ola)
    url = f"/api/pages/{page['id']}/components/uruchom/process"
    asked = (await client.get(f"{url}?{_q(firma='Acme')}")).json()
    assert asked["name"] == "Przypomnienie"
    assert [f["key"] for s in asked["form"]["sections"] for f in s["fields"]] == ["uwagi"]
    assert (
        await client.post("/api/process-runs", json={"process_id": pid})
    ).status_code == 403  # poza przyciskiem nie ma prawa uruchamiać
    r = await client.post(f"{url}?{_q(firma='Acme')}", json={"values": {"klient": "Podmiana"}})
    assert r.status_code == 422
    r = await client.post(f"{url}?{_q(firma='Acme')}", json={"values": {"uwagi": "pilne"}})
    assert r.status_code == 201, r.text
    assert r.json()["can_open"] is False
    await container.engine.wait(r.json()["run_id"])
    assert "Acme" in fake.prompts[0] and "pilne" in fake.prompts[0]
    async with container.db.sessionmaker() as s:
        row = await s.scalar(select(AuditLog).where(AuditLog.action == "page.run_process"))
    assert row is not None and row.actor_id == ola and row.data["run"] == r.json()["run_id"]
    assert (
        await client.post(f"/api/pages/{page['id']}/components/inny/process", json={})
    ).status_code == 404


async def test_process_button_needs_a_published_runnable_process(client, agent_reply):  # noqa: F811
    draft = (await client.post("/api/processes", json={"name": "Szkic"})).json()["id"]
    for pid, code in ((draft, "pages.process_unpublished"), ("nie-ma", "pages.process_missing")):
        button = {"id": "u", "type": "button", "action": "process", "process_id": pid}
        r = await client.post("/api/pages", json={"name": "AA", "components": [button]})
        assert r.status_code == 422, r.text
        assert r.json()["error"]["issues"][0]["code"] == code


async def test_viewer_without_record_rights_runs_only_for_records_the_page_shows(
    client,
    container,
    world,  # noqa: F811
    agent_reply,  # noqa: F811
):
    agent_reply(lambda p: "Zrobione")
    agent = await _agent(client, "Asystent")
    pid = await _process(
        client,
        agent,
        "Oferta",
        **_fields(
            {"key": "firma", "label": "Firma", "type": "record", "object_id": world["client"]}
        ),
    )
    ids = await _records(client, world["client"])
    table = {
        "id": "lista",
        "type": "table",
        "object_id": world["client"],
        "filters": {"op": "and", "items": [{"field": "segment", "op": "eq", "value": "A"}]},
    }
    button = {
        "id": "u",
        "type": "button",
        "action": "process",
        "process_id": pid,
        "process_inputs": [{"key": "firma", "param": "_record"}],
    }
    page = await _page(client, "Oferty", [table, button])
    ola = (
        await client.post("/api/users", json={"username": "ola", "roles": ["skill_author"]})
    ).json()["id"]
    await _share(client, page, ola)
    await _act_as(client, container, ola)
    assert (await client.get(f"/api/objects/{world['client']}/records")).status_code == 403
    url = f"/api/pages/{page['id']}/components/u/process"
    r = await client.post(f"{url}?{_q(_record=ids['Gamma'])}", json={})
    assert r.status_code == 403
    r = await client.post(url, json={"values": {"firma": ids["Acme"]}})
    assert r.status_code == 403
    r = await client.post(f"{url}?{_q(_record=ids['Acme'])}", json={})
    assert r.status_code == 201, r.text
    await container.engine.wait(r.json()["run_id"])
