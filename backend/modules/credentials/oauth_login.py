# SPDX-License-Identifier: LicenseRef-ABPM
"""Logowanie w przeglądarce (OAuth2 authorization code z PKCE) z samego adresu systemu.

Kroki: odkrycie serwera logowania (RFC 9728, RFC 8414, OpenID Connect Discovery), rejestracja klienta
(RFC 7591), przekierowanie użytkownika, wymiana kodu na tokeny, później odświeżanie (``refresh``).
Adresy z metadanych idą przez klienta z ochroną SSRF. Do przeglądarki trafia tylko adres http(s).
Rozpoczęte logowania żyją w pamięci procesu (10 minut).
"""

from __future__ import annotations

import base64
import hashlib
import re
import secrets
import time
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlencode, urlsplit

import httpx

from app.core.errors import DomainError
from app.core.outbound import HttpFactory, OutboundDenied

KIND = "oauth2_browser"
CALLBACK_PATH = "/api/credentials/oauth/callback"
PENDING_TTL = 600
MAX_PENDING = 200
TIMEOUT = 20.0
#: serwer bez ``expires_in`` (np. Salesforce, gdzie token żyje tyle co sesja, czasem tylko 15 minut): przy tokenie
#: odświeżania zakładamy krótki czas życia i odświeżamy zawczasu, zamiast czekać na odrzucenie
ASSUMED_LIFETIME = 15 * 60


@dataclass
class Pending:
    """Logowanie w toku: wszystko, czego potrzeba do wymiany kodu i zapisu poświadczenia."""

    user_id: str
    redirect_uri: str
    meta: dict[str, str]
    client_id: str
    client_secret: str
    verifier: str
    name: str = ""
    credential_id: str | None = None
    folder_id: str | None = None
    expires: float = 0.0


def redirect_uri(origin: str) -> str:
    if not re.fullmatch(r"https?://[A-Za-z0-9.\-\[\]:]{1,255}", origin):
        raise DomainError("credential.oauth_origin", "Niepoprawny adres XBPM.")
    return origin + CALLBACK_PATH


def _web_url(value: Any) -> str:
    """Adres z metadanych albo formularza: tylko http i https (nigdy ``javascript:``)."""
    url = str(value or "").strip()
    parts = urlsplit(url)
    return url if parts.scheme in ("http", "https") and parts.hostname else ""


def _well_known(base: str, name: str) -> list[str]:
    parts = urlsplit(base)
    root = f"{parts.scheme}://{parts.netloc}"
    path = parts.path.rstrip("/")
    found = [f"{root}/.well-known/{name}{path}"]
    if path:
        found += [f"{root}{path}/.well-known/{name}", f"{root}/.well-known/{name}"]
    return found


async def _json(client: httpx.AsyncClient, url: str) -> dict[str, Any] | None:
    try:
        response = await client.get(url, headers={"Accept": "application/json"})
        body = response.json() if response.status_code == 200 else None
    except (httpx.HTTPError, ValueError):
        return None
    return body if isinstance(body, dict) else None


async def _resource_metadata(client: httpx.AsyncClient, url: str) -> dict[str, Any]:
    """RFC 9728: najpierw adres z ``WWW-Authenticate``, potem ``/.well-known``."""
    candidates: list[str] = []
    try:
        response = await client.get(url)
        match = re.search(
            r'resource_metadata="([^"]+)"', response.headers.get("www-authenticate", "")
        )
        if match and _web_url(match.group(1)):
            candidates.append(match.group(1))
    except httpx.HTTPError:
        pass  # sam adres może nie odpowiadać na GET, metadane sprawdzamy i tak
    for candidate in candidates + _well_known(url, "oauth-protected-resource"):
        body = await _json(client, candidate)
        if body and body.get("authorization_servers"):
            return body
    return {}


async def discover(client: httpx.AsyncClient, url: str) -> dict[str, Any]:
    """Metadane serwera logowania dla adresu systemu (albo adresu samego serwera logowania)."""
    try:
        resource = await _resource_metadata(client, url)
        issuer = url
        if resource:
            issuer = _web_url(resource["authorization_servers"][0]) or url
        for name in ("oauth-authorization-server", "openid-configuration"):
            for candidate in _well_known(issuer, name):
                body = await _json(client, candidate)
                if body and body.get("authorization_endpoint") and body.get("token_endpoint"):
                    return {**body, "resource_metadata": resource}
    except OutboundDenied as exc:
        raise DomainError("credential.oauth_denied", exc.message) from exc
    return {}


def _scope(given: str, server: dict[str, Any]) -> str:
    wanted = given.split()
    if not wanted:
        wanted = list((server.get("resource_metadata") or {}).get("scopes_supported") or [])
    # bez offline_access serwery OpenID nie dają tokenu odświeżania
    if "offline_access" in (server.get("scopes_supported") or []):
        wanted.append("offline_access")
    return " ".join(dict.fromkeys(str(s) for s in wanted))


async def _register(
    client: httpx.AsyncClient, endpoint: str, callback: str, scope: str
) -> dict[str, Any]:
    body: dict[str, Any] = {
        "client_name": "XBPM",
        "redirect_uris": [callback],
        "grant_types": ["authorization_code", "refresh_token"],
        "response_types": ["code"],
        "token_endpoint_auth_method": "none",
    }
    if scope:
        body["scope"] = scope
    try:
        response = await client.post(endpoint, json=body)
        data = response.json()
        if response.status_code in (200, 201) and data.get("client_id"):
            return dict(data)
    except (httpx.HTTPError, OutboundDenied, ValueError, AttributeError):
        pass
    return {}


class OAuthLogin:
    def __init__(self, http: HttpFactory) -> None:
        self.http = http
        self._pending: dict[str, Pending] = {}

    async def start(
        self,
        *,
        user_id: str,
        callback: str,
        url: str,
        scope: str = "",
        client_id: str = "",
        client_secret: str = "",
        client_auth: str = "",
        authorization_url: str = "",
        token_url: str = "",
        name: str = "",
        credential_id: str | None = None,
        folder_id: str | None = None,
    ) -> str:
        """Zwraca adres, na który przeglądarka ma przejść, żeby użytkownik się zalogował."""
        authorization_url, token_url = _web_url(authorization_url), _web_url(token_url)
        # własna aplikacja u dostawcy: wystarczą adresy logowania i tokenu, adres systemu jest zbędny
        resource_url = _web_url(url) or (token_url if authorization_url else "")
        if not resource_url:
            raise DomainError("credential.oauth_url", "Podaj adres zaczynający się od https://.")
        resource = ""
        async with self.http.client(timeout=TIMEOUT) as client:
            server: dict[str, Any] = {}
            if not (authorization_url and token_url):
                server = await discover(client, resource_url)
                authorization_url = authorization_url or _web_url(
                    server.get("authorization_endpoint")
                )
                token_url = token_url or _web_url(server.get("token_endpoint"))
                resource = str((server.get("resource_metadata") or {}).get("resource") or "")
            if not (authorization_url and token_url):
                raise DomainError(
                    "credential.oauth_discovery",
                    "Pod tym adresem nie udało się znaleźć serwera logowania. Podaj adres "
                    "logowania i adres pobierania tokenu.",
                )
            scope = _scope(scope, server)
            if not client_id:
                registration = _web_url(server.get("registration_endpoint"))
                registered = (
                    await _register(client, registration, callback, scope) if registration else {}
                )
                if not registered:
                    raise DomainError(
                        "credential.oauth_client_required",
                        "Ten serwer nie rejestruje aplikacji sam. Zarejestruj XBPM u dostawcy "
                        f"z adresem powrotu {callback} i podaj identyfikator klienta.",
                    )
                client_id = str(registered["client_id"])
                client_secret = str(registered.get("client_secret") or "")
                method = registered.get("token_endpoint_auth_method")
                client_auth = "body" if method == "client_secret_post" else "basic"
        if not client_auth:
            methods = server.get("token_endpoint_auth_methods_supported") or []
            only_basic = "client_secret_basic" in methods and "client_secret_post" not in methods
            client_auth = "basic" if only_basic else "body"

        verifier = secrets.token_urlsafe(48)
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
        query = {
            "response_type": "code",
            "client_id": client_id,
            "redirect_uri": callback,
            "code_challenge": challenge.decode().rstrip("="),
            "code_challenge_method": "S256",
        }
        for key, value in (("scope", scope), ("resource", resource)):
            if value:
                query[key] = value
        meta = {
            "resource_url": resource_url,
            "authorization_url": authorization_url,
            "token_url": token_url,
            "redirect_uri": callback,
            "client_auth": client_auth,
            "scope": scope,
            "resource": resource,
        }
        state = secrets.token_urlsafe(32)
        self._remember(
            state,
            Pending(
                user_id=user_id,
                redirect_uri=callback,
                meta={k: v for k, v in meta.items() if v},
                client_id=client_id,
                client_secret=client_secret,
                verifier=verifier,
                name=name,
                credential_id=credential_id,
                folder_id=folder_id,
                expires=time.monotonic() + PENDING_TTL,
            ),
        )
        query["state"] = state
        separator = "&" if urlsplit(authorization_url).query else "?"
        return authorization_url + separator + urlencode(query)

    def _remember(self, state: str, pending: Pending) -> None:
        now = time.monotonic()
        self._pending = {k: v for k, v in self._pending.items() if v.expires > now}
        while len(self._pending) >= MAX_PENDING:
            self._pending.pop(next(iter(self._pending)))
        self._pending[state] = pending

    def take(self, state: str, user_id: str) -> Pending | None:
        """Jednorazowo: tylko ten sam użytkownik, który zaczął logowanie."""
        pending = self._pending.get(state)
        if pending is None or pending.user_id != user_id or pending.expires <= time.monotonic():
            return None
        return self._pending.pop(state)

    async def exchange(self, pending: Pending, code: str) -> dict[str, str]:
        """Kod z przekierowania → sekret poświadczenia."""
        data = {
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": pending.redirect_uri,
            "code_verifier": pending.verifier,
        }
        client = {"client_id": pending.client_id}
        if pending.client_secret:
            client["client_secret"] = pending.client_secret
        return await request_tokens(self.http, pending.meta, client, data)

    async def refresh(self, secret: dict[str, str], meta: dict[str, Any]) -> dict[str, str]:
        client = {k: secret[k] for k in ("client_id", "client_secret") if secret.get(k)}
        data = {"grant_type": "refresh_token", "refresh_token": secret["refresh_token"]}
        fresh = await request_tokens(self.http, meta, client, data)
        # serwer bez rotacji nie odsyła tokenu odświeżania: zostaje dotychczasowy
        fresh.setdefault("refresh_token", secret["refresh_token"])
        return fresh


async def request_tokens(
    http: HttpFactory, meta: dict[str, Any], client: dict[str, str], data: dict[str, str]
) -> dict[str, str]:
    auth: httpx.BasicAuth | None = None
    if client.get("client_secret") and meta.get("client_auth") == "basic":
        auth = httpx.BasicAuth(client["client_id"], client["client_secret"])
    else:
        data = {**data, **client}
    if meta.get("resource"):
        data = {**data, "resource": str(meta["resource"])}
    try:
        async with http.client(timeout=TIMEOUT) as session:
            response = await session.post(
                str(meta["token_url"]),
                data=data,
                auth=auth or httpx.USE_CLIENT_DEFAULT,
                headers={"Accept": "application/json"},
            )
        body = response.json()
        if response.status_code != 200:
            raise DomainError(
                "credential.oauth_rejected",
                "Serwer logowania odmówił wydania tokenu.",
                technical=str(body.get("error", response.status_code))[:100],
            )
        secret = {**client, "access_token": str(body["access_token"])}
        if body.get("refresh_token"):
            secret["refresh_token"] = str(body["refresh_token"])
        if body.get("expires_in"):
            secret["expires_at"] = str(int(time.time()) + int(body["expires_in"]))
        elif body.get("refresh_token") or data.get("grant_type") == "refresh_token":
            secret["expires_at"] = str(int(time.time()) + ASSUMED_LIFETIME)
    except (
        httpx.HTTPError,
        OutboundDenied,
        ValueError,
        KeyError,
        TypeError,
        AttributeError,
    ) as exc:
        raise DomainError(
            "credential.oauth_unreachable",
            "Nie udało się pobrać tokenu od serwera logowania.",
            technical=type(exc).__name__,
        ) from exc
    return secret
