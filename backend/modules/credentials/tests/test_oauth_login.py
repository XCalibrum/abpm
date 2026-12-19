# SPDX-License-Identifier: LicenseRef-ABPM
from __future__ import annotations

import base64
import hashlib
from typing import Any
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest

from app.core.errors import DomainError

ORIGIN = "http://xbpm.example:5180"
CALLBACK = ORIGIN + "/api/credentials/oauth/callback"
RESOURCE = "https://crm.example/mcp"
ISSUER = "https://login.example"


class Provider:
    """Atrapa systemu i jego serwera logowania."""

    def __init__(self, *, registration: bool = True) -> None:
        self.registration = registration
        self.registered = 0
        self.tokens: list[dict[str, str]] = []
        self.refuse = False
        #: False: jak Salesforce, bez ``expires_in`` i bez nowego tokenu odświeżania przy odświeżeniu
        self.expires = True

    def __call__(self, request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url == RESOURCE:
            meta = "https://crm.example/.well-known/oauth-protected-resource"
            return httpx.Response(
                401, headers={"WWW-Authenticate": f'Bearer resource_metadata="{meta}"'}
            )
        if url == "https://crm.example/.well-known/oauth-protected-resource":
            return httpx.Response(
                200, json={"resource": RESOURCE, "authorization_servers": [ISSUER]}
            )
        if url == f"{ISSUER}/.well-known/oauth-authorization-server":
            body: dict[str, Any] = {
                "authorization_endpoint": f"{ISSUER}/authorize",
                "token_endpoint": f"{ISSUER}/token",
                "scopes_supported": ["offline_access"],
            }
            if self.registration:
                body["registration_endpoint"] = f"{ISSUER}/register"
            return httpx.Response(200, json=body)
        if url == f"{ISSUER}/register":
            self.registered += 1
            return httpx.Response(
                201, json={"client_id": "xbpm-1", "token_endpoint_auth_method": "none"}
            )
        if url == f"{ISSUER}/token":
            form = dict(httpx.QueryParams(request.content.decode()))
            self.tokens.append(form)
            if self.refuse:
                return httpx.Response(400, json={"error": "invalid_grant"})
            number = len(self.tokens)
            if not self.expires:
                body = {"access_token": f"access-{number}"}
                if form["grant_type"] == "authorization_code":
                    body["refresh_token"] = f"refresh-{number}"
                return httpx.Response(200, json=body)
            return httpx.Response(
                200,
                json={
                    "access_token": f"access-{number}",
                    "refresh_token": f"refresh-{number}",
                    # pierwszy token od razu po terminie, żeby sprawdzić odświeżanie
                    "expires_in": 1 if number == 1 else 3600,
                },
            )
        return httpx.Response(404)


@pytest.fixture
def provider(container):
    fake = Provider()
    container.http._transport = httpx.MockTransport(fake)
    return fake


async def _start(client, **body: str) -> httpx.Response:
    return await client.post(
        "/api/credentials/oauth/start",
        json={"origin": ORIGIN, "name": "CRM", "url": RESOURCE, **body},
    )


async def _login(client) -> tuple[dict[str, list[str]], str]:
    started = await _start(client)
    assert started.status_code == 200, started.text
    query = parse_qs(urlsplit(started.json()["authorize_url"]).query)
    back = await client.get(
        "/api/credentials/oauth/callback", params={"state": query["state"][0], "code": "kod"}
    )
    assert back.status_code == 303
    return query, back.headers["location"]


async def test_login_from_address_alone_creates_credential(client, container, provider):
    query, location = await _login(client)
    assert provider.registered == 1
    assert query["client_id"] == ["xbpm-1"] and query["redirect_uri"] == [CALLBACK]
    assert query["resource"] == [RESOURCE] and query["scope"] == ["offline_access"]
    exchange = provider.tokens[0]
    digest = hashlib.sha256(exchange["code_verifier"].encode()).digest()
    assert query["code_challenge"] == [base64.urlsafe_b64encode(digest).decode().rstrip("=")]
    assert location.endswith("?oauth=connected")

    listing = await client.get("/api/credentials")
    item = listing.json()["items"][0]
    assert item["kind"] == "oauth2_browser" and item["meta"]["resource_url"] == RESOURCE
    assert "access-1" not in listing.text and "refresh-1" not in listing.text
    # stan działa tylko raz
    again = await client.get(
        "/api/credentials/oauth/callback", params={"state": query["state"][0], "code": "kod"}
    )
    assert again.headers["location"].endswith("oauth=expired") and len(provider.tokens) == 1

    fresh = await container.credentials.resolve(item["id"])
    assert fresh.secret["access_token"] == "access-2"
    assert provider.tokens[1]["grant_type"] == "refresh_token"
    assert provider.tokens[1]["refresh_token"] == "refresh-1"
    # nowy token zapisany: kolejne użycie nie pyta serwera
    assert (await container.credentials.resolve(item["id"])).secret["access_token"] == "access-2"
    assert len(provider.tokens) == 2


async def test_rejected_refresh_asks_to_log_in_again_and_reconnect_keeps_client(
    client, container, provider
):
    _, location = await _login(client)
    cred_id = urlsplit(location).path.rsplit("/", 1)[1]
    provider.refuse = True
    with pytest.raises(DomainError) as exc:
        await container.credentials.resolve(cred_id)
    assert exc.value.code == "credential.oauth_expired"

    provider.refuse = False
    started = await client.post(f"/api/credentials/{cred_id}/oauth/start", json={"origin": ORIGIN})
    query = parse_qs(urlsplit(started.json()["authorize_url"]).query)
    back = await client.get(
        "/api/credentials/oauth/callback", params={"state": query["state"][0], "code": "kod"}
    )
    assert back.headers["location"].endswith(f"{cred_id}?oauth=connected")
    assert provider.registered == 1
    assert (await container.credentials.resolve(cred_id)).secret["access_token"] == "access-3"


async def test_server_without_registration_asks_for_client_id(client, provider):
    provider.registration = False
    r = await _start(client)
    assert r.status_code == 400
    assert r.json()["error"]["code"] == "credential.oauth_client_required"
    assert CALLBACK in r.json()["error"]["message"]
    assert (await _start(client, client_id="reczny")).status_code == 200


async def test_unknown_server_and_script_address_are_refused(client, provider):
    r = await _start(client, url="https://nic.example")
    assert r.json()["error"]["code"] == "credential.oauth_discovery"
    r = await _start(
        client,
        url="https://nic.example",
        authorization_url="javascript:alert(1)",
        token_url="https://nic.example/token",
    )
    assert r.json()["error"]["code"] == "credential.oauth_discovery"
    r = await _start(client, origin="javascript:x")
    assert r.json()["error"]["code"] == "credential.oauth_origin"


async def test_own_app_needs_only_urls_and_client(client, provider):
    started = await client.post(
        "/api/credentials/oauth/start",
        json={
            "origin": ORIGIN,
            "name": "Meta Ads",
            "authorization_url": f"{ISSUER}/authorize",
            "token_url": f"{ISSUER}/token",
            "client_id": "app-1",
            "client_secret": "tajne",
        },
    )
    assert started.status_code == 200, started.text
    query = parse_qs(urlsplit(started.json()["authorize_url"]).query)
    assert query["client_id"] == ["app-1"] and provider.registered == 0
    without = await client.post(
        "/api/credentials/oauth/start",
        json={"origin": ORIGIN, "name": "Bez adresów", "client_id": "app-1"},
    )
    assert without.status_code == 400


async def test_token_without_lifetime_is_refreshed_ahead_and_keeps_refresh_token(
    client, container, provider, monkeypatch
):
    """Salesforce nie podaje ``expires_in``: zakładamy krótki czas życia, a odświeżenie zostawia stary token odświeżania."""
    import time

    from modules.credentials import oauth_login

    provider.expires = False
    await _login(client)
    item = (await client.get("/api/credentials")).json()["items"][0]
    assert (await container.credentials.resolve(item["id"])).secret["access_token"] == "access-1"
    assert len(provider.tokens) == 1

    later = time.time() + oauth_login.ASSUMED_LIFETIME + 5
    monkeypatch.setattr(time, "time", lambda: later)
    fresh = await container.credentials.resolve(item["id"])
    assert fresh.secret["access_token"] == "access-2"
    assert provider.tokens[1]["refresh_token"] == "refresh-1"
    assert fresh.secret["refresh_token"] == "refresh-1"
    assert int(fresh.secret["expires_at"]) > later


async def test_disconnect_removes_tokens_keeps_client_and_reconnect_restores(
    client, container, provider
):
    _, location = await _login(client)
    cred_id = urlsplit(location).path.rsplit("/", 1)[1]
    assert (await client.get(f"/api/credentials/{cred_id}")).json()["connected"] is True

    off = await client.post(f"/api/credentials/{cred_id}/oauth/disconnect")
    assert off.status_code == 200, off.text
    assert off.json()["connected"] is False and off.json()["has_secret"] is True
    assert "access-" not in off.text and "refresh-" not in off.text
    with pytest.raises(DomainError) as exc:
        await container.credentials.resolve(cred_id)
    assert exc.value.code == "credential.oauth_expired"
    # zmiana samych adresów działa także bez tokenu
    meta = (await client.get(f"/api/credentials/{cred_id}")).json()["meta"]
    assert (
        await client.put(f"/api/credentials/{cred_id}/secret", json={"secret": {}, "meta": meta})
    ).status_code == 200

    started = await client.post(f"/api/credentials/{cred_id}/oauth/start", json={"origin": ORIGIN})
    query = parse_qs(urlsplit(started.json()["authorize_url"]).query)
    back = await client.get(
        "/api/credentials/oauth/callback", params={"state": query["state"][0], "code": "kod"}
    )
    assert back.headers["location"].endswith(f"{cred_id}?oauth=connected")
    assert provider.registered == 1  # klient zostaje
    assert (await client.get(f"/api/credentials/{cred_id}")).json()["connected"] is True


async def test_disconnect_refused_for_other_kinds(client):
    made = await client.post(
        "/api/credentials", json={"name": "Token", "kind": "bearer", "secret": {"token": "x"}}
    )
    assert made.status_code == 201, made.text
    refused = await client.post(f"/api/credentials/{made.json()['id']}/oauth/disconnect")
    assert refused.status_code == 422 or refused.status_code == 400
