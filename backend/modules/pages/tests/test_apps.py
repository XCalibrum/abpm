# SPDX-License-Identifier: LicenseRef-ABPM
"""Galeria, kalendarz, kanban, rezerwacje bez nakładania i przekazywanie wartości do formularza."""

from __future__ import annotations

import asyncio
import json

import pytest
from sqlalchemy import func, select

from modules import objects
from modules.audit import AuditLog
from modules.pages.tests.test_navigation import _page, _q, _share, _user
from modules.pages.tests.test_pages import _act_as

PNG = b"\x89PNG\r\n\x1a\n" + b"x" * 64


async def _object(client, spec: dict) -> str:
    r = await client.post("/api/objects", json=spec)
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _record(client, object_id: str, **data) -> str:
    r = await client.post(f"/api/objects/{object_id}/records", json={"data": data})
    assert r.status_code == 201, r.text
    return r.json()["id"]


@pytest.fixture
async def clinic(client):
    doctor = await _object(
        client,
        {
            "name": "Lekarz",
            "fields": [
                {"label": "Nazwisko", "type": "text", "required": True},
                {"label": "Specjalizacja", "type": "choice", "options": ["kardio", "derma"]},
                {"label": "Zdjęcie", "type": "file"},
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
                {"label": "Status", "type": "choice", "options": ["nowa", "gotowa", "odwołana"]},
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
        client, doctor, nazwisko="Anna", specjalizacja="kardio", zdjecie={"id": photo.json()["id"]}
    )
    jan = await _record(client, doctor, nazwisko="Jan", specjalizacja="derma")
    return {"doctor": doctor, "visit": visit, "anna": anna, "jan": jan}


async def _book(client, clinic, start: str, end: str, doctor: str = "anna", **extra):
    data = {"pacjent": "P", "lekarz": clinic[doctor], "od": start, "do": end, **extra}
    return await client.post(f"/api/objects/{clinic['visit']}/records", json={"data": data})


async def test_overlapping_bookings_are_rejected_on_every_write(client, clinic):
    first = await _book(client, clinic, "2026-03-02T10:00", "2026-03-02T11:00")
    assert first.status_code == 201, first.text
    for start, end in (
        ("2026-03-02T10:00", "2026-03-02T10:30"),
        ("2026-03-02T09:30", "2026-03-02T10:15"),
        ("2026-03-02T10:45", "2026-03-02T12:00"),
        ("2026-03-02T09:00", "2026-03-02T12:00"),
    ):
        r = await _book(client, clinic, start, end)
        assert r.status_code == 422 and "zajęty" in r.text, (start, end, r.text)
    # stykające się terminy, inny lekarz i odwołana wizyta nie kolidują
    assert (await _book(client, clinic, "2026-03-02T11:00", "2026-03-02T11:30")).status_code == 201
    assert (await _book(client, clinic, "2026-03-02T09:30", "2026-03-02T10:00")).status_code == 201
    other = await _book(client, clinic, "2026-03-02T10:00", "2026-03-02T11:00", "jan")
    assert other.status_code == 201
    cancelled = await _book(
        client, clinic, "2026-03-02T10:00", "2026-03-02T11:00", status="odwołana"
    )
    assert cancelled.status_code == 201
    backwards = await _book(client, clinic, "2026-03-03T10:00", "2026-03-03T09:00")
    assert backwards.status_code == 422
    # zmiana: własny rekord nie koliduje sam ze sobą, przesunięcie na zajęty termin tak
    url = f"/api/objects/{clinic['visit']}/records/{first.json()['id']}"
    assert (await client.put(url, json={"data": {"pacjent": "Nowy"}})).status_code == 200
    moved = await client.put(url, json={"data": {"do": "2026-03-02T11:15"}})
    assert moved.status_code == 422
    # przywrócenie odwołanej na zajęty termin też jest zapisem terminu
    again = await client.put(
        f"/api/objects/{clinic['visit']}/records/{cancelled.json()['id']}",
        json={"data": {"status": "nowa"}},
    )
    assert again.status_code == 422


async def test_concurrent_bookings_keep_only_one(client, container, clinic):
    async def one(n: int) -> bool:
        async with container.db.sessionmaker() as s:
            obj = await objects.get_live(s, clinic["visit"])
            data = {
                "pacjent": f"P{n}",
                "lekarz": clinic["anna"],
                "od": "2026-04-01T10:00",
                "do": "2026-04-01T10:30",
            }
            try:
                await objects.records.create_record(s, obj, data, created_by="t")
            except Exception as exc:
                assert "zajęty" in str(exc), exc
                return False
            await asyncio.sleep(0.05)  # transakcja jeszcze otwarta, gdy inne już próbują
            await s.commit()
            return True

    results = await asyncio.gather(*(one(n) for n in range(6)))
    assert sum(results) == 1
    async with container.db.sessionmaker() as s:
        count = await s.scalar(
            select(func.count())
            .select_from(objects.ObjectRecord)
            .where(objects.ObjectRecord.object_id == clinic["visit"])
        )
    assert count == 1


async def test_date_kind_cannot_change_and_booking_rule_is_validated(client, clinic):
    bad = await client.put(
        f"/api/objects/{clinic['visit']}/booking", json={"start_field": "pacjent"}
    )
    assert bad.status_code == 422
    spec = (await client.get(f"/api/objects/{clinic['visit']}")).json()
    assert spec["booking"]["resource_field"] == "lekarz"
    fields = [{**f, "date_format": "date"} if f["key"] == "od" else f for f in spec["fields"]]
    r = await client.put(
        f"/api/objects/{clinic['visit']}", json={"name": "Wizyta", "fields": fields}
    )
    assert r.status_code == 422
    off = await client.put(f"/api/objects/{clinic['visit']}/booking", json={})
    assert off.json()["booking"] is None
    assert (await _book(client, clinic, "2026-03-02T10:00", "2026-03-02T11:00")).status_code == 201
    assert (await _book(client, clinic, "2026-03-02T10:00", "2026-03-02T11:00")).status_code == 201


def _calendar(clinic, **extra) -> dict:
    return {
        "id": "kal",
        "type": "calendar",
        "object_id": clinic["visit"],
        "start_field": "od",
        "end_field": "do",
        "filters": {"op": "and", "items": [{"field": "lekarz", "value": "param:_record"}]},
        **extra,
    }


def _booking_form(clinic) -> dict:
    return {
        "id": "rezerwacja",
        "type": "form",
        "object_id": clinic["visit"],
        "columns": ["pacjent", "lekarz", "od", "do"],
        "prefill": [
            {"field": "lekarz", "param": "_record"},
            {"field": "od", "param": "_start"},
            {"field": "do", "param": "_end"},
        ],
    }


async def test_booking_flow_from_calendar_to_form(client, container, clinic):
    page = await _page(client, "Terminy", [_calendar(clinic), _booking_form(clinic)])
    base = f"/api/pages/{page['id']}/components"
    user = await _user(client, "ola")
    await _share(client, page, user)
    await _book(client, clinic, "2026-03-02T10:00", "2026-03-02T11:00")
    await _book(client, clinic, "2026-03-02T12:00", "2026-03-02T13:00", "jan")
    await _act_as(client, container, user)
    window = "window_from=2026-03-02&window_to=2026-03-09"

    need = (await client.get(f"{base}/kal/data?{window}")).json()
    assert need["need"] == "_record" and need["items"] == []
    data = (await client.get(f"{base}/kal/data?{window}&{_q(_record=clinic['anna'])}")).json()
    assert data["timed"] and data["guarded"]
    assert [(i["start"], i["lines"]) for i in data["items"]] == [("2026-03-02T10:00", [])]

    waiting = await client.get(f"{base}/rezerwacja/form?{_q(_record=clinic['anna'])}")
    assert waiting.json()["need"] == "slot"
    params = _q(_record=clinic["anna"], _start="2026-03-02T11:00", _end="2026-03-02T11:30")
    view = (await client.get(f"{base}/rezerwacja/form?{params}")).json()
    assert [f["key"] for f in view["fields"]] == ["pacjent"]
    assert [(x["key"], x["value"]) for x in view["fixed"]] == [
        ("lekarz", "Anna"),
        ("od", "2026-03-02 11:00"),
        ("do", "2026-03-02 11:30"),
    ]
    # przekazane wartości wygrywają z tym, co przyśle przeglądarka
    made = await client.post(
        f"{base}/rezerwacja/form?{params}",
        json={"data": {"pacjent": "Ola", "lekarz": clinic["jan"]}},
    )
    assert made.status_code == 201, made.text
    again = await client.post(f"{base}/rezerwacja/form?{params}", json={"data": {"pacjent": "Ewa"}})
    assert again.status_code == 422 and "zajęty" in again.text
    after = (await client.get(f"{base}/kal/data?{window}&{_q(_record=clinic['anna'])}")).json()
    assert len(after["items"]) == 2
    no_slot = await client.post(f"{base}/rezerwacja/form", json={"data": {"pacjent": "X"}})
    assert no_slot.status_code >= 400
    huge = await client.get(
        f"{base}/kal/data?window_from=2026-01-01&window_to=2026-12-31&{_q(_record='x')}"
    )
    assert huge.status_code == 422


async def test_gallery_rows_media_and_access(client, container, clinic):
    gallery = {
        "id": "lekarze",
        "type": "gallery",
        "object_id": clinic["doctor"],
        "gallery_view": "rows",
        "group_by": "specjalizacja",
        "media_field": "zdjecie",
        "columns": ["specjalizacja"],
        "limit": 1,
    }
    page = await _page(client, "Lekarze", [gallery])
    base = f"/api/pages/{page['id']}/components/lekarze"
    user = await _user(client, "ola")
    stranger = await _user(client, "ewa")
    await _share(client, page, user)
    await _act_as(client, container, user)
    data = (await client.get(f"{base}/data")).json()
    assert [r["label"] for r in data["rows"]] == ["kardio", "derma"]
    card = data["rows"][0]["items"][0]
    assert card["title"] == "Anna" and card["media"]["type"] == "image"
    assert card["lines"] == [{"key": "specjalizacja", "label": "Specjalizacja", "value": "kardio"}]
    one = (await client.get(f"{base}/data?column=derma&offset=0")).json()
    assert [i["title"] for i in one["items"]] == ["Jan"] and one["total"] == 1

    photo = await client.get(f"{base}/media/{clinic['anna']}")
    assert photo.status_code == 200 and photo.content == PNG
    part = await client.get(f"{base}/media/{clinic['anna']}", headers={"Range": "bytes=0-3"})
    assert part.status_code == 206 and part.content == PNG[:4]
    assert part.headers["content-range"] == f"bytes 0-3/{len(PNG)}"
    # sam identyfikator pliku nie daje dostępu, tylko strona
    assert (await client.get(f"/api/files/{card['media']['file']}")).status_code == 404
    assert (await client.get(f"{base}/media/{clinic['jan']}")).status_code == 404
    await _act_as(client, container, stranger)
    assert (await client.get(f"{base}/media/{clinic['anna']}")).status_code == 404


async def test_kanban_columns_move_with_validation_and_audit(client, container, clinic):
    a = await _book(client, clinic, "2026-05-04T10:00", "2026-05-04T11:00", status="nowa")
    b = await _book(client, clinic, "2026-05-04T11:00", "2026-05-04T12:00")
    board = {
        "id": "tablica",
        "type": "kanban",
        "object_id": clinic["visit"],
        "group_by": "status",
        "columns": ["lekarz"],
        "filters": {"op": "and", "items": [{"field": "pacjent", "value": "P"}]},
    }
    page = await _page(client, "Tablica", [board])
    base = f"/api/pages/{page['id']}/components/tablica"
    user = await _user(client, "ola")
    await _share(client, page, user)
    await _act_as(client, container, user)
    columns = (await client.get(f"{base}/data")).json()["columns"]
    assert [(c["key"], c["total"]) for c in columns] == [
        ("nowa", 1),
        ("gotowa", 0),
        ("odwołana", 0),
        ("__none__", 1),
    ]
    assert columns[0]["items"][0]["lines"][0]["value"] == "Anna"
    rid = a.json()["id"]
    moved = await client.put(f"{base}/cards/{rid}", json={"to": "gotowa"})
    assert moved.status_code == 200, moved.text
    assert (await client.put(f"{base}/cards/{rid}", json={"to": "nie_ma"})).status_code == 422
    assert (await client.put(f"{base}/cards/brak", json={"to": "gotowa"})).status_code == 404
    columns = (await client.get(f"{base}/data")).json()["columns"]
    assert [c["total"] for c in columns[:2]] == [0, 1]
    async with container.db.sessionmaker() as s:
        rows = list(
            await s.scalars(
                select(AuditLog).where(
                    AuditLog.action == "object_record.update", AuditLog.target_id == rid
                )
            )
        )
    assert rows and rows[-1].actor_id == user
    assert b.status_code == 201


async def test_component_field_kinds_are_checked(client, clinic):
    for bad in (
        {"id": "k", "type": "kanban", "object_id": clinic["visit"], "group_by": "pacjent"},
        {"id": "c", "type": "calendar", "object_id": clinic["visit"], "start_field": "pacjent"},
        {
            "id": "g",
            "type": "gallery",
            "object_id": clinic["visit"],
            "media_field": "pacjent",
        },
    ):
        r = await client.post("/api/pages", json={"name": "Zła", "components": [bad]})
        assert r.status_code == 422, (bad, r.text)
    export = await _page(client, "Eksport", [_calendar(clinic), _booking_form(clinic)])
    plain = (await client.get(f"/api/pages/{export['id']}/export")).json()
    assert json.dumps(plain).count("object_key") == 2
