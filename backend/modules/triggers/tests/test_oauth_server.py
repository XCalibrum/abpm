# SPDX-License-Identifier: LicenseRef-ABPM
from __future__ import annotations

import base64
import time

import jwt


async def _service(client, name: str = "Chat") -> dict:
    r = await client.post(
        "/api/trigger-services",
        json={
            "name": name,
            "kind": "webhook",
            "event_name": "czat",
            "config": {"auth": {"mode": "oauth_internal"}},
        },
    )
    assert r.status_code == 201, r.text
    return r.json()


async def _client(client, service_id: str, name: str = "Integracja") -> dict:
    r = await client.post(f"/api/trigger-services/{service_id}/clients", json={"name": name})
    assert r.status_code == 201, r.text
    return r.json()


async def _token(client, c: dict) -> str:
    r = await client.post(
        "/api/oauth/token",
        data={
            "grant_type": "client_credentials",
            "client_id": c["client_id"],
            "client_secret": c["client_secret"],
        },
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["token_type"] == "Bearer" and body["expires_in"] == 3600
    return body["access_token"]


def _bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def test_client_gets_token_and_calls_webhook(client):
    hook = await _service(client)
    c = await _client(client, hook["id"])
    assert c["client_secret"] and c["client_id"].startswith("abpm_")
    token = await _token(client, c)
    r = await client.post(hook["hook_path"], json={"a": 1}, headers=_bearer(token))
    assert r.status_code == 202, r.text
    assert (await client.post(hook["hook_path"], json={})).status_code == 401
    listed = (await client.get(f"/api/trigger-services/{hook['id']}/clients")).json()["items"]
    assert listed[0]["last_used_at"] and "client_secret" not in listed[0]


async def test_basic_auth_client_credentials(client):
    hook = await _service(client)
    c = await _client(client, hook["id"])
    raw = base64.b64encode(f"{c['client_id']}:{c['client_secret']}".encode()).decode()
    r = await client.post(
        "/api/oauth/token",
        data={"grant_type": "client_credentials"},
        headers={"Authorization": f"Basic {raw}"},
    )
    assert r.status_code == 200 and r.headers["cache-control"] == "no-store"


async def test_token_endpoint_errors(client):
    hook = await _service(client)
    c = await _client(client, hook["id"])
    cases = [
        ({"grant_type": "password"}, 400, "unsupported_grant_type"),
        ({"grant_type": "client_credentials"}, 400, "invalid_request"),
        (
            {
                "grant_type": "client_credentials",
                "client_id": c["client_id"],
                "client_secret": "zle",
            },
            401,
            "invalid_client",
        ),
        (
            {"grant_type": "client_credentials", "client_id": "abpm_nie", "client_secret": "x"},
            401,
            "invalid_client",
        ),
    ]
    for data, status, error in cases:
        r = await client.post("/api/oauth/token", data=data)
        assert (r.status_code, r.json()) == (status, {"error": error})


async def test_token_is_bound_to_its_service(client):
    a, b = await _service(client, "A"), await _service(client, "B")
    token = await _token(client, await _client(client, a["id"]))
    assert (await client.post(a["hook_path"], json={}, headers=_bearer(token))).status_code == 202
    assert (await client.post(b["hook_path"], json={}, headers=_bearer(token))).status_code == 401


async def test_deleting_client_cuts_its_tokens(client):
    hook = await _service(client)
    c = await _client(client, hook["id"])
    token = await _token(client, c)
    r = await client.delete(f"/api/trigger-services/{hook['id']}/clients/{c['id']}")
    assert r.status_code == 204
    assert (
        await client.post(hook["hook_path"], json={}, headers=_bearer(token))
    ).status_code == 401
    assert (
        await client.post(
            "/api/oauth/token",
            data={
                "grant_type": "client_credentials",
                "client_id": c["client_id"],
                "client_secret": c["client_secret"],
            },
        )
    ).status_code == 401


async def test_forged_expired_and_foreign_tokens_are_rejected(client):
    hook = await _service(client)
    c = await _client(client, hook["id"])
    good = await _token(client, c)
    header = jwt.get_unverified_header(good)
    claims = jwt.decode(good, options={"verify_signature": False})
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ec

    forged_key = ec.generate_private_key(ec.SECP256R1()).private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    )
    forged = jwt.encode(claims, forged_key, algorithm="ES256", headers={"kid": header["kid"]})
    expired = jwt.encode(
        {**claims, "exp": int(time.time()) - 600}, forged_key, algorithm="ES256", headers=header
    )
    hs = jwt.encode(claims, "x" * 32, algorithm="HS256", headers={"kid": header["kid"]})
    for token in (forged, expired, hs):
        r = await client.post(hook["hook_path"], json={}, headers=_bearer(token))
        assert r.status_code == 401


async def test_jwks_and_key_rotation_keep_old_tokens_valid(client):
    hook = await _service(client)
    c = await _client(client, hook["id"])
    old = await _token(client, c)
    keys = (await client.get("/api/oauth/jwks")).json()["keys"]
    assert len(keys) == 1 and keys[0]["alg"] == "ES256" and "d" not in keys[0]
    rotated = await client.post("/api/trigger-services/oauth/rotate-key")
    assert rotated.status_code == 200
    assert len((await client.get("/api/oauth/jwks")).json()["keys"]) == 2
    new = await _token(client, c)
    assert jwt.get_unverified_header(new)["kid"] == rotated.json()["kid"]
    for token in (old, new):
        assert (
            await client.post(hook["hook_path"], json={}, headers=_bearer(token))
        ).status_code == 202


async def test_client_names_are_unique_per_service(client):
    hook = await _service(client)
    await _client(client, hook["id"], "X")
    r = await client.post(f"/api/trigger-services/{hook['id']}/clients", json={"name": "X"})
    assert r.status_code == 409
