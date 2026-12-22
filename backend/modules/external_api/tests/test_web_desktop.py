# SPDX-License-Identifier: LicenseRef-ABPM
"""XBPM Desktop jako PWA: strona pod adresem samego XBPM jest adresem zwrotnym, obcy adres nie przechodzi."""

from __future__ import annotations

import pytest

from modules.external_api.tests.helpers import CHALLENGE, VERIFIER, bearer, enable, query_of

WEB = {"client_id": "xbpm-desktop-web"}


def _body(uri: str, **over: object) -> dict[str, object]:
    return {
        "response_type": "code",
        "scope": "processes.read runs.start runs.read",
        "state": "stan-123",
        "code_challenge": CHALLENGE,
        "code_challenge_method": "S256",
        "redirect_uri": uri,
        **WEB,
        **over,
    }


async def test_web_desktop_signs_in_on_xbpm_own_origin(client):
    await enable(client)
    own = str(client.base_url).rstrip("/") + "/desktop/"
    r = await client.post("/api/ext/oauth/authorize", json=_body(own, approve=True))
    assert r.status_code == 200, r.text
    url = r.json()["redirect"]
    assert url.startswith(own + "?")
    t = await client.post(
        "/api/ext/oauth/token",
        data={
            "grant_type": "authorization_code",
            "code": query_of(url)["code"],
            "code_verifier": VERIFIER,
            "redirect_uri": own,
            "client_id": "xbpm-desktop-web",
        },
    )
    assert t.status_code == 200, t.text
    me = await client.get("/api/ext/v1/me", headers=bearer(t.json()))
    assert me.status_code == 200, me.text


@pytest.mark.parametrize(
    "uri",
    [
        "https://obca.example.com/desktop/",
        "{own}/inna/",
        "{own}/desktop/?x=1",
        "{own}/desktop/#x",
        "http://127.0.0.1:5000/callback",
        "pl.calibrum.xbpm:/oauth",
    ],
)
async def test_web_desktop_refuses_other_addresses(client, uri):
    await enable(client)
    uri = uri.format(own=str(client.base_url).rstrip("/"))
    r = await client.post("/api/ext/oauth/request", json=_body(uri))
    assert r.status_code == 400, r.text


BRIDGE = "https://most.example.com"


async def test_web_desktop_on_bridge_needs_admin_switch(client):
    """Strona na adresie mostu jest adresem zwrotnym i pytaniem mostu dopiero po włączeniu przełącznika."""
    await enable(
        client,
        **{
            "triggers.bridge_enabled": True,
            "triggers.bridge_url": BRIDGE,
            "external_api.bridge": True,
        },
    )
    page = BRIDGE + "/desktop/"
    assert (await client.get("/api/bridge/ext/desktop-web")).status_code == 404
    assert (await client.post("/api/ext/oauth/request", json=_body(page))).status_code == 400
    await enable(client, **{"external_api.desktop.web_bridge": True})
    assert (await client.get("/api/bridge/ext/desktop-web")).status_code == 204
    r = await client.post("/api/ext/oauth/authorize", json=_body(page, approve=True))
    assert r.status_code == 200, r.text
    assert r.json()["redirect"].startswith(page + "?")
    # most nie otwiera obcych adresów
    assert (
        await client.post("/api/ext/oauth/request", json=_body("https://obca.example.com/desktop/"))
    ).status_code == 400
