# SPDX-License-Identifier: LicenseRef-ABPM
from __future__ import annotations

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from modules.credentials import ResolvedCredential
from modules.services.auth import (
    CLIENT_ASSERTION_TYPE,
    JWT_BEARER_GRANT,
    TokenCache,
    apply_auth,
    jwt_token_request,
)

TOKEN_URL = "https://idp.example/oauth/token"


def _key() -> tuple[str, object]:
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pem = key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    ).decode()
    return pem, key.public_key()


def _cred(pem: str, **meta: str) -> ResolvedCredential:
    return ResolvedCredential(
        id="c1",
        name="IdP",
        kind="oauth2_jwt",
        secret={"client_id": "svc-1", "private_key": pem},
        meta={"token_url": TOKEN_URL, **meta},
    )


def test_client_assertion_is_signed_with_private_key():
    pem, public = _key()
    data = jwt_token_request(_cred(pem, scope="read", key_id="k1"), now=1000)
    assert data["grant_type"] == "client_credentials" and data["scope"] == "read"
    assert data["client_assertion_type"] == CLIENT_ASSERTION_TYPE
    assert jwt.get_unverified_header(data["client_assertion"])["kid"] == "k1"
    claims = jwt.decode(
        data["client_assertion"],
        public,
        algorithms=["RS256"],
        audience=TOKEN_URL,
        options={"verify_exp": False},
    )
    assert claims["iss"] == claims["sub"] == "svc-1" and claims["exp"] == 1300


def test_jwt_bearer_grant_puts_scope_in_claims():
    pem, public = _key()
    data = jwt_token_request(
        _cred(pem, grant="jwt_bearer", scope="s1 s2", audience="aud", subject="u@x"), now=1000
    )
    assert data["grant_type"] == JWT_BEARER_GRANT and set(data) == {"grant_type", "assertion"}
    claims = jwt.decode(
        data["assertion"],
        public,
        algorithms=["RS256"],
        audience="aud",
        options={"verify_exp": False},
    )
    assert claims["scope"] == "s1 s2" and claims["sub"] == "u@x"


@pytest.mark.asyncio
async def test_token_is_fetched_once_and_used_as_bearer():
    pem, _ = _key()
    calls: list[dict[str, str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(dict(httpx.QueryParams(request.content.decode())))
        return httpx.Response(200, json={"access_token": "tok", "expires_in": 3600})

    tokens = TokenCache()
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        for _ in range(2):
            headers: dict[str, str] = {}
            await apply_auth(_cred(pem), headers, {}, client, tokens)
            assert headers["Authorization"] == "Bearer tok"
    assert len(calls) == 1 and "client_assertion" in calls[0]


@pytest.mark.asyncio
@pytest.mark.parametrize("client_auth", [None, "body", "basic"])
async def test_client_secret_goes_in_body_or_basic_header(client_auth):
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"access_token": "tok"})

    cred = ResolvedCredential(
        id="c2",
        name="IdP",
        kind="oauth2_client_credentials",
        secret={"client_id": "svc-1", "client_secret": "s3"},
        meta={"token_url": TOKEN_URL, **({"client_auth": client_auth} if client_auth else {})},
    )
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        headers: dict[str, str] = {}
        await apply_auth(cred, headers, {}, client, TokenCache())
    assert headers["Authorization"] == "Bearer tok"
    form = dict(httpx.QueryParams(seen[0].content.decode()))
    assert form["grant_type"] == "client_credentials"
    if client_auth == "basic":
        assert seen[0].headers["Authorization"] == "Basic c3ZjLTE6czM="
        assert "client_secret" not in form and "client_id" not in form
    else:
        assert form["client_secret"] == "s3" and "Authorization" not in seen[0].headers
