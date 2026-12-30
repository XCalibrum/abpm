# SPDX-License-Identifier: LicenseRef-ABPM
"""Strona „Gość z kodem”: logowanie przed stroną, tylko własne rekordy i brak sesji (dane zmyślone)."""

from __future__ import annotations

from typing import Any

import pytest

from modules.guests.tests.test_guests import _access, _sync

HEADER = "X-XBPM-Guest"


async def _object(client, name: str, fields: list[dict[str, Any]]) -> str:
    r = await client.post("/api/objects", json={"name": name, "fields": fields})
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _record(client, obj: str, **data: Any) -> str:
    r = await client.post(f"/api/objects/{obj}/records", json={"data": data})
    assert r.status_code == 201, r.text
    return r.json()["id"]


@pytest.fixture
async def site(client) -> dict[str, Any]:
    patient = await _object(
        client,
        "Pacjent",
        [{"label": "Nazwisko", "type": "text"}, {"label": "Poczta", "type": "text"}],
    )
    visit = await _object(
        client,
        "Wizyta",
        [
            {"label": "Temat", "type": "text", "required": True},
            {"label": "Pacjent", "type": "reference", "ref_object": patient, "filterable": True},
        ],
    )
    anna = await _record(client, patient, nazwisko="Anna", poczta="anna@firma.test")
    ewa = await _record(client, patient, nazwisko="Ewa", poczta="ewa@firma.test")
    await _record(client, visit, temat="Kontrola Anny", pacjent=anna)
    await _record(client, visit, temat="Kontrola Ewy", pacjent=ewa)
    mine = {"op": "and", "items": [{"field": "pacjent", "op": "eq", "value": "param:_guest"}]}
    components = [
        {"id": "moje", "type": "table", "object_id": visit, "columns": ["temat"], "filters": mine},
        {
            "id": "nowa",
            "type": "form",
            "object_id": visit,
            "form_mode": "create",
            "columns": ["temat"],
            "prefill": [{"field": "pacjent", "param": "_guest"}],
        },
    ]
    r = await client.post("/api/pages", json={"name": "Moje wizyty", "components": components})
    assert r.status_code == 201, r.text
    page = r.json()["id"]
    r = await client.post(
        "/api/trigger-services",
        json={"name": "Strona wizyt", "kind": "page", "config": {"page_id": page}},
    )
    assert r.status_code == 201, r.text
    service = r.json()["id"]
    view = (await client.get(f"/api/trigger-services/{service}/public")).json()
    grants = {
        c["id"]: {"fp": c["fp"], "actions": c["actions"]}
        for row in view["pages"]
        for c in row["components"]
        if not c["blocked"]
    }
    saved = await client.put(
        f"/api/trigger-services/{service}/public",
        json={"enabled": True, "guest_required": True, "pages": {page: grants}},
    )
    assert saved.status_code == 200, saved.text
    group = await client.post(
        "/api/guest-catalog/groups",
        json={
            "name": "Pacjenci",
            "kind": "records",
            "source": {"object_id": patient, "email_field": "poczta", "name_field": "nazwisko"},
        },
    )
    assert group.status_code == 201, group.text
    r = await _access(client, service, groups=[group.json()["id"]])
    assert r.status_code == 200, r.text
    assert await _sync(client, service) == 2
    codes = {
        g["email"]: g["code"]
        for g in (await client.get(f"/api/guests/trigger/{service}")).json()["items"]
    }
    token = saved.json()["path"].rsplit("/", 1)[-1]
    return {
        "page": page,
        "service": service,
        "visit": visit,
        "codes": codes,
        "url": f"/api/public-pages/{token}",
        "anna": anna,
        "ewa": ewa,
    }


async def _login(client, site: dict[str, Any], email: str) -> dict[str, str]:
    r = await client.post(
        f"{site['url']}/guest/login", json={"email": email, "code": site["codes"][email]}
    )
    assert r.status_code == 200, r.text
    return {HEADER: r.json()["token"]}


def _part(site: dict[str, Any], component: str, tail: str) -> str:
    return f"{site['url']}/pages/{site['page']}/components/{component}{tail}"


async def test_guest_page_shows_and_creates_only_own_records(client, site):
    closed = (await client.get(site["url"])).json()
    assert closed["needs_guest"] is True and "page" not in closed
    assert (await client.get(_part(site, "moje", "/data"))).status_code == 401

    head = await _login(client, site, "anna@firma.test")
    view = (await client.get(site["url"], headers=head)).json()
    assert view["guest"] == {"email": "anna@firma.test", "name": "Anna"} and view["page"]
    # podany w adresie cudzy identyfikator nic nie zmienia
    forged = f'{{"_guest": "{site["ewa"]}"}}'
    rows = (
        await client.get(_part(site, "moje", "/data"), headers=head, params={"params": forged})
    ).json()
    assert [r["temat"] for r in rows["rows"]] == ["Kontrola Anny"]

    r = await client.post(
        _part(site, "nowa", "/form"), headers=head, json={"data": {"temat": "Nowa wizyta"}}
    )
    assert r.status_code == 201, r.text
    all_rows = (await client.get(f"/api/objects/{site['visit']}/records")).json()["items"]
    made = next(x for x in all_rows if x["data"]["temat"] == "Nowa wizyta")
    assert made["data"]["pacjent"] == site["anna"]


async def test_without_guest_access_own_records_filter_shows_nothing(client, site):
    view = (await client.get(f"/api/trigger-services/{site['service']}/public")).json()
    grants = {
        c["id"]: {"fp": c["fp"], "actions": c["actions"]}
        for row in view["pages"]
        for c in row["components"]
        if not c["blocked"]
    }
    r = await client.put(
        f"/api/trigger-services/{site['service']}/public",
        json={"enabled": True, "pages": {site["page"]: grants}},
    )
    assert r.status_code == 200, r.text
    rows = (await client.get(_part(site, "moje", "/data"))).json()
    assert rows["rows"] == [] and rows["total"] == 0
    both = await client.put(
        f"/api/trigger-services/{site['service']}/public",
        json={"enabled": True, "guest_required": True, "login_required": True, "pages": {}},
    )
    assert both.status_code == 422
