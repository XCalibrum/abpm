# SPDX-License-Identifier: LicenseRef-ABPM
"""Autoryzacja webhooka tokenem OAuth z zewnętrznego IdP: konfiguracja, pobieranie JWKS i weryfikacja JWT.

Akceptowane są tylko algorytmy asymetryczne (nigdy ``none`` ani HS*), a klucz wybiera ``kid`` z JWKS wskazanego w
konfiguracji usługi, nie z nagłówka tokena. Zestaw kluczy jest w pamięci węzła i odświeżany co ``JWKS_TTL`` albo
od razu, gdy token wskazuje nieznany ``kid`` (rotacja kluczy u IdP), nie częściej niż co ``JWKS_MIN_REFETCH``.
"""

from __future__ import annotations

import json
import time
from typing import Any
from urllib.parse import urlsplit

import jwt

from app.core.errors import DomainError
from app.core.outbound import HttpFactory, OutboundDenied

MODES = ("token", "oauth_external", "oauth_internal")
ALGORITHMS = ["RS256", "RS384", "RS512", "PS256", "PS384", "PS512", "ES256", "ES384"]
JWKS_TTL = 600.0
JWKS_MIN_REFETCH = 15.0
FETCH_TIMEOUT = 10.0
MAX_JWKS_BYTES = 512 * 1024
LEEWAY = 30


class AuthRejected(Exception):
    """Token nie przeszedł weryfikacji. ``reason`` trafia do dziennika, wywołujący dostaje samo 401."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


def _http_url(value: Any, field: str, label: str) -> str:
    text = str(value or "").strip()
    if urlsplit(text).scheme not in ("http", "https") or not urlsplit(text).netloc:
        raise DomainError(
            "triggers.auth_config",
            f"{label}: podaj adres zaczynający się od http:// albo https://.",
            status_code=422,
        )
    return text


def clean_auth(raw: Any) -> dict[str, Any]:
    """Konfiguracja autoryzacji webhooka. Brak albo tryb ``token`` = sam sekret w adresie (dotychczasowe zachowanie)."""
    if not isinstance(raw, dict) or raw.get("mode", "token") == "token":
        return {"mode": "token"}
    if raw.get("mode") == "oauth_internal":
        return {"mode": "oauth_internal"}
    if raw.get("mode") not in MODES:
        raise DomainError("triggers.auth_mode", "Nieznany tryb autoryzacji.", status_code=422)
    issuer = str(raw.get("issuer") or "").strip()
    if not issuer:
        raise DomainError(
            "triggers.auth_config", "Podaj wystawcę tokenów (issuer).", status_code=422
        )
    audience = str(raw.get("audience") or "").strip()
    if not audience:
        raise DomainError(
            "triggers.auth_config", "Podaj odbiorcę tokenów (audience).", status_code=422
        )
    jwks_url = str(raw.get("jwks_url") or "").strip()
    scopes = raw.get("scopes") or []
    if isinstance(scopes, str):
        scopes = scopes.replace(",", " ").split()
    return {
        "mode": "oauth_external",
        "issuer": issuer,
        "audience": audience,
        "jwks_url": _http_url(jwks_url, "jwks_url", "Adres JWKS") if jwks_url else "",
        "scopes": [str(x).strip() for x in scopes if str(x).strip()],
    }


def mode_of(config: dict[str, Any]) -> str:
    auth = config.get("auth")
    return str(auth.get("mode", "token")) if isinstance(auth, dict) else "token"


def _scopes(claims: dict[str, Any]) -> set[str]:
    out: set[str] = set()
    for key in ("scope", "scp"):
        value = claims.get(key)
        if isinstance(value, str):
            out.update(value.split())
        elif isinstance(value, list):
            out.update(str(x) for x in value)
    return out


class JwtVerifier:
    """Weryfikacja Bearer JWT względem konfiguracji usługi, z pamięcią podręczną JWKS."""

    def __init__(self, http: HttpFactory | None = None) -> None:
        self.http = http or HttpFactory()
        self._keys: dict[str, tuple[float, list[dict[str, Any]]]] = {}

    async def _get_json(self, url: str) -> dict[str, Any]:
        try:
            async with self.http.client(timeout=FETCH_TIMEOUT) as c:
                resp = await c.get(url)
        except OutboundDenied as exc:
            raise DomainError("triggers.auth_fetch", exc.message, status_code=422) from exc
        except Exception as exc:
            raise DomainError(
                "triggers.auth_fetch", "Nie udało się połączyć z serwerem IdP.", status_code=422
            ) from exc
        if resp.status_code != 200 or len(resp.content) > MAX_JWKS_BYTES:
            raise DomainError(
                "triggers.auth_fetch",
                f"IdP nie oddał poprawnej odpowiedzi (kod {resp.status_code}).",
                status_code=422,
            )
        try:
            data = json.loads(resp.content)
        except ValueError as exc:
            raise DomainError(
                "triggers.auth_fetch",
                "IdP zwrócił odpowiedź, która nie jest JSON.",
                status_code=422,
            ) from exc
        if not isinstance(data, dict):
            raise DomainError(
                "triggers.auth_fetch", "IdP zwrócił nieoczekiwany format.", status_code=422
            )
        return data

    async def jwks_url(self, auth: dict[str, Any]) -> str:
        if auth.get("jwks_url"):
            return str(auth["jwks_url"])
        base = str(auth["issuer"]).rstrip("/")
        doc = await self._get_json(f"{base}/.well-known/openid-configuration")
        return _http_url(doc.get("jwks_uri"), "jwks_uri", "Odkrywanie IdP")

    async def _load(self, url: str) -> list[dict[str, Any]]:
        keys = (await self._get_json(url)).get("keys")
        if not isinstance(keys, list) or not keys:
            raise DomainError(
                "triggers.auth_fetch", "Zestaw kluczy JWKS jest pusty.", status_code=422
            )
        clean = [k for k in keys if isinstance(k, dict)]
        self._keys[url] = (time.monotonic(), clean)
        return clean

    async def keys(self, auth: dict[str, Any], *, refresh: bool = False) -> list[dict[str, Any]]:
        url = await self.jwks_url(auth)
        cached = self._keys.get(url)
        now = time.monotonic()
        if cached and not refresh and now - cached[0] < JWKS_TTL:
            return cached[1]
        if cached and refresh and now - cached[0] < JWKS_MIN_REFETCH:
            return cached[1]
        return await self._load(url)

    async def check(self, auth: dict[str, Any]) -> int:
        """Test konfiguracji z UI: liczba kluczy publicznych pobranych od IdP."""
        url = await self.jwks_url(auth)
        return len(await self._load(url))

    @staticmethod
    def _pick(keys: list[dict[str, Any]], kid: str | None) -> dict[str, Any] | None:
        if kid is not None:
            return next((k for k in keys if k.get("kid") == kid), None)
        return keys[0] if len(keys) == 1 else None

    async def verify(self, auth: dict[str, Any], token: str) -> dict[str, Any]:
        try:
            header = jwt.get_unverified_header(token)
        except jwt.PyJWTError as exc:
            raise AuthRejected("token nie jest JWT") from exc
        alg = header.get("alg")
        if alg not in ALGORITHMS:
            raise AuthRejected(f"niedozwolony algorytm {alg}")
        kid = header.get("kid")
        try:
            jwk = self._pick(await self.keys(auth), kid)
            if jwk is None:
                jwk = self._pick(await self.keys(auth, refresh=True), kid)
        except DomainError as exc:
            raise AuthRejected(f"brak kluczy IdP: {exc.message}") from exc
        if jwk is None:
            raise AuthRejected("nieznany kid")
        try:
            key = jwt.PyJWK(jwk).key
            claims: dict[str, Any] = jwt.decode(
                token,
                key,
                algorithms=[alg],
                audience=auth["audience"],
                issuer=auth["issuer"],
                leeway=LEEWAY,
                options={"require": ["exp", "iss", "aud"]},
            )
        except jwt.PyJWTError as exc:
            raise AuthRejected(f"{exc.__class__.__name__}: {exc}") from exc
        missing = set(auth.get("scopes") or []) - _scopes(claims)
        if missing:
            raise AuthRejected(f"brak scope: {', '.join(sorted(missing))}")
        return claims
