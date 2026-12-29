# SPDX-License-Identifier: LicenseRef-ABPM
"""Wyzwalacz „Formularz” wystawiony jako API (REST z opisem OpenAPI) i przez most (dane zmyślone)."""

from __future__ import annotations

import asyncio

from modules.triggers.tests.test_form_trigger import _form, _token
from modules.triggers.tests.test_triggers import INPUTS, _setup


async def _events(client, created: dict) -> list:
    await asyncio.sleep(0.3)
    return (await client.get(f"/api/trigger-services/{created['id']}/events")).json()["items"]


async def test_api_starts_the_process_and_has_openapi(client, container):
    pid = await _setup(client, container, {"kind": "manual"}, INPUTS)
    created = await _form(client, pid, channels="both")
    api = f"/api/form-api/{_token(created)}"
    spec = (await client.get(f"{api}/openapi.json")).json()
    body = spec["paths"][api]["post"]["requestBody"]["content"]["application/json"]["schema"]
    assert body["required"] == ["osoba"] and set(body["properties"]) == {"osoba", "opis"}
    assert "security" not in spec and pid not in str(spec)

    bad = await client.post(api, json={"opis": "x"})
    assert bad.status_code == 422 and bad.json()["error"]["issues"][0]["path"] == "values.osoba"
    assert (await client.post(api, content=b"[1]")).status_code == 422
    head = {"Idempotency-Key": "k1"}
    first = await client.post(api, json={"osoba": "Jan Testowy", "obce": 1}, headers=head)
    assert first.status_code == 202, first.text
    again = await client.post(api, json={"osoba": "Jan Testowy"}, headers=head)
    assert again.json()["duplicate"] is True
    events = await _events(client, created)
    assert [e["status"] for e in events] == ["done"] and "obce" not in events[0]["payload"]


async def test_only_chosen_channels_answer(client, container):
    pid = await _setup(client, container, {"kind": "manual"}, INPUTS)
    created = await _form(client, pid)  # bez wyboru = sam formularz
    token = _token(created)
    assert (await client.post(f"/api/form-api/{token}", json={})).status_code == 404
    assert (await client.get(f"/api/form-api/{token}/openapi.json")).status_code == 404
    cfg = {**created["config"], "channels": "api"}
    r = await client.put(
        f"/api/trigger-services/{created['id']}", json={"name": "Zgłoszenia", "config": cfg}
    )
    assert r.status_code == 200, r.text
    assert (await client.get(f"/api/public-forms/{token}")).status_code == 404
    assert (await client.post(f"/api/public-forms/{token}", json={"values": {}})).status_code == 404
    ok = await client.post(f"/api/form-api/{token}", json={"osoba": "Ewa"})
    assert ok.status_code == 202, ok.text


async def test_login_cannot_be_bypassed_by_api_or_bridge(client, container):
    pid = await _setup(client, container, {"kind": "manual"}, INPUTS)
    oauth = {"mode": "oauth_internal"}

    async def create(name: str, **config) -> int:
        r = await client.post(
            "/api/trigger-services",
            json={
                "name": name,
                "kind": "form",
                "config": {"form": created_form, "process_id": pid, **config},
            },
        )
        return r.status_code

    created_form = (await _form(client, pid))["config"]["form"]
    assert await create("a", channels="both", login_required=True) == 422
    assert await create("b", channels="form", login_required=True, external=True) == 422
    assert await create("c", channels="x") == 422
    r = await client.post(
        "/api/trigger-services",
        json={
            "name": "d",
            "kind": "form",
            "config": {
                "form": created_form,
                "process_id": pid,
                "channels": "both",
                "login_required": True,
                "auth": oauth,
            },
        },
    )
    assert r.status_code == 201, r.text
    api = f"/api/form-api/{_token(r.json())}"
    assert (await client.post(api, json={"osoba": "Ewa"})).status_code == 401
    spec = (await client.get(f"{api}/openapi.json")).json()
    assert spec["security"] == [{"bearer": []}]


async def test_bridge_reaches_only_external_form(client, container):
    r = await client.put("/api/settings/triggers.bridge_enabled", json={"value": True})
    assert r.status_code == 200, r.text
    pid = await _setup(client, container, {"kind": "manual"}, INPUTS)
    created = await _form(client, pid, channels="both")
    token = _token(created)
    page, api = f"/api/bridge/public-forms/{token}", f"/api/bridge/form-api/{token}"
    assert (await client.get(page)).status_code == 404
    assert (await client.post(api, json={"osoba": "Ewa"})).status_code == 404
    cfg = {**created["config"], "external": True}
    r = await client.put(
        f"/api/trigger-services/{created['id']}", json={"name": "Zgłoszenia", "config": cfg}
    )
    assert r.status_code == 200, r.text
    assert (await client.get(page)).status_code == 200
    assert (await client.get(f"{api}/openapi.json")).status_code == 200
    assert (await client.post(api, json={"osoba": "Ewa"})).status_code == 202


async def test_listed_page_may_call_the_api_from_a_browser(client, container):
    pid = await _setup(client, container, {"kind": "manual"}, INPUTS)
    created = await _form(client, pid, channels="both")
    bad = {**created["config"], "origins": "https://portal.przyklad.pl/zgloszenia"}
    r = await client.put(
        f"/api/trigger-services/{created['id']}", json={"name": "Z", "config": bad}
    )
    assert r.status_code == 422 and r.json()["error"]["code"] == "triggers.form_origins"
    cfg = {**created["config"], "origins": "https://Portal.przyklad.pl/  http://localhost:5300"}
    r = await client.put(
        f"/api/trigger-services/{created['id']}", json={"name": "Z", "config": cfg}
    )
    assert r.status_code == 200, r.text
    assert r.json()["config"]["origins"] == ["https://portal.przyklad.pl", "http://localhost:5300"]
    api = f"/api/form-api/{_token(created)}"
    ask = {"Origin": "https://portal.przyklad.pl", "Access-Control-Request-Method": "POST"}
    pre = await client.options(api, headers=ask)
    assert pre.status_code == 204
    assert pre.headers["access-control-allow-origin"] == "https://portal.przyklad.pl"
    assert "Idempotency-Key" in pre.headers["access-control-allow-headers"]
    other = await client.options(api, headers={**ask, "Origin": "https://obca.przyklad.pl"})
    assert "access-control-allow-origin" not in other.headers
    head = {"Origin": "https://portal.przyklad.pl"}
    sent = await client.post(api, json={"osoba": "Ewa"}, headers=head)
    assert sent.status_code == 202
    assert sent.headers["access-control-allow-origin"] == "https://portal.przyklad.pl"
    wrong = await client.post(api, json={"opis": "x"}, headers=head)
    assert wrong.status_code == 422
    assert wrong.headers["access-control-allow-origin"] == "https://portal.przyklad.pl"
    spec = await client.get(f"{api}/openapi.json", headers=head)
    assert spec.headers["access-control-allow-origin"] == "https://portal.przyklad.pl"


async def test_api_uses_own_json_names(client, container):
    pid = await _setup(client, container, {"kind": "manual"}, INPUTS)
    names = {"osoba": "customerName", "brak": "x"}
    created = await _form(client, pid, channels="both", json_keys=names)
    assert created["config"]["json_keys"] == {"osoba": "customerName"}
    api = f"/api/form-api/{_token(created)}"
    spec = (await client.get(f"{api}/openapi.json")).json()
    body = spec["paths"][api]["post"]["requestBody"]["content"]["application/json"]["schema"]
    assert body["required"] == ["customerName"]
    assert set(body["properties"]) == {"customerName", "opis"}
    bad = await client.post(api, json={"osoba": "Ewa"})
    assert bad.status_code == 422
    assert bad.json()["error"]["issues"][0]["path"] == "values.customerName"
    assert (await client.post(api, json={"customerName": "Ewa"})).status_code == 202
    events = await _events(client, created)
    assert events[0]["payload"]["osoba"] == "Ewa"
    cfg = {**created["config"], "json_keys": {"osoba": "opis"}}
    r = await client.put(
        f"/api/trigger-services/{created['id']}", json={"name": "Z", "config": cfg}
    )
    assert r.status_code == 422 and r.json()["error"]["code"] == "triggers.form_json_keys"
