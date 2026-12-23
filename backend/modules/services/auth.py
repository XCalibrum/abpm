# SPDX-License-Identifier: LicenseRef-ABPM
"""Nakładanie uwierzytelniania z sejfu poświadczeń (A06) na żądanie HTTP (w tym OAuth2).

Źródło: xbpm ``integration_api/auth.py`` — bez zmian logiki; ``BlockError`` → ``ServiceCallError``.
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import time
import uuid
from typing import Any

import httpx
import jwt

from app.core.outbound import OutboundDenied
from modules.credentials import ResolvedCredential
from modules.services.errors import ServiceCallError as BlockError
from modules.services.sigv4 import KIND as SIGV4
from modules.services.sigv4 import SigV4Auth

TOKEN_SKEW_SECONDS = 30
DEFAULT_TOKEN_TTL = 300


class TokenCache:
    """Tokeny OAuth2 (client credentials) w pamięci procesu, do wygaśnięcia."""

    def __init__(self) -> None:
        self._tokens: dict[str, tuple[str, float]] = {}
        self._locks: dict[str, asyncio.Lock] = {}

    @staticmethod
    def _key(cred: ResolvedCredential) -> str:
        fingerprint = hashlib.sha256(
            repr(sorted(cred.secret.items())).encode() + repr(sorted(cred.meta.items())).encode()
        ).hexdigest()
        return f"{cred.id}:{fingerprint}"

    async def token(self, cred: ResolvedCredential, client: httpx.AsyncClient) -> str:
        key = self._key(cred)
        cached = self._tokens.get(key)
        if cached and cached[1] > time.monotonic():
            return cached[0]
        async with self._locks.setdefault(key, asyncio.Lock()):
            cached = self._tokens.get(key)
            if cached and cached[1] > time.monotonic():
                return cached[0]
            token, ttl = await self._fetch(cred, client)
            self._tokens[key] = (token, time.monotonic() + max(ttl - TOKEN_SKEW_SECONDS, 1))
            return token

    async def _fetch(self, cred: ResolvedCredential, client: httpx.AsyncClient) -> tuple[str, int]:
        auth: httpx.BasicAuth | None = None
        if cred.kind == "oauth2_jwt":
            data = jwt_token_request(cred)
        else:
            data = {"grant_type": "client_credentials"}
            client_id, secret = cred.secret["client_id"], cred.secret["client_secret"]
            if cred.meta.get("client_auth") == "basic":
                auth = httpx.BasicAuth(client_id, secret)
            else:
                data.update(client_id=client_id, client_secret=secret)
            for optional in ("scope", "audience"):
                if cred.meta.get(optional):
                    data[optional] = cred.meta[optional]
        try:
            resp = await client.post(
                cred.meta["token_url"], data=data, auth=auth or httpx.USE_CLIENT_DEFAULT
            )
        except OutboundDenied as exc:
            raise BlockError(
                f"Adres pobierania tokenu jest zablokowany: {exc.message}", code="api.denied"
            ) from exc
        except httpx.HTTPError as exc:
            raise BlockError(
                "Nie udało się pobrać tokenu dostępu od usługi (OAuth2).",
                technical=type(exc).__name__,
                retryable=True,
                code="api.oauth_unreachable",
            ) from exc
        if resp.status_code != 200:
            raise BlockError(
                f"Usługa odrzuciła uwierzytelnienie OAuth2 (kod {resp.status_code}). "
                "Sprawdź dane poświadczenia.",
                code="api.oauth_rejected",
            )
        try:
            body = resp.json()
            return str(body["access_token"]), int(body.get("expires_in", DEFAULT_TOKEN_TTL))
        except (ValueError, KeyError, TypeError) as exc:
            raise BlockError(
                "Odpowiedź OAuth2 nie zawiera tokenu dostępu.", code="api.oauth_invalid"
            ) from exc

    def clear(self) -> None:
        self._tokens.clear()


JWT_LIFETIME = 300
CLIENT_ASSERTION_TYPE = "urn:ietf:params:oauth:client-assertion-type:jwt-bearer"
JWT_BEARER_GRANT = "urn:ietf:params:oauth:grant-type:jwt-bearer"


def jwt_token_request(cred: ResolvedCredential, now: float | None = None) -> dict[str, str]:
    """Żądanie tokenu z JWT podpisanym kluczem prywatnym (RFC 7523).

    ``client_assertion``: client credentials z uwierzytelnieniem klienta przez JWT (private_key_jwt).
    ``jwt_bearer``: JWT jako grant (np. konto usługi Google), zakres w roszczeniu ``scope``.
    """
    meta = cred.meta
    client_id = cred.secret["client_id"]
    issued = int(now if now is not None else time.time())
    grant = meta.get("grant") or "client_assertion"
    claims: dict[str, Any] = {
        "iss": client_id,
        "sub": meta.get("subject") or client_id,
        "aud": meta.get("audience") or meta["token_url"],
        "iat": issued,
        "exp": issued + JWT_LIFETIME,
        "jti": uuid.uuid4().hex,
    }
    if grant == "jwt_bearer" and meta.get("scope"):
        claims["scope"] = meta["scope"]
    headers = {"kid": meta["key_id"]} if meta.get("key_id") else None
    try:
        assertion = jwt.encode(
            claims,
            cred.secret["private_key"].strip(),
            algorithm=meta.get("algorithm") or "RS256",
            headers=headers,
        )
    except (ValueError, TypeError, jwt.PyJWTError) as exc:
        raise BlockError(
            "Nie udało się podpisać JWT kluczem prywatnym. Sprawdź klucz i algorytm.",
            technical=type(exc).__name__,
            code="api.jwt_sign",
        ) from exc
    if grant == "jwt_bearer":
        return {"grant_type": JWT_BEARER_GRANT, "assertion": assertion}
    data = {
        "grant_type": "client_credentials",
        "client_id": client_id,
        "client_assertion_type": CLIENT_ASSERTION_TYPE,
        "client_assertion": assertion,
    }
    if meta.get("scope"):
        data["scope"] = meta["scope"]
    return data


async def apply_auth(
    cred: ResolvedCredential,
    headers: dict[str, str],
    params: dict[str, Any],
    client: httpx.AsyncClient,
    tokens: TokenCache,
) -> httpx.Auth | None:
    """Uzupełnia ``headers`` i ``params``. Zwraca podpisywacz tylko dla SigV4 (podpis powstaje przy wysyłaniu),
    dla pozostałych rodzajów ``None``."""
    kind = cred.kind
    if kind == SIGV4:
        return SigV4Auth(cred.secret, cred.meta)
    if kind == "api_key":
        name = cred.meta.get("name", "X-API-Key")
        if cred.meta.get("location", "header") == "query":
            params[name] = cred.secret["value"]
        else:
            headers[name] = cred.secret["value"]
    elif kind == "bearer":
        headers["Authorization"] = f"Bearer {cred.secret['token']}"
    elif kind == "basic":
        raw = f"{cred.secret['username']}:{cred.secret['password']}".encode()
        headers["Authorization"] = "Basic " + base64.b64encode(raw).decode()
    elif kind == "oauth2_browser":  # odświeża ``CredentialStore.resolve``
        headers["Authorization"] = f"Bearer {cred.secret['access_token']}"
    elif kind in ("oauth2_client_credentials", "oauth2_jwt"):
        headers["Authorization"] = f"Bearer {await tokens.token(cred, client)}"
    else:  # pragma: no cover — walidowane w Credential Store
        raise BlockError("Nieobsługiwany rodzaj poświadczenia.", code="api.credential_kind")
    return None


async def credential_headers(
    cred: ResolvedCredential, client: httpx.AsyncClient, tokens: TokenCache
) -> dict[str, str]:
    """Nagłówki uwierzytelnienia dla klienta spoza XBPM (np. serwer MCP w ``--mcp-config``)."""
    headers: dict[str, str] = {}
    params: dict[str, Any] = {}
    if await apply_auth(cred, headers, params, client, tokens) is not None:
        raise BlockError(
            "Poświadczenie z podpisem SigV4 działa w usługach i serwerach MCP, tutaj nie jest obsługiwane.",
            code="api.credential_kind",
        )
    if params:
        raise BlockError(
            "Klucz w adresie (query) nie jest tu obsługiwany — ustaw w poświadczeniu nagłówek.",
            code="api.credential_location",
        )
    return headers
