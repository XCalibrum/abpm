# SPDX-License-Identifier: LicenseRef-ABPM
"""CORS publicznych tras stron dla paczki wgranej na serwer właściciela: tylko adresy z listy publikacji."""

# ruff: noqa: F811
from __future__ import annotations

from modules.pages.tests.test_public import _enable, _fresh_limits, _url, clinic  # noqa: F401

SITE = "https://firma.pl"
ALLOW = "access-control-allow-origin"


async def _preflight(client, path: str, origin: str):
    headers = {"Origin": origin, "Access-Control-Request-Method": "POST"}
    return await client.options(path, headers=headers)


async def test_only_listed_sites_get_cors_without_cookies(client, clinic):
    token = await _enable(client, clinic["root"], origins=[SITE])
    path = f"/api/public-pages/{token}"
    r = await client.get(path, headers={"Origin": SITE})
    assert r.status_code == 200 and r.headers[ALLOW] == SITE
    assert "access-control-allow-credentials" not in r.headers
    other = await client.get(path, headers={"Origin": "https://obcy.example"})
    assert ALLOW not in other.headers
    assert ALLOW not in (await client.get(path, headers={"Origin": "null"})).headers

    write = _url(token, clinic["detail"], "rezerwacja", "form")
    r = await _preflight(client, write, SITE)
    assert r.status_code == 204 and r.headers[ALLOW] == SITE
    assert "POST" in r.headers["access-control-allow-methods"]
    assert ALLOW not in (await _preflight(client, write, "https://obcy.example")).headers

    # pozostałe trasy aplikacji dalej nie dają zgody tej stronie
    assert ALLOW not in (await client.get("/api/pages", headers={"Origin": SITE})).headers

    photo = await client.get(_url(token, clinic["root"], "lista", f"media/{clinic['anna']}"))
    assert photo.status_code == 200, photo.text
    assert photo.headers["cross-origin-resource-policy"] == "cross-origin"


async def test_disabled_login_and_bridge_give_no_cors(client, clinic):
    token = await _enable(client, clinic["root"], origins=[SITE])
    bridged = f"/api/bridge/public-pages/{token}"
    # most wyłączony
    assert ALLOW not in (await client.get(bridged, headers={"Origin": SITE})).headers
    assert (
        await client.put("/api/settings/triggers.bridge_enabled", json={"value": True})
    ).is_success
    # publikacja nie jest dostępna przez most
    assert ALLOW not in (await client.get(bridged, headers={"Origin": SITE})).headers
    token = await _enable(client, clinic["root"], origins=[SITE], external=True)
    bridged = f"/api/bridge/public-pages/{token}"
    assert (await client.get(bridged, headers={"Origin": SITE})).headers[ALLOW] == SITE
    assert (await _preflight(client, bridged, SITE)).headers[ALLOW] == SITE

    for extra in ({"login_required": True}, {"enabled": False}):
        token = await _enable(client, clinic["root"], origins=[SITE], **extra)
        path = f"/api/public-pages/{token}"
        assert ALLOW not in (await client.get(path, headers={"Origin": SITE})).headers
        assert ALLOW not in (await _preflight(client, path, SITE)).headers
