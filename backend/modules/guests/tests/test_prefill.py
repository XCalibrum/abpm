# SPDX-License-Identifier: LicenseRef-ABPM
"""Formularz wypełniany danymi gościa i dostęp ustawiany przez narzędzia (dane zmyślone)."""

from __future__ import annotations

from modules import builder, identity
from modules.guests.tests.test_guests import CATALOG, _access, _add
from modules.triggers.tests.test_form_trigger import _form, _token
from modules.triggers.tests.test_triggers import INPUTS, _setup

HEADER = "X-XBPM-Guest"


async def _service(client, container) -> dict:
    pid = await _setup(client, container, {"kind": "manual"}, INPUTS)
    return await _form(client, pid, name="Wizyta", access="guest")


async def test_form_is_filled_with_chosen_guest_data_only(client, container):
    service = await _service(client, container)
    token = _token(service)
    guest = await _add(client, service["id"], language="pl")
    assert (await _access(client, service["id"], prefill={"osoba": "name"})).status_code == 200
    login = await client.post(
        f"/api/public-forms/{token}/guest/login",
        json={"email": "anna@firma.test", "code": guest["code"]},
    )
    head = {HEADER: login.json()["token"]}
    view = (await client.get(f"/api/public-forms/{token}", headers=head)).json()
    assert view["values"] == {"osoba": "Anna"}
    unknown = await _access(client, service["id"], prefill={"osoba": "pesel"})
    assert unknown.status_code == 422


async def test_builder_access_keeps_people_and_returns_no_guests(client, container):
    service = await _service(client, container)
    person = (await client.post(f"{CATALOG}/people", json={"email": "a@firma.test"})).json()["id"]
    assert (await _access(client, service["id"], people=[person])).status_code == 200
    group = (await client.post(f"{CATALOG}/groups", json={"name": "Pacjenci"})).json()["id"]
    me = (await client.get("/api/me")).json()
    async with container.db.sessionmaker() as s:
        actor = await identity.principal_for(s, await s.get(identity.User, me["id"]))
        changes = {"group_ids": [group], "prefill": {"osoba": "email"}}
        saved = await builder.GUEST_SOURCE[0](s, actor, service["id"], changes)
        await s.commit()
    assert saved == {"groups": [group], "prefill": {"osoba": "email"}}
    access = (await client.get(f"/api/guests/trigger/{service['id']}")).json()["access"]
    assert access["people"] == [person]
