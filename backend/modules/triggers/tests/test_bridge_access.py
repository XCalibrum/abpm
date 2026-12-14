# SPDX-License-Identifier: LicenseRef-ABPM
"""Ścieżki mostu (``/api/bridge/…``): wpuszczają tylko usługi dostępne z zewnątrz."""

from __future__ import annotations

import pytest


async def _set_bridge(client, enabled: bool, url: str = "") -> None:
    for key, value in (("triggers.bridge_enabled", enabled), ("triggers.bridge_url", url)):
        r = await client.put(f"/api/settings/{key}", json={"value": value})
        assert r.status_code == 200, r.text


@pytest.fixture(autouse=True)
async def bridge_on(client) -> None:
    await _set_bridge(client, True)


async def _create(client, name: str, config: dict, kind: str = "webhook") -> dict:
    r = await client.post(
        "/api/trigger-services",
        json={"name": name, "kind": kind, "event_name": "zdarzenie", "config": config},
    )
    assert r.status_code == 201, r.text
    return r.json()


def _outside(path: str) -> str:
    return path.replace("/api/", "/api/bridge/", 1)


async def test_only_external_service_is_reachable_from_outside(client):
    inner = await _create(client, "Wewnętrzna", {})
    outer = await _create(client, "Sklep", {"external": True})
    assert outer["config"]["external"] is True and "external" not in inner["config"]
    assert (await client.post(_outside(inner["hook_path"]), json={})).status_code == 404
    assert (await client.post(_outside(outer["hook_path"]), json={"a": 1})).status_code == 202
    assert (await client.post(inner["hook_path"], json={})).status_code == 202
    events = (await client.get(f"/api/trigger-services/{inner['id']}/events")).json()
    assert events["total"] == 1  # odbicie z zewnątrz nie zostawia śladu, jak nieznany adres


async def test_address_confirmation_and_soap_follow_the_same_rule(client):
    verify = {"challenge_param": "c", "token_param": "t", "token": "moje"}
    inner = await _create(client, "A", {"verify": verify})
    outer = await _create(client, "B", {"verify": verify, "external": True})
    query = {"t": "moje", "c": "42"}
    assert (await client.get(_outside(inner["hook_path"]), params=query)).status_code == 404
    assert (await client.get(_outside(outer["hook_path"]), params=query)).text == "42"

    soap = await _create(client, "C", {}, "soap")
    r = await client.post(_outside(soap["hook_path"]), content=b"<x/>")
    assert r.status_code == 404
    opened = await client.put(
        f"/api/trigger-services/{soap['id']}",
        json={"name": "C", "event_name": "zdarzenie", "config": {"external": True}},
    )
    assert opened.status_code == 200, opened.text
    r = await client.post(_outside(soap["hook_path"]), content=b"<x/>")
    assert r.status_code == 422  # doszło do odbiornika, koperta jest zła


async def test_token_is_issued_outside_only_for_external_service(client):
    auth = {"mode": "oauth_internal"}
    inner = await _create(client, "A", {"auth": auth})
    outer = await _create(client, "B", {"auth": auth, "external": True})

    async def token(service: dict, path: str) -> tuple[int, str]:
        made = await client.post(
            f"/api/trigger-services/{service['id']}/clients", json={"name": path}
        )
        r = await client.post(
            path,
            data={
                "grant_type": "client_credentials",
                "client_id": made.json()["client_id"],
                "client_secret": made.json()["client_secret"],
            },
        )
        return r.status_code, r.json().get("access_token", "")

    assert (await token(inner, "/api/bridge/oauth/token"))[0] == 401
    status, value = await token(outer, "/api/bridge/oauth/token")
    assert status == 200
    r = await client.post(
        _outside(outer["hook_path"]), json={}, headers={"Authorization": f"Bearer {value}"}
    )
    assert r.status_code == 202
    assert (await client.post(_outside(outer["hook_path"]), json={})).status_code == 401
    assert (await client.get("/api/bridge/oauth/jwks")).json()["keys"]


async def test_bridge_prefix_has_no_management_api(client):
    assert (await client.get("/api/bridge/trigger-services")).status_code == 404


async def test_disabled_bridge_lets_nothing_in_and_shows_no_address(client, container):
    outer = await _create(client, "B", {"external": True})
    container.settings.bridge_public_url = "https://hooks.firma.pl"
    await _set_bridge(client, False)
    assert (await client.post(_outside(outer["hook_path"]), json={})).status_code == 404
    assert (await client.get("/api/bridge/oauth/jwks")).status_code == 404
    assert (await client.post(outer["hook_path"], json={})).status_code == 202
    status = (await client.get("/api/trigger-services/bridge")).json()
    assert status == {"enabled": False, "public_url": None}
    shown = (await client.get(f"/api/trigger-services/{outer['id']}/token")).json()
    assert shown["public_base"] is None and shown["external"] is True


async def test_address_from_settings_wins_over_environment(client, container):
    container.settings.bridge_public_url = "https://env.firma.pl"
    await _set_bridge(client, True, "https://hooks.firma.pl/")
    status = (await client.get("/api/trigger-services/bridge")).json()
    assert status == {"enabled": True, "public_url": "https://hooks.firma.pl"}


async def test_public_address_of_the_bridge_is_shown(client, container):
    outer = await _create(client, "B", {"external": True})
    assert outer["public_base"] is None
    container.settings.bridge_public_url = "https://hooks.firma.pl"
    shown = (await client.get(f"/api/trigger-services/{outer['id']}/token")).json()
    assert shown["public_base"] == "https://hooks.firma.pl"
