# SPDX-License-Identifier: LicenseRef-ABPM
from __future__ import annotations

import base64
import json
import time

import httpx
import jwt
from cryptography.hazmat.primitives.asymmetric import rsa

from app.core.outbound import HttpFactory

ISSUER = "https://idp.example.com/"
AUDIENCE = "abpm-hooks"
JWKS_URL = "https://idp.example.com/keys"


def _make_key(kid: str):
    private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    jwk = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(private.public_key()))
    jwk.update({"kid": kid, "alg": "RS256", "use": "sig"})
    return private, jwk


class _Idp:
    def __init__(self) -> None:
        self.private, jwk = _make_key("k1")
        self.keys = [jwk]
        self.fetches = 0

    def handler(self, request: httpx.Request) -> httpx.Response:
        if str(request.url) == JWKS_URL:
            self.fetches += 1
            return httpx.Response(200, json={"keys": self.keys})
        if str(request.url).endswith("/.well-known/openid-configuration"):
            return httpx.Response(200, json={"jwks_uri": JWKS_URL})
        return httpx.Response(404)

    def token(self, *, kid: str = "k1", key=None, **claims) -> str:
        body = {
            "iss": ISSUER,
            "aud": AUDIENCE,
            "exp": int(time.time()) + 300,
            "scope": "events:write",
            **claims,
        }
        return jwt.encode(body, key or self.private, algorithm="RS256", headers={"kid": kid})


async def _setup(client, container, **auth) -> tuple[dict, _Idp]:
    idp = _Idp()
    container.triggers.verifier.http = HttpFactory(transport=httpx.MockTransport(idp.handler))
    config = {
        "auth": {
            "mode": "oauth_external",
            "issuer": ISSUER,
            "audience": AUDIENCE,
            "jwks_url": JWKS_URL,
            **auth,
        }
    }
    r = await client.post(
        "/api/trigger-services",
        json={"name": "Chat", "kind": "webhook", "event_name": "czat", "config": config},
    )
    assert r.status_code == 201, r.text
    return r.json(), idp


def _bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def test_default_mode_is_token_only(client):
    r = await client.post(
        "/api/trigger-services", json={"name": "Stary", "kind": "webhook", "event_name": "x"}
    )
    assert r.json()["config"] == {"auth": {"mode": "token"}}
    assert (await client.post(r.json()["hook_path"], json={})).status_code == 202


async def test_valid_token_is_accepted(client, container):
    hook, idp = await _setup(client, container, scopes=["events:write"])
    r = await client.post(hook["hook_path"], json={"a": 1}, headers=_bearer(idp.token()))
    assert r.status_code == 202, r.text


async def test_missing_or_malformed_header_is_401_with_rejected_trace(client, container):
    hook, _idp = await _setup(client, container)
    for headers in ({}, {"Authorization": "Basic abc"}, {"Authorization": "Bearer "}):
        r = await client.post(hook["hook_path"], json={}, headers=headers)
        assert r.status_code == 401 and r.headers["www-authenticate"] == "Bearer"
    events = (await client.get(f"/api/trigger-services/{hook['id']}/events")).json()
    assert [e["status"] for e in events["items"]] == ["rejected"] * 3 and events["total"] == 3
    assert all(e["runs"] == [] and "autoryzacji" in e["error"] for e in events["items"])


async def test_rejects_bad_tokens(client, container):
    hook, idp = await _setup(client, container, scopes=["events:write"])
    other, _ = _make_key("k1")
    bad = {
        "foreign signature": idp.token(key=other),
        "expired": idp.token(exp=int(time.time()) - 600),
        "wrong audience": idp.token(aud="inna"),
        "wrong issuer": idp.token(iss="https://zly.example.com/"),
        "missing scope": idp.token(scope="read"),
        "unknown kid": idp.token(kid="nieznany"),
    }
    for name, token in bad.items():
        r = await client.post(hook["hook_path"], json={}, headers=_bearer(token))
        assert r.status_code == 401, name
        assert "Brak autoryzacji" in r.text and "audience" not in r.text, name


async def test_alg_none_and_hmac_are_rejected(client, container):
    hook, _idp = await _setup(client, container)
    header = base64.urlsafe_b64encode(b'{"alg":"none","kid":"k1"}').rstrip(b"=").decode()
    claims = {"iss": ISSUER, "aud": AUDIENCE, "exp": int(time.time()) + 300}
    payload = base64.urlsafe_b64encode(json.dumps(claims).encode()).rstrip(b"=").decode()
    none_token = f"{header}.{payload}."
    hs = jwt.encode(claims, "x" * 32, algorithm="HS256", headers={"kid": "k1"})
    for token in (none_token, hs, "to-nie-jwt"):
        r = await client.post(hook["hook_path"], json={}, headers=_bearer(token))
        assert r.status_code == 401


async def test_key_rotation_refetches_jwks(client, container):
    hook, idp = await _setup(client, container)
    assert (
        await client.post(hook["hook_path"], json={}, headers=_bearer(idp.token()))
    ).status_code == 202
    assert idp.fetches == 1
    # IdP wymienia klucz; nowy kid wymusza odświeżenie (po minimalnym odstępie)
    new_private, new_jwk = _make_key("k2")
    idp.keys = [new_jwk]
    container.triggers.verifier._keys[JWKS_URL] = (
        time.monotonic() - 60,
        container.triggers.verifier._keys[JWKS_URL][1],
    )
    r = await client.post(
        hook["hook_path"], json={}, headers=_bearer(idp.token(kid="k2", key=new_private))
    )
    assert r.status_code == 202 and idp.fetches == 2


async def test_discovery_without_jwks_url(client, container):
    hook, idp = await _setup(client, container, jwks_url="")
    r = await client.post(hook["hook_path"], json={}, headers=_bearer(idp.token()))
    assert r.status_code == 202, r.text


async def test_check_auth_and_validation(client, container):
    _, _idp = await _setup(client, container)
    ok = await client.post(
        "/api/trigger-services/check-auth",
        json={
            "mode": "oauth_external",
            "issuer": ISSUER,
            "audience": AUDIENCE,
            "jwks_url": JWKS_URL,
        },
    )
    assert ok.status_code == 200 and ok.json() == {"keys": 1}
    missing = await client.post(
        "/api/trigger-services/check-auth", json={"mode": "oauth_external", "issuer": ISSUER}
    )
    assert missing.status_code == 422
    bad_url = await client.post(
        "/api/trigger-services",
        json={
            "name": "Zly",
            "kind": "webhook",
            "event_name": "x",
            "config": {
                "auth": {
                    "mode": "oauth_external",
                    "issuer": ISSUER,
                    "audience": "a",
                    "jwks_url": "ftp://x",
                }
            },
        },
    )
    assert bad_url.status_code == 422


async def test_update_keeps_token_and_changes_mode(client, container):
    hook, _idp = await _setup(client, container)
    r = await client.put(
        f"/api/trigger-services/{hook['id']}",
        json={
            "name": "Chat",
            "event_name": "czat",
            "enabled": True,
            "config": {"auth": {"mode": "token"}},
        },
    )
    assert r.status_code == 200
    assert (await client.post(hook["hook_path"], json={})).status_code == 202


async def test_legacy_webhook_is_flagged_without_address(client, container):
    from modules.triggers import TriggerService

    r = await client.post(
        "/api/trigger-services", json={"name": "Stary", "kind": "webhook", "event_name": "x"}
    )
    assert r.json()["address_available"] is True
    async with container.db.sessionmaker() as s:
        svc = await s.get(TriggerService, r.json()["id"])
        svc.config = {k: v for k, v in svc.config.items() if k != "token_sealed"}
        await s.commit()
    items = (await client.get("/api/trigger-services")).json()["items"]
    assert items[0]["address_available"] is False
