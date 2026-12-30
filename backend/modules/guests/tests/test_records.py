# SPDX-License-Identifier: LicenseRef-ABPM
"""Goście z rekordów obiektu: dostęp na żywo, lista, zaproszenia i pola formularza (dane zmyślone)."""

from __future__ import annotations

from typing import Any

import pytest

from modules import builder, identity
from modules.guests.tests.test_guests import CATALOG, FakeMailer, _access, _sync
from modules.triggers.tests.test_form_trigger import _form, _token
from modules.triggers.tests.test_triggers import INPUTS, _setup

HEADER = "X-XBPM-Guest"


@pytest.fixture
def mailer(container) -> FakeMailer:
    fake = FakeMailer()
    container.guests.mailer = fake
    return fake


async def _record(client, obj: str, **data: Any) -> str:
    r = await client.post(f"/api/objects/{obj}/records", json={"data": data})
    assert r.status_code == 201, r.text
    return r.json()["id"]


@pytest.fixture
async def patients(client) -> str:
    r = await client.post(
        "/api/objects",
        json={
            "name": "Pacjent",
            "fields": [
                {"label": "Nazwisko", "type": "text", "required": True},
                {"label": "Poczta", "type": "text"},
                {"label": "Aktywny", "type": "choice", "options": ["tak", "nie"]},
                {"label": "PESEL", "type": "text", "confidential": True},
            ],
        },
    )
    assert r.status_code == 201, r.text
    obj = r.json()["id"]
    return obj


@pytest.fixture
async def service(client, container) -> dict:
    pid = await _setup(client, container, {"kind": "manual"}, INPUTS)
    return await _form(client, pid, name="Wizyta", access="guest")


def _source(obj: str, **more: Any) -> dict[str, Any]:
    return {
        "object_id": obj,
        "email_field": "poczta",
        "name_field": "nazwisko",
        "filters": {"op": "and", "items": [{"field": "aktywny", "op": "eq", "value": "tak"}]},
        "prefill": {"osoba": "nazwisko"},
        **more,
    }


async def _settings(client, service_id: str, source: dict[str, Any]) -> Any:
    """Grupa z rekordów (jedna na usługę) wskazana przy usłudze. Zwraca odmowę albo ostatnią odpowiedź."""
    source = dict(source)
    prefill = source.pop("prefill", {})
    body = {"name": f"Rekordy {service_id}", "kind": "records", "source": source}
    found = await client.get(f"{CATALOG}/groups", params={"q": body["name"]})
    if found.json()["items"]:
        r = await client.put(f"{CATALOG}/groups/{found.json()['items'][0]['id']}", json=body)
    else:
        r = await client.post(f"{CATALOG}/groups", json=body)
    if r.status_code >= 400:
        return r
    return await _access(client, service_id, groups=[r.json()["id"]], prefill=prefill)


async def _list(client, service_id: str) -> dict[str, Any]:
    return (await client.get(f"/api/guests/trigger/{service_id}")).json()


async def _code_by_mail(container, mailer, client, token: str, email: str) -> str | None:
    before = len(mailer.letters)
    r = await client.post(f"/api/public-forms/{token}/guest/code", json={"email": email})
    assert r.status_code == 202
    await container.guests.drain()
    return mailer.letters[-1].code if len(mailer.letters) > before else None


async def _login(client, token: str, email: str, code: str) -> Any:
    return await client.post(
        f"/api/public-forms/{token}/guest/login", json={"email": email, "code": code}
    )


async def test_record_added_later_gets_in_and_loses_access_with_the_filter(
    client, container, mailer, patients, service
):
    token = _token(service)
    assert (await _settings(client, service["id"], _source(patients))).status_code == 200
    record = await _record(
        client,
        patients,
        nazwisko="Anna Nowak",
        poczta="Anna@Firma.test",
        aktywny="tak",
        pesel="90010100000",
    )
    code = await _code_by_mail(container, mailer, client, token, "anna@firma.test")
    assert code
    head = {HEADER: (await _login(client, token, "anna@firma.test", code)).json()["token"]}
    view = (await client.get(f"/api/public-forms/{token}", headers=head)).json()
    # tylko wskazane pole, nic poza nim
    assert view["values"] == {"osoba": "Anna Nowak"}
    assert "90010100000" not in str(view) and "aktywny" not in str(view)

    changed = {"nazwisko": "Anna Nowak", "poczta": "Anna@Firma.test", "aktywny": "nie"}
    r = await client.put(f"/api/objects/{patients}/records/{record}", json={"data": changed})
    assert r.status_code == 200, r.text
    closed = (await client.get(f"/api/public-forms/{token}", headers=head)).json()
    assert closed["needs_guest"] is True
    assert (await _list(client, service["id"]))["items"][0]["problem"] == "gone"
    assert await _code_by_mail(container, mailer, client, token, "anna@firma.test") is None


async def test_two_records_with_one_address_let_nobody_in(
    client, container, mailer, patients, service
):
    token = _token(service)
    await _settings(client, service["id"], _source(patients))
    for name in ("Anna", "Ewa"):
        await _record(client, patients, nazwisko=name, poczta="dom@firma.test", aktywny="tak")
    assert await _sync(client, service["id"]) == 1
    items = (await _list(client, service["id"]))["items"]
    assert [g["problem"] for g in items] == ["duplicate"]
    assert await _code_by_mail(container, mailer, client, token, "dom@firma.test") is None
    bad = await _login(client, token, "dom@firma.test", items[0]["code"])
    assert bad.status_code == 401 and bad.json()["error"]["code"] == "guests.bad_login"


async def test_disabled_record_guest_stays_disabled_after_address_change(
    client, container, mailer, patients, service
):
    await _settings(client, service["id"], _source(patients))
    record = await _record(client, patients, nazwisko="Anna", poczta="a@firma.test", aktywny="tak")
    await _sync(client, service["id"])
    guest = (await _list(client, service["id"]))["items"][0]
    url = f"/api/guests/trigger/{service['id']}/{guest['id']}"
    assert (await client.patch(url, json={"active": False})).status_code == 200
    moved = {"nazwisko": "Anna", "poczta": "b@firma.test", "aktywny": "tak"}
    r = await client.put(f"/api/objects/{patients}/records/{record}", json={"data": moved})
    assert r.status_code == 200, r.text
    await _sync(client, service["id"])
    items = (await _list(client, service["id"]))["items"]
    assert [(g["email"], g["active"]) for g in items] == [("b@firma.test", False)]
    assert items[0]["code"] != guest["code"]


async def test_invitations_go_to_everyone_active(client, container, mailer, patients, service):
    await _settings(client, service["id"], _source(patients))
    for i in range(3):
        await _record(client, patients, nazwisko=f"P{i}", poczta=f"p{i}@firma.test", aktywny="tak")
    await _record(client, patients, nazwisko="bez adresu", aktywny="tak")
    await _sync(client, service["id"])
    r = await client.post(f"/api/guests/trigger/{service['id']}/invite", json={"all": True})
    assert r.status_code == 202 and r.json() == {"queued": 3}
    await container.guests.drain()
    assert sorted(letter.email for letter in mailer.letters) == [
        f"p{i}@firma.test" for i in range(3)
    ]
    assert (await _list(client, service["id"]))["sends"] == {"queued": 0, "sent": 3, "error": 0}
    # do tych samych osób nie częściej niż raz na minutę
    again = await client.post(f"/api/guests/trigger/{service['id']}/invite", json={"all": True})
    assert again.json() == {"queued": 0}


async def test_source_rules(client, patients, service):
    secret = await _settings(client, service["id"], _source(patients, email_field="pesel"))
    assert secret.status_code == 422
    leak = await _settings(client, service["id"], _source(patients, prefill={"osoba": "pesel"}))
    assert leak.status_code == 422
    assert (await _settings(client, service["id"], _source(patients))).status_code == 200


async def test_builder_source_keeps_people_and_returns_no_guests(
    client, container, patients, service
):
    person = (await client.post(f"{CATALOG}/people", json={"email": "a@firma.test"})).json()["id"]
    assert (await _access(client, service["id"], people=[person])).status_code == 200
    me = (await client.get("/api/me")).json()
    async with container.db.sessionmaker() as s:
        actor = await identity.principal_for(s, await s.get(identity.User, me["id"]))
        changes = {"object_id": patients, "email_field": "poczta"}
        saved = await builder.GUEST_SOURCE[0](s, actor, service["id"], changes)
        again = await builder.GUEST_SOURCE[0](s, actor, service["id"], {"name_field": "nazwisko"})
        groups = await builder.GUEST_GROUPS[0](s, "")
        await s.commit()
    assert set(saved) == {"groups", "prefill"} and saved["groups"] == again["groups"]
    assert [g["kind"] for g in groups["items"]] == ["records"]
    access = (await _list(client, service["id"]))["access"]
    assert access["people"] == [person] and access["objects"] == [patients]
    async with container.db.sessionmaker() as s:
        off = await builder.GUEST_SOURCE[0](s, actor, service["id"], {"object_id": ""})
        await s.commit()
    assert off["groups"] == []
