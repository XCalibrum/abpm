# SPDX-License-Identifier: LicenseRef-ABPM
"""Logowanie domenowe: konfiguracja dostawcy tożsamości, sprawdzenie hasła w IdP i konto JIT.

Dwa rodzaje: ``ldap`` (LDAP / Active Directory, simple bind po TLS) i ``oidc`` (OpenID Connect, grant
hasłowy). Hasło domenowe trafia wyłącznie do IdP: XBPM go nie zapisuje, nie loguje i nie audytuje.
Konto XBPM powstaje przy pierwszym udanym logowaniu i jest związane z trwałym identyfikatorem z IdP,
nigdy z samym loginem, więc konto domenowe nie przejmie konta lokalnego o tej samej nazwie.
"""

from __future__ import annotations

import asyncio
import hashlib
import ipaddress
import re
import ssl
import time
from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import Any
from urllib.parse import urlsplit

import httpx
import jwt
from sqlalchemy import delete, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import crypto
from app.core.db import utcnow
from app.core.errors import DomainError
from app.core.outbound import HttpFactory, OutboundDenied
from modules.identity import ldap, service
from modules.identity.models import AuthSession, IdentityProvider, User

SOURCE_LOCAL = "local"
SOURCE_DOMAIN = "domain"
KINDS = ("ldap", "oidc")
PROVIDER_ID = "default"
TIMEOUT = 10.0
OIDC_SCOPE = "openid profile email"
OIDC_ALGORITHMS = ["RS256", "RS384", "RS512", "PS256", "PS384", "PS512", "ES256", "ES384"]
#: ustawienia zależne od rodzaju, trzymane w ``IdentityProvider.config``
CONFIG_KEYS = ("url", "user_template", "base_dn", "issuer", "client_id", "ca_cert")
DEFAULT_USER_TEMPLATE = "{login}@{domain}"
_LOGIN = re.compile(r"[\w.'-]{1,64}")
_SECRET_CONTEXT = "identity_provider"  # noqa: S105


class BadCredentials(Exception):
    """IdP odrzucił login lub hasło."""


def _unavailable(technical: str = "") -> DomainError:
    return DomainError(
        "auth.idp_unavailable",
        "Nie udało się połączyć z domeną. Spróbuj ponownie albo zgłoś to administratorowi.",
        technical=technical[:300],
        status_code=502,
    )


def _misconfigured(reason: str, technical: str = "") -> DomainError:
    return DomainError(
        "auth.idp_config",
        f"Logowanie domenowe jest źle skonfigurowane. {reason}",
        technical=technical[:300],
        status_code=502,
    )


def _invalid(reason: str) -> DomainError:
    return DomainError("identity.bad_provider", reason, status_code=422)


@dataclass(frozen=True)
class ProviderConfig:
    kind: str
    domain: str
    default_role: str
    config: dict[str, str]
    client_secret: str = ""

    def get(self, key: str) -> str:
        return self.config.get(key, "")


@dataclass(frozen=True)
class DomainIdentity:
    external_id: str
    login: str
    display_name: str


# --- konfiguracja ------------------------------------------------------------------------------


async def get_row(s: AsyncSession) -> IdentityProvider | None:
    return await s.get(IdentityProvider, PROVIDER_ID)


def snapshot(row: IdentityProvider) -> ProviderConfig:
    secret = crypto.unseal(row.secret, _SECRET_CONTEXT) if row.secret else ""
    return ProviderConfig(
        row.kind, row.domain, row.default_role, dict(row.config), str(secret or "")
    )


async def enabled_domain(s: AsyncSession) -> str | None:
    row = await get_row(s)
    return row.domain if row and row.enabled else None


def to_dict(row: IdentityProvider | None) -> dict[str, Any]:
    """Bez sekretu: API mówi tylko, czy jest ustawiony."""
    config = row.config if row else {}
    return {
        "enabled": bool(row and row.enabled),
        "kind": row.kind if row else "ldap",
        "domain": row.domain if row else "",
        "default_role": row.default_role if row else service.Role.EXECUTOR.value,
        **{k: str(config.get(k, "")) for k in CONFIG_KEYS},
        "has_client_secret": bool(row and row.secret),
    }


def _is_loopback(host: str) -> bool:
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def _ldap_target(url: str) -> tuple[str, int, bool]:
    """(host, port, czy StartTLS)."""
    parts = urlsplit(url)
    try:
        port = parts.port
    except ValueError as exc:
        raise _invalid("Port serwera LDAP jest nieprawidłowy.") from exc
    if parts.scheme not in ("ldap", "ldaps") or not parts.hostname or parts.username:
        raise _invalid("Podaj adres serwera w postaci ldaps://serwer albo ldap://serwer.")
    start_tls = parts.scheme == "ldap"
    return parts.hostname, port or (389 if start_tls else 636), start_tls


def _tls(ca_cert: str) -> ssl.SSLContext:
    """Własny certyfikat CA (np. firmowy) zastępuje magazyn systemowy."""
    try:
        return ssl.create_default_context(cadata=ca_cert or None)
    except (ssl.SSLError, ValueError) as exc:
        raise _invalid("Certyfikat CA musi być w formacie PEM.") from exc


def validate(cfg: ProviderConfig) -> None:
    """Komplet danych wymagany do włączenia."""
    if not cfg.domain:
        raise _invalid("Podaj nazwę domeny.")
    _tls(cfg.get("ca_cert"))
    if cfg.kind == "ldap":
        _ldap_target(cfg.get("url"))
        template = cfg.get("user_template") or DEFAULT_USER_TEMPLATE
        if "{login}" not in template:
            raise _invalid("Wzorzec nazwy użytkownika musi zawierać {login}.")
        return
    issuer = urlsplit(cfg.get("issuer"))
    if not issuer.hostname or issuer.scheme not in ("http", "https"):
        raise _invalid("Podaj adres wystawcy (issuer), np. https://sso.firma.pl/realms/firma.")
    if issuer.scheme == "http" and not _is_loopback(issuer.hostname):
        raise _invalid("Adres wystawcy musi zaczynać się od https://.")
    if not cfg.get("client_id"):
        raise _invalid("Podaj identyfikator klienta (client_id).")


async def save(s: AsyncSession, changes: dict[str, Any]) -> tuple[IdentityProvider, list[str]]:
    """Zapis częściowy (pole po polu). Włączona konfiguracja musi być kompletna."""
    row = await get_row(s)
    if row is None:
        row = IdentityProvider(
            id=PROVIDER_ID,
            enabled=False,
            kind="ldap",
            domain="",
            default_role=service.Role.EXECUTOR.value,
            config={},
        )
        s.add(row)
    before = to_dict(row)
    config = dict(row.config)
    for key in CONFIG_KEYS:
        if key in changes:
            config[key] = str(changes[key]).strip()
    # sekret należy do konkretnego wystawcy i klienta: po ich zmianie nie wolno go wysłać pod nowy adres
    if row.secret and any(config.get(k, "") != before[k] for k in ("issuer", "client_id")):
        row.secret = None
    row.config = config
    if "kind" in changes:
        if changes["kind"] not in KINDS:
            raise _invalid("Nieznany rodzaj logowania.")
        row.kind = changes["kind"]
    if "domain" in changes:
        row.domain = str(changes["domain"]).strip()
    if "default_role" in changes:
        role = str(changes["default_role"])
        if role not in service.Role._value2member_map_ or role == service.Role.ADMINISTRATOR:
            raise _invalid("Nowe konta domenowe nie mogą dostać roli administratora.")
        row.default_role = role
    if "client_secret" in changes:
        secret = str(changes["client_secret"])
        row.secret = crypto.seal(secret, _SECRET_CONTEXT) if secret else None
    if "enabled" in changes:
        row.enabled = bool(changes["enabled"])
    if row.enabled:
        validate(snapshot(row))
    row.updated_at = utcnow()
    await s.flush()
    after = to_dict(row)
    changed = [k for k in after if after[k] != before[k]]
    if "client_secret" in changes:
        changed.append("client_secret")
    # zmiana sposobu sprawdzania tożsamości kończy sesje kont domenowych (rola dotyczy tylko nowych)
    if set(changed) - {"default_role"}:
        domain_users = select(User.id).where(
            or_(User.auth_source == SOURCE_DOMAIN, User.external_id.is_not(None))
        )
        await s.execute(delete(AuthSession).where(AuthSession.user_id.in_(domain_users)))
    return row, changed


# --- sprawdzenie hasła -------------------------------------------------------------------------


def normalize_login(username: str, domain: str) -> str:
    """Przyjmuje ``jan``, ``jan@domena`` i ``DOMENA\\jan``."""
    login = username.strip()
    if "\\" in login:
        login = login.rsplit("\\", 1)[1]
    name, at, suffix = login.partition("@")
    if at and suffix.lower() == domain.lower():
        login = name
    elif at:
        if not _LOGIN.fullmatch(name) or not _LOGIN.fullmatch(suffix):
            raise BadCredentials
        return login.lower()
    if not _LOGIN.fullmatch(login):
        raise BadCredentials
    return login.lower()


def throttle_key(username: str, domain: str) -> str:
    try:
        return normalize_login(username, domain)
    except BadCredentials:
        return username.strip().lower()


async def _ldap_open(cfg: ProviderConfig, http: HttpFactory) -> ldap.LdapConnection:
    host, port, start_tls = _ldap_target(cfg.get("url"))
    # te same zakazy co dla usług (metadane chmury, link-local), ale serwer na tej samej maszynie jest dozwolony
    policy = replace(http.policy, allow_private=True, allow_loopback=True)
    netloc = f"[{host}]" if ":" in host else host
    addresses = await policy.aresolve(f"https://{netloc}:{port}")
    return await ldap.LdapConnection.open(
        addresses[0] if addresses else host,
        port,
        server_name=host,
        context=_tls(cfg.get("ca_cert")),
        start_tls=start_tls,
    )


def _ldap_names(cfg: ProviderConfig, login: str) -> tuple[str, str, tuple[str, str] | None]:
    """(nazwa do bind, baza wyszukiwania, warunek) dla wzorca UPN albo DN."""
    template = cfg.get("user_template") or DEFAULT_USER_TEMPLATE
    is_dn = "=" in template
    if "@" in login and (is_dn or "{login}@" in template):
        # pełny UPN z inną domeną (alias w AD) idzie bez wzorca; we wzorcu DN nie ma dla niego miejsca
        if is_dn:
            raise BadCredentials
        name = login
    else:
        value = ldap.escape_dn_value(login) if is_dn else login
        name = template.replace("{login}", value).replace("{domain}", cfg.domain)
    if is_dn:
        return name, name, None
    base = cfg.get("base_dn") or ",".join(f"dc={p}" for p in cfg.domain.split(".") if p)
    attribute = "userPrincipalName" if "@" in name else "sAMAccountName"
    return name, base, (attribute, name if "@" in name else login)


async def _ldap_authenticate(
    cfg: ProviderConfig, login: str, password: str, http: HttpFactory
) -> DomainIdentity:
    name, base, equals = _ldap_names(cfg, login)
    conn = await _ldap_open(cfg, http)
    try:
        try:
            await conn.bind(name, password)
        except ldap.LdapError as exc:
            if exc.code == ldap.INVALID_CREDENTIALS:
                raise BadCredentials from exc
            raise
        entries = await conn.search(
            base,
            equals=equals,
            attributes=("displayName", "cn", "objectGUID", "entryUUID"),
        )
    finally:
        await conn.close()
    if len(entries) != 1:
        raise _misconfigured(
            "Nie znaleziono wpisu użytkownika, sprawdź bazę wyszukiwania.",
            f"{base}: {len(entries)}",
        )
    entry = entries[0]
    guid = entry.first("objectGUID")
    uuid = entry.first("entryUUID")
    if guid:
        external = f"ldap:guid:{guid.hex()}"
    elif uuid:
        external = f"ldap:uuid:{uuid.decode(errors='replace')}"
    else:
        dn = hashlib.sha256(entry.dn.lower().encode()).hexdigest()
        external = f"ldap:dn:{cfg.domain.lower()}:{dn}"
    shown = entry.first("displayName") or entry.first("cn")
    return DomainIdentity(external, login, shown.decode(errors="replace") if shown else login)


def _client(cfg: ProviderConfig, http: HttpFactory) -> httpx.AsyncClient:
    # adres IdP ustawia administrator: może leżeć na tym samym hoście (jak lokalny model AI)
    verify = _tls(cfg.get("ca_cert")) if cfg.get("ca_cert") else None
    return http.client(timeout=TIMEOUT, allow_local=True, verify=verify)


def _json(response: httpx.Response) -> dict[str, Any]:
    try:
        data = response.json()
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


async def _discover(cfg: ProviderConfig, client: httpx.AsyncClient) -> dict[str, str]:
    issuer = cfg.get("issuer").rstrip("/")
    response = await client.get(f"{issuer}/.well-known/openid-configuration")
    doc = _json(response)
    if response.status_code != 200 or str(doc.get("issuer", "")).rstrip("/") != issuer:
        raise _misconfigured(
            "Adres wystawcy nie wskazuje dostawcy OpenID Connect.", f"HTTP {response.status_code}"
        )
    secure = urlsplit(issuer).scheme == "https"
    for key in ("token_endpoint", "jwks_uri"):
        url = str(doc.get(key, ""))
        if not url or (secure and not url.startswith("https://")):
            raise _misconfigured(f"Dostawca nie podaje bezpiecznego adresu {key}.")
    return {k: str(doc[k]) for k in ("issuer", "token_endpoint", "jwks_uri")}


async def _oidc_authenticate(
    cfg: ProviderConfig, login: str, password: str, http: HttpFactory
) -> DomainIdentity:
    async with _client(cfg, http) as client:
        doc = await _discover(cfg, client)
        form = {
            "grant_type": "password",
            "client_id": cfg.get("client_id"),
            "username": login,
            "password": password,
            "scope": OIDC_SCOPE,
        }
        if cfg.client_secret:
            form["client_secret"] = cfg.client_secret
        response = await client.post(doc["token_endpoint"], data=form)
        data = _json(response)
        if response.status_code != 200:
            error = str(data.get("error", ""))
            if error == "invalid_grant":
                raise BadCredentials
            if response.status_code >= 500:
                raise _unavailable(f"HTTP {response.status_code}")
            raise _misconfigured(
                "Dostawca odrzucił klienta XBPM (sprawdź client_id, sekret i grant hasłowy).",
                error or f"HTTP {response.status_code}",
            )
        keys = _json(await client.get(doc["jwks_uri"])).get("keys") or []
    token = str(data.get("id_token", ""))
    try:
        kid = jwt.get_unverified_header(token).get("kid")
        usable = [k for k in keys if k.get("use", "sig") == "sig" and k.get("kid") == kid]
        if not usable:
            raise jwt.InvalidTokenError("brak klucza dla kid")
        key = jwt.PyJWK(usable[0], algorithm=usable[0].get("alg") or "RS256")
        claims = jwt.decode(
            token,
            key.key,
            algorithms=OIDC_ALGORITHMS,
            audience=cfg.get("client_id"),
            issuer=doc["issuer"],
            leeway=60,
            options={"require": ["exp", "sub", "iss", "aud"]},
        )
    except jwt.PyJWTError as exc:
        raise _misconfigured("Token od dostawcy nie przeszedł weryfikacji.", str(exc)) from exc
    issuer = hashlib.sha256(doc["issuer"].encode()).hexdigest()[:16]
    name = str(claims.get("name") or claims.get("preferred_username") or login)
    return DomainIdentity(f"oidc:{issuer}:{claims['sub']}"[:255], login, name)


async def _guarded(action: Callable[[], Any]) -> Any:
    """Błędy sieci, TLS i protokołu → komunikat dla człowieka (szczegóły tylko techniczne)."""
    try:
        async with asyncio.timeout(TIMEOUT * 2):
            return await action()
    except OutboundDenied as exc:
        raise _misconfigured(exc.message, exc.technical) from exc
    except ssl.SSLCertVerificationError as exc:
        raise _misconfigured("Certyfikat serwera nie jest zaufany.", str(exc)) from exc
    except (
        OSError,
        TimeoutError,
        EOFError,
        httpx.HTTPError,
        ldap.LdapError,
        ValueError,
        IndexError,
    ) as exc:
        raise _unavailable(f"{type(exc).__name__}: {exc}") from exc


async def authenticate(
    cfg: ProviderConfig, username: str, password: str, http: HttpFactory
) -> DomainIdentity:
    """``BadCredentials`` albo ``DomainError`` (502), gdy IdP nie odpowiada lub jest źle ustawiony."""
    login = normalize_login(username, cfg.domain)
    if not password:
        raise BadCredentials
    run = _ldap_authenticate if cfg.kind == "ldap" else _oidc_authenticate
    result: DomainIdentity = await _guarded(lambda: run(cfg, login, password, http))
    return result


async def check(cfg: ProviderConfig, http: HttpFactory) -> None:
    """Test z Ustawień: połączenie i certyfikat (LDAP) albo odkrywanie (OIDC), bez hasła."""
    validate(cfg)

    async def run() -> None:
        if cfg.kind == "ldap":
            await (await _ldap_open(cfg, http)).close()
            return
        async with _client(cfg, http) as client:
            await _discover(cfg, client)

    await _guarded(run)


# --- konto JIT ---------------------------------------------------------------------------------


async def _free_username(s: AsyncSession, login: str, domain: str) -> str:
    full = login if "@" in login else f"{login}@{domain.lower()}"
    candidates = [login[:80], full[:80], *(f"{full[:76]}-{i}" for i in range(2, 100))]
    for candidate in candidates:
        if await s.scalar(select(User.id).where(User.username == candidate)) is None:
            return candidate
    raise _misconfigured("Nie udało się nadać nazwy nowemu kontu.", login)


async def _awaiting_link(
    s: AsyncSession, cfg: ProviderConfig, found: DomainIdentity
) -> User | None:
    """Konto, któremu administrator wymusił logowanie w tej domenie, a które nie było jeszcze połączone."""
    names = {found.login}
    if "@" not in found.login:
        names.add(f"{found.login}@{cfg.domain.lower()}")
    rows = list(
        await s.scalars(
            select(User).where(
                User.auth_source == SOURCE_DOMAIN,
                User.external_id.is_(None),
                User.auth_domain == cfg.domain,
                or_(User.username.in_(names), User.email.in_(names)),
            )
        )
    )
    if len(rows) > 1:
        raise _misconfigured("Do tego loginu pasuje kilka kont. Zgłoś to administratorowi.")
    return rows[0] if rows else None


async def provision(
    s: AsyncSession, cfg: ProviderConfig, found: DomainIdentity
) -> tuple[User, str | None]:
    """Konto dla tożsamości z IdP: istniejące, właśnie połączone (``link``) albo nowe JIT (``provision``)."""
    user = await s.scalar(select(User).where(User.external_id == found.external_id))
    if user is not None:
        user.auth_domain = cfg.domain
        return user, None
    user = await _awaiting_link(s, cfg, found)
    if user is not None:
        user.external_id = found.external_id
        await s.flush()
        return user, "link"
    user = User(
        username=await _free_username(s, found.login, cfg.domain),
        display_name=found.display_name.strip()[:160] or found.login[:160],
        auth_source=SOURCE_DOMAIN,
        auth_domain=cfg.domain[:120],
        external_id=found.external_id,
    )
    s.add(user)
    await s.flush()
    await service.set_roles(s, user.id, [cfg.default_role])
    return user, "provision"


class Throttle:
    """Hamulec prób na login (także nieistniejący), żeby przez XBPM nie dało się zgadywać haseł domenowych
    ani zablokować cudzego konta w IdP."""

    def __init__(self) -> None:
        self._failures: dict[str, list[float]] = {}

    def _recent(self, key: str, window: float) -> list[float]:
        since = time.monotonic() - window
        return [t for t in self._failures.get(key, []) if t > since]

    def blocked(self, key: str, limit: int, window: float) -> bool:
        return len(self._recent(key, window)) >= limit

    def failure(self, key: str, window: float) -> None:
        if len(self._failures) > 10_000:
            self._failures = {k: v for k in self._failures if (v := self._recent(k, window))}
        self._failures[key] = [*self._recent(key, window), time.monotonic()]

    def undo(self, key: str) -> None:
        """Cofa ostatnią próbę, wcześniejsze błędne zostają."""
        if self._failures.get(key):
            self._failures[key].pop()

    def clear(self, key: str) -> None:
        self._failures.pop(key, None)

    def clear_prefix(self, prefix: str) -> None:
        """Usuwa licznik ``prefix`` i liczniki ``prefix|…`` (login z każdego adresu)."""
        for key in [k for k in self._failures if k == prefix or k.startswith(f"{prefix}|")]:
            del self._failures[key]
