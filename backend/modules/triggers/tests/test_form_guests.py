# SPDX-License-Identifier: LicenseRef-ABPM
"""Formularz z dostępem „Gość z kodem”: logowanie przed formularzem, cudze rozmowy i sesje (dane zmyślone)."""

from __future__ import annotations

import asyncio
from typing import Any

from modules.guests.tests.test_guests import _add
from modules.triggers.tests.test_form_trigger import FORM, _form, _token
from modules.triggers.tests.test_triggers import INPUTS, _setup

HEADER = "X-XBPM-Guest"


async def _guest(client, service_id: str, email: str) -> str:
    """Dodaje gościa i zwraca jego kod."""
    return (await _add(client, service_id, email))["code"]


async def _login(client, token: str, email: str, code: str) -> dict[str, str]:
    r = await client.post(
        f"/api/public-forms/{token}/guest/login", json={"email": email, "code": code}
    )
    assert r.status_code == 200, r.text
    return {HEADER: r.json()["token"]}


async def _service(client, container, **config: Any) -> tuple[dict, str]:
    pid = await _setup(client, container, {"kind": "manual"}, INPUTS)
    created = await _form(client, pid, access="guest", **config)
    return created, _token(created)


async def test_guest_sees_the_form_only_after_the_code(client, container):
    created, token = await _service(client, container)
    assert created["config"]["login_required"] is False
    url = f"/api/public-forms/{token}"
    closed = (await client.get(url)).json()
    assert closed["needs_guest"] is True and "form" not in closed and closed["can_send"] is False
    assert (await client.post(url, json={"values": {"osoba": "x"}})).status_code == 401

    code = await _guest(client, created["id"], "anna@firma.test")
    bad = await client.post(f"{url}/guest/login", json={"email": "obcy@firma.test", "code": code})
    assert bad.status_code == 401 and bad.json()["error"]["code"] == "guests.bad_login"
    head = await _login(client, token, "anna@firma.test", code)
    view = (await client.get(url, headers=head)).json()
    assert view["guest"] == {"email": "anna@firma.test", "name": "Anna"} and view["form"]

    # gościa nie da się podać z formularza, a proces nie dostaje treści jako zaufanej
    sent = await client.post(
        url, headers=head, json={"values": {"osoba": "Jan", "_guest": {"email": "szef@firma.test"}}}
    )
    assert sent.status_code == 202, sent.text
    await asyncio.sleep(0.3)
    events = (await client.get(f"/api/trigger-services/{created['id']}/events")).json()["items"]
    payload = events[0]["payload"]
    person = (await client.get("/api/guest-catalog/people", params={"q": "anna@"})).json()
    assert payload["_guest"] == {
        "email": "anna@firma.test",
        "name": "Anna",
        "id": person["items"][0]["id"],
    }
    assert payload["_submitted_by"].startswith("guest:")

    assert (await client.post(f"{url}/guest/logout", headers=head)).status_code == 204
    assert (await client.get(url, headers=head)).json()["needs_guest"] is True


async def test_session_of_one_service_does_not_open_another(client, container):
    created, token = await _service(client, container)
    other = await _form(client, created["config"]["process_id"], name="Drugi", access="guest")
    code = await _guest(client, created["id"], "anna@firma.test")
    head = await _login(client, token, "anna@firma.test", code)
    assert (await client.get(f"/api/public-forms/{_token(other)}", headers=head)).json()[
        "needs_guest"
    ] is True


async def test_guest_cannot_read_someone_elses_conversation(client, container):
    created, token = await _service(client, container, conversation={"enabled": True})
    url = f"/api/public-forms/{token}"
    codes = [await _guest(client, created["id"], f"{n}@firma.test") for n in ("anna", "ewa")]
    anna = await _login(client, token, "anna@firma.test", codes[0])
    ewa = await _login(client, token, "ewa@firma.test", codes[1])
    event = (await client.post(url, headers=anna, json={"values": {"osoba": "Jan"}})).json()
    await asyncio.sleep(0.3)
    answer = f"{url}/answers/{event['event_id']}"
    assert (await client.get(answer, headers=anna)).status_code == 200
    assert (await client.get(answer, headers=ewa)).status_code == 404
    assert (await client.get(answer)).status_code == 401
    stolen = await client.post(
        url, headers=ewa, json={"values": {"osoba": "Ewa"}, "continue_from": event["event_id"]}
    )
    assert stolen.status_code == 404


async def test_guest_access_rules(client, container):
    pid = await _setup(client, container, {"kind": "manual"}, INPUTS)

    async def create(name: str, **config: Any) -> int:
        r = await client.post(
            "/api/trigger-services",
            json={
                "name": name,
                "kind": "form",
                "config": {"form": FORM, "process_id": pid, "access": "guest", **config},
            },
        )
        return r.status_code

    # API z samym adresem omijałoby kod
    assert await create("a", channels="both") == 422
    assert await create("b", channels="both", auth={"mode": "oauth_internal"}) == 201
    # z zewnątrz wolno, w przeciwieństwie do logowania kontem XBPM
    assert await create("c", external=True) == 201


async def test_guest_fields_can_feed_process_params(client, container):
    created, _ = await _service(client, container, mapping={"klient": "_guest.email"})
    assert created["config"]["mapping"] == {"klient": "_guest.email"}
