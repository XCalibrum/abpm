# SPDX-License-Identifier: LicenseRef-ABPM
"""Strony publiczne: zgoda właściciela, co widzi gość i próby wyjścia poza to."""

from __future__ import annotations

import json
from datetime import date, timedelta

import pytest
from sqlalchemy import select

from modules.audit import AuditLog
from modules.engine.tests.test_engine import _agent
from modules.objects import ObjectRecord
from modules.pages import public_api
from modules.pages.tests.test_apps import PNG, _object, _record
from modules.pages.tests.test_navigation import _page


@pytest.fixture(autouse=True)
def _fresh_limits(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("_ip_guard", "_reads", "_reads_all", "_writes_ip"):
        old = getattr(public_api, name)
        monkeypatch.setattr(public_api, name, type(old)(old.limit, old.window))
    monkeypatch.setattr(
        public_api,
        "_writes_all",
        tuple(type(x)(x.limit, x.window) for x in public_api._writes_all),
    )


def _monday() -> date:
    today = date.today()
    return today + timedelta(days=7 - today.weekday())


def _where(field: str, value: str, op: str = "eq") -> dict:
    return {"op": "and", "items": [{"field": field, "op": op, "value": value}]}


@pytest.fixture
async def clinic(client):
    doctor = await _object(
        client,
        {
            "name": "Lekarz",
            "fields": [
                {"label": "Nazwisko", "type": "text", "required": True},
                {"label": "Specjalizacja", "type": "choice", "options": ["kardio", "derma"]},
                {"label": "Telefon prywatny", "type": "text"},
                {"label": "PESEL", "type": "text", "confidential": True},
                {"label": "Zdjęcie", "type": "file"},
                {"label": "Aktywny", "type": "boolean", "filterable": True},
            ],
        },
    )
    visit = await _object(
        client,
        {
            "name": "Wizyta",
            "fields": [
                {"label": "Pacjent", "type": "text", "required": True},
                {"label": "Lekarz", "type": "reference", "ref_object": doctor, "filterable": True},
                {"label": "Od", "type": "date", "date_format": "datetime", "filterable": True},
                {"label": "Do", "type": "date", "date_format": "datetime"},
                {"label": "Status", "type": "choice", "options": ["nowa", "odwołana"]},
            ],
        },
    )
    rule = {
        "start_field": "od",
        "end_field": "do",
        "resource_field": "lekarz",
        "free_field": "status",
        "free_values": ["odwołana"],
    }
    r = await client.put(f"/api/objects/{visit}/booking", json=rule)
    assert r.status_code == 200, r.text
    photo = await client.post("/api/files", files={"file": ("a.png", PNG, "image/png")})
    anna = await _record(
        client,
        doctor,
        nazwisko="Anna",
        specjalizacja="kardio",
        telefon_prywatny="600100200",
        pesel="90010112345",
        zdjecie={"id": photo.json()["id"]},
        aktywny=True,
    )
    hidden = await _record(
        client,
        doctor,
        nazwisko="Ukryty",
        specjalizacja="derma",
        aktywny=False,
        zdjecie={"id": photo.json()["id"]},
    )

    detail_components = [
        {
            "id": "kto",
            "type": "record",
            "object_id": doctor,
            "param": "_record",
            "columns": ["nazwisko", "specjalizacja", "pesel"],
        },
        {
            "id": "terminy",
            "type": "calendar",
            "object_id": visit,
            "start_field": "od",
            "end_field": "do",
            "box": [{"key": "pacjent"}],
            "filters": _where("lekarz", "param:_record"),
        },
        {
            "id": "rezerwacja",
            "type": "form",
            "object_id": visit,
            "columns": ["pacjent", "lekarz", "od", "do", "status"],
            "prefill": [
                {"field": "lekarz", "param": "_record"},
                {"field": "od", "param": "_start"},
                {"field": "do", "param": "_end"},
            ],
        },
        {
            "id": "wizyty",
            "type": "table",
            "object_id": visit,
            "columns": ["od"],
            "filters": _where("lekarz", "param:_record"),
        },
    ]
    detail = await _page(client, "Lekarz szczegóły", detail_components)
    root = await _page(
        client,
        "Rezerwacja",
        [
            {
                "id": "lista",
                "type": "gallery",
                "object_id": doctor,
                "columns": ["nazwisko", "specjalizacja"],
                "media_field": "zdjecie",
                "filters": _where("aktywny", "true"),
                "open_page_id": detail["id"],
            },
            {"id": "pusta", "type": "table", "object_id": doctor},
            {"id": "tekst", "type": "markdown", "text": "Zapraszamy"},
        ],
    )
    return {
        "doctor": doctor,
        "visit": visit,
        "anna": anna,
        "hidden": hidden,
        "root": root["id"],
        "detail": detail["id"],
    }


async def _base(client, page_id: str) -> str:
    """Adres usługi „Strona” tej strony (przez nią prowadzi się link i urządzenia)."""
    found = (await client.get(f"/api/trigger-services?page={page_id}")).json()["items"]
    if not found:
        name = (await client.get(f"/api/pages/{page_id}")).json()["name"]
        body = {"name": name, "kind": "page", "config": {"page_id": page_id}}
        found = [(await client.post("/api/trigger-services", json=body)).json()]
    return f"/api/trigger-services/{found[0]['id']}"


async def _preview(client, page_id: str) -> dict:
    r = await client.get(f"{await _base(client, page_id)}/public")
    assert r.status_code == 200, r.text
    return r.json()


async def _enable(client, root: str, pages: list[str] | None = None, **extra) -> str:
    """Zgoda na wszystko, co da się udostępnić, z włączonymi działaniami."""
    state = await _preview(client, root)
    wanted = {
        p["id"]: {
            c["id"]: {"fp": c["fp"], "actions": c["actions"]}
            for c in p["components"]
            if not c["blocked"]
        }
        for p in state["pages"]
        if pages is None or p["id"] in pages
    }
    r = await client.put(
        f"{await _base(client, root)}/public", json={"enabled": True, "pages": wanted, **extra}
    )
    assert r.status_code == 200, r.text
    return r.json()["path"].rsplit("/", 1)[1]


def _url(token: str, page: str, component: str, tail: str, **params: str) -> str:
    q = f"?params={json.dumps(params)}" if params else ""
    return f"/api/public-pages/{token}/pages/{page}/components/{component}/{tail}{q}"


async def test_preview_says_what_guests_get_and_what_is_blocked(client, clinic):
    state = await _preview(client, clinic["root"])
    assert not state["enabled"] and state["path"] is None
    root, detail = state["pages"]
    assert detail["id"] == clinic["detail"] and not detail["included"]
    by_id = {c["id"]: c for p in (root, detail) for c in p["components"]}
    assert by_id["lista"]["sees"] == ["Nazwisko", "Specjalizacja", "Zdjęcie"]
    assert "nie ma wybranych pól" in by_id["pusta"]["blocked"]
    assert by_id["kto"]["sees"] == ["Nazwisko", "Specjalizacja"]
    assert by_id["kto"]["dropped"] == ["PESEL"]
    assert by_id["rezerwacja"]["sees"] == ["Pacjent", "Lekarz", "Od", "Do"]
    assert by_id["rezerwacja"]["actions"] == ["create"]
    assert "Status" in by_id["rezerwacja"]["dropped"]


async def test_guest_sees_only_what_was_approved(client, clinic):
    token = await _enable(client, clinic["root"])
    root = clinic["root"]
    page = (await client.get(f"/api/public-pages/{token}")).json()
    components = {c["id"]: c for c in page["page"]["components"]}
    assert set(components) == {"lista", "tekst"}
    assert components["lista"]["object_id"] is None
    assert components["lista"]["filters"]["items"] == []
    gallery = (await client.get(_url(token, root, "lista", "data"))).json()
    assert [i["title"] for i in gallery["items"]] == ["Anna"]
    assert "600100200" not in json.dumps(gallery) and "9001011" not in json.dumps(gallery)
    for component in ("pusta", "kto", "brak"):
        assert (await client.get(_url(token, root, component, "data"))).status_code == 404

    detail = clinic["detail"]
    record = await client.get(_url(token, detail, "kto", "data", _record=clinic["anna"]))
    assert [f["value"] for f in record.json()["fields"]] == ["Anna", "kardio"]
    media = await client.get(_url(token, root, "lista", f"media/{clinic['anna']}"))
    assert media.status_code == 200 and media.content == PNG


async def test_guest_cannot_reach_records_the_page_does_not_list(client, clinic):
    token = await _enable(client, clinic["root"])
    root, detail = clinic["root"], clinic["detail"]
    # rekord spoza filtra galerii: ani dane, ani plik, ani kalendarz, ani formularz
    for given in ({"_record": clinic["hidden"]}, {"_record": "nie-ma"}, {}):
        record = (await client.get(_url(token, detail, "kto", "data", **given))).json()
        assert record == {"empty": True}, given
        rows = (await client.get(_url(token, detail, "wizyty", "data", **given))).json()
        assert rows["rows"] == [] and rows["total"] == 0, given
        form = (await client.get(_url(token, detail, "rezerwacja", "form", **given))).json()
        assert form["empty"] and "fields" not in form, given
    assert (
        await client.get(_url(token, root, "lista", f"media/{clinic['hidden']}"))
    ).status_code == 404
    # strona główna nie przyjmuje rekordu z linku, a obca strona nie istnieje
    other = await _page(client, "Obca", [])
    assert (await client.get(f"/api/public-pages/{token}/pages/{other['id']}")).status_code == 404
    assert (await client.get("/api/public-pages/zly-token")).status_code == 404
    # sama sesja i trasy aplikacji nie są dla gościa: brak listy rekordów w odwołaniu i w wyborze rekordu
    refs = await client.get(_url(token, detail, "rezerwacja", "form/refs/lekarz"))
    assert refs.status_code == 404


async def test_linked_page_not_chosen_is_not_reachable(client, clinic):
    token = await _enable(client, clinic["root"], pages=[clinic["root"]])
    page = (await client.get(f"/api/public-pages/{token}")).json()
    gallery = next(c for c in page["page"]["components"] if c["id"] == "lista")
    assert gallery["open_page_id"] == ""
    r = await client.get(f"/api/public-pages/{token}/pages/{clinic['detail']}")
    assert r.status_code == 404


async def test_changed_component_needs_approval_again(client, clinic):
    token = await _enable(client, clinic["root"])
    state = (await client.get(f"/api/pages/{clinic['root']}?draft=true")).json()
    components = state["components"]
    components[0]["columns"] = ["nazwisko", "specjalizacja", "telefon_prywatny"]
    body = {"name": state["name"], "components": components}
    assert (await client.put(f"/api/pages/{clinic['root']}", json=body)).status_code == 200
    page = (await client.get(f"/api/public-pages/{token}")).json()
    assert [c["id"] for c in page["page"]["components"]] == ["tekst"]
    assert (await client.get(_url(token, clinic["root"], "lista", "data"))).status_code == 404
    root = (await _preview(client, clinic["root"]))["pages"][0]
    assert next(c for c in root["components"] if c["id"] == "lista")["changed"]
    # zgoda na postać, której właściciel nie widział, jest odrzucana
    stale = await client.put(
        f"{await _base(client, clinic['root'])}/public",
        json={"enabled": True, "pages": {clinic["root"]: {"lista": {"fp": "stary"}}}},
    )
    assert stale.status_code == 409


async def test_booking_end_to_end_and_its_attacks(client, container, clinic):
    token = await _enable(client, clinic["root"])
    detail = clinic["detail"]
    day = _monday().isoformat()
    slot = {"_record": clinic["anna"], "_start": f"{day}T10:00", "_end": f"{day}T10:30"}
    url = _url(token, detail, "rezerwacja", "form", **slot)
    form = (await client.get(url)).json()
    assert [f["key"] for f in form["fields"]] == ["pacjent"]
    created = await client.post(url, json={"data": {"pacjent": "Jan Zmyślony"}})
    assert created.status_code == 201 and created.json() == {"id": ""}, created.text

    window = f"&window_from={day}&window_to={_monday() + timedelta(days=5)}"
    busy = await client.get(_url(token, detail, "terminy", "data", _record=clinic["anna"]) + window)
    assert busy.json()["items"] == [
        {"id": "0", "start": f"{day}T10:00", "end": f"{day}T10:30", "lines": []}
    ]
    assert "Zmyślony" not in busy.text

    again = await client.post(url, json={"data": {"pacjent": "Drugi"}})
    assert again.status_code == 422 and "zajęty" in again.text and "Zmyślony" not in again.text
    # pola spoza formularza, cudzy lekarz, godziny spoza siatki, weekend i przeszłość
    for extra in ({"status": "odwołana"}, {"lekarz": clinic["hidden"]}):
        r = await client.post(url, json={"data": {"pacjent": "X", **extra}})
        assert r.status_code in (422, 409), r.text
    saturday = _monday() + timedelta(days=5)
    for start, end in (
        (f"{day}T03:00", f"{day}T03:30"),
        (f"{day}T11:10", f"{day}T11:40"),
        (f"{day}T11:00", f"{_monday() + timedelta(days=30)}T11:00"),
        (f"{saturday}T11:00", f"{saturday}T11:30"),
        ("2020-01-06T11:00", "2020-01-06T11:30"),
        (f"{day}T12:00", f"{day}T12:00"),
    ):
        bad = _url(
            token, detail, "rezerwacja", "form", _record=clinic["anna"], _start=start, _end=end
        )
        r = await client.post(bad, json={"data": {"pacjent": "X"}})
        assert r.status_code >= 400, (start, end, r.text)
    stranger = _url(token, detail, "rezerwacja", "form", **{**slot, "_record": clinic["hidden"]})
    assert (await client.post(stranger, json={"data": {"pacjent": "X"}})).status_code >= 400

    async with container.db.sessionmaker() as s:
        rows = list(
            await s.scalars(select(ObjectRecord).where(ObjectRecord.object_id == clinic["visit"]))
        )
        assert len(rows) == 1 and rows[0].created_by == "public" and rows[0].taint == "foreign"
        log = list(await s.scalars(select(AuditLog).where(AuditLog.action == "page.public_write")))
        assert len(log) == 1 and log[0].data["record"] == rows[0].id


async def test_write_actions_are_separate_consents(client, clinic):
    state = await _preview(client, clinic["root"])
    wanted = {
        p["id"]: {
            c["id"]: {"fp": c["fp"], "actions": []} for c in p["components"] if not c["blocked"]
        }
        for p in state["pages"]
    }
    r = await client.put(
        f"{await _base(client, clinic['root'])}/public", json={"enabled": True, "pages": wanted}
    )
    token = r.json()["path"].rsplit("/", 1)[1]
    day = _monday().isoformat()
    url = _url(
        token,
        clinic["detail"],
        "rezerwacja",
        "form",
        _record=clinic["anna"],
        _start=f"{day}T10:00",
        _end=f"{day}T10:30",
    )
    assert (await client.get(url)).status_code == 404
    assert (await client.post(url, json={"data": {"pacjent": "X"}})).status_code == 404


async def test_kanban_edit_and_record_details(client, clinic):
    task = await _object(
        client,
        {
            "name": "Zadanie",
            "fields": [
                {"label": "Tytuł", "type": "text", "required": True},
                {"label": "Etap", "type": "choice", "options": ["a", "b"], "filterable": True},
                {"label": "Publiczne", "type": "boolean", "filterable": True},
                {"label": "Notatka", "type": "text"},
                {"label": "Od", "type": "date"},
            ],
        },
    )
    mine = await _record(client, task, tytul="Jawne", etap="a", publiczne=True, od="2026-01-05")
    secret = await _record(
        client, task, tytul="Tajne", etap="a", publiczne=False, notatka="sekret", od="2026-01-05"
    )
    visible = _where("publiczne", "true")
    detail = await _page(
        client,
        "Zmiana",
        [
            {
                "id": "f",
                "type": "form",
                "object_id": task,
                "form_mode": "edit",
                "param": "_record",
                "columns": ["tytul"],
                "filters": visible,
            }
        ],
    )
    board = await _page(
        client,
        "Tablica",
        [
            {
                "id": "k",
                "type": "kanban",
                "object_id": task,
                "group_by": "etap",
                "columns": ["tytul"],
                "filters": visible,
                "open_page_id": detail["id"],
            },
            {
                "id": "os",
                "type": "timeline",
                "object_id": task,
                "start_field": "od",
                "box": [{"key": "tytul"}],
                "detail_columns": ["tytul"],
                "filters": visible,
            },
        ],
    )
    token = await _enable(client, board["id"])
    b, d = board["id"], detail["id"]
    cards = (await client.get(_url(token, b, "k", "data"))).text
    assert "Jawne" in cards and "Tajne" not in cards and "sekret" not in cards
    moved = await client.put(_url(token, b, "k", f"cards/{secret}"), json={"to": "b"})
    assert moved.status_code == 404
    assert (
        await client.put(_url(token, b, "k", f"cards/{mine}"), json={"to": "b"})
    ).status_code == 200
    assert (await client.get(_url(token, b, "os", f"records/{mine}"))).status_code == 200
    assert (await client.get(_url(token, b, "os", f"records/{secret}"))).status_code == 404

    form = await client.get(_url(token, d, "f", "form", _record=mine))
    assert form.json()["values"] == {"tytul": "Jawne"} and "title" not in form.json()
    for target, params in ((secret, {"_record": secret}), (secret, {"_record": mine})):
        r = await client.put(
            _url(token, d, "f", f"form/{target}", **params), json={"data": {"tytul": "Zepsute"}}
        )
        assert r.status_code == 404, r.text
    ok = await client.put(
        _url(token, d, "f", f"form/{mine}", _record=mine), json={"data": {"tytul": "Nowy tytuł"}}
    )
    assert ok.status_code == 200, ok.text
    extra = await client.put(
        _url(token, d, "f", f"form/{mine}", _record=mine), json={"data": {"notatka": "x"}}
    )
    assert extra.status_code == 422


async def test_chat_and_process_are_never_public(client, clinic):
    agent = await _agent(client, "Gaduła")
    page = await _page(client, "Czat", [{"id": "c", "type": "chat", "agent_id": agent}])
    row = (await _preview(client, page["id"]))["pages"][0]["components"][0]
    assert "nie działa na stronie publicznej" in row["blocked"]
    refused = await client.put(
        f"{await _base(client, page['id'])}/public",
        json={"enabled": True, "pages": {page["id"]: {"c": {"fp": ""}}}},
    )
    assert refused.status_code == 422
    token = await _enable(client, page["id"])
    assert (await client.get(f"/api/public-pages/{token}")).json()["page"]["components"] == []


async def test_disable_new_link_login_bridge_and_limits(client, container, clinic, monkeypatch):
    root = clinic["root"]
    token = await _enable(client, root)
    assert (await client.get(f"/api/public-pages/{token}")).status_code == 200

    # most: tylko gdy włączony i publikacja dostępna z zewnątrz
    assert (await client.get(f"/api/bridge/public-pages/{token}")).status_code == 404
    r = await client.put("/api/settings/triggers.bridge_enabled", json={"value": True})
    assert r.status_code == 200, r.text
    assert (await client.get(f"/api/bridge/public-pages/{token}")).status_code == 404
    await _enable(client, root, external=True)
    assert (await client.get(f"/api/bridge/public-pages/{token}")).status_code == 200

    rotated = await client.post(f"{await _base(client, root)}/public/rotate")
    fresh = rotated.json()["path"].rsplit("/", 1)[1]
    assert (await client.get(f"/api/public-pages/{token}")).status_code == 404
    assert (await client.get(f"/api/public-pages/{fresh}")).status_code == 200

    await _enable(client, root, login_required=True)
    monkeypatch.setattr(container.settings, "auth_enabled", True)
    gate = (await client.get(f"/api/public-pages/{fresh}")).json()
    assert gate == {"name": "Rezerwacja", "needs_login": True}
    assert (await client.get(_url(fresh, root, "lista", "data"))).status_code == 401
    monkeypatch.setattr(container.settings, "auth_enabled", False)
    # zalogowany idzie na stronę w XBPM, publiczne API nie daje mu danych z wyboru dla gości
    inside = (await client.get(f"/api/public-pages/{fresh}")).json()
    assert inside == {"name": "Rezerwacja", "needs_login": False, "internal_page": root}
    assert (await client.get(_url(fresh, root, "lista", "data"))).status_code == 409

    await _enable(client, root)
    monkeypatch.setattr(public_api, "_reads", type(public_api._reads)(2, 60.0))
    codes = [(await client.get(f"/api/public-pages/{fresh}")).status_code for _ in range(4)]
    assert codes == [200, 200, 429, 429]

    r = await client.put(f"{await _base(client, root)}/public", json={"enabled": False})
    assert r.status_code == 200
    monkeypatch.setattr(public_api, "_reads", type(public_api._reads)(300, 60.0))
    assert (await client.get(f"/api/public-pages/{fresh}")).status_code == 404
    assert (await client.get(f"/api/public-pages/{fresh}/frame")).headers[
        "x-frame-ancestors"
    ] == "'none'"


async def test_frame_origins_are_validated_and_sent(client, clinic):
    root = clinic["root"]
    for bad in ("https://a.pl/x", "*", "https://a.pl; script-src *", "javascript:1", "a.pl"):
        r = await client.put(
            f"{await _base(client, root)}/public", json={"enabled": True, "origins": [bad]}
        )
        assert r.status_code == 422, bad
    token = await _enable(client, root, origins=["https://firma.example/", "http://a.example:8080"])
    r = await client.get(f"/api/public-pages/{token}/frame")
    assert r.headers["x-frame-ancestors"] == "'self' https://firma.example http://a.example:8080"
    assert r.headers["x-frame-options"] == "DENY"


def test_agent_tools_cannot_turn_on_a_public_link():
    from modules.builder import pages as tools

    assert not any("public" in name or "share" in name for name in tools.page_tools(None))


async def test_owner_preview_is_cut_like_for_guests_and_hidden_content_stays_hidden(client):
    text = [
        {"id": "a", "type": "markdown", "text": "Pierwszy"},
        {"id": "b", "type": "markdown", "text": "Drugi"},
    ]
    page = (await _page(client, "Podgląd", text))["id"]
    base = await _base(client, page)
    # podgląd działa przed pierwszym zapisem i niczego nie udostępnia
    view = (await client.get(f"{base}/preview/{page}")).json()
    assert [c["id"] for c in view["page"]["components"]] == ["a", "b"]
    state = (await client.get(f"{base}/public")).json()
    assert state["path"] is None
    grants = {
        c["id"]: {"fp": c["fp"], "actions": [], "hidden": c["id"] == "b"}
        for c in state["pages"][0]["components"]
    }
    saved = (
        await client.put(f"{base}/public", json={"enabled": True, "pages": {page: grants}})
    ).json()
    assert [(c["id"], c["on"], c["hidden"]) for c in saved["pages"][0]["components"]] == [
        ("a", True, False),
        ("b", False, True),
    ]
    token = saved["path"].rsplit("/", 1)[1]
    seen = (await client.get(f"/api/public-pages/{token}")).json()
    assert [c["id"] for c in seen["page"]["components"]] == ["a"]
    [item] = (await client.get("/api/trigger-services")).json()["items"]
    assert item["page"]["stale"] == 0
