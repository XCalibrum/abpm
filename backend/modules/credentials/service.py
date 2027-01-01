# SPDX-License-Identifier: LicenseRef-ABPM
"""Sejf poświadczeń (A06): sekrety do usług zewnętrznych, szyfrowane w spoczynku.

Źródło: xbpm ``modules/credentials/service.py``. Zmiany: nazwa czytelna dla człowieka (odwołania
po id), ``owner_id`` zamiast ``created_by``, ``ResolvedCredential`` w tym module, ``resolve`` po id.
Sekret nigdy nie wraca przez API ani do logów; odszyfrowuje go tylko ``CredentialStore.resolve``
(wywołania narzędzi usług — A07/A08). Każde użycie jest audytowane (bez wartości).
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import re
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core import crypto, world
from app.core.db import utcnow
from app.core.errors import Conflict, DomainError, Issue, NotFound, ValidationFailed
from app.core.locks import cluster_lock
from app.core.text import contains
from modules import audit
from modules.credentials.models import Credential
from modules.identity import Principal, access, new_id
from modules.identity import library as shared

MAX_SECRET = 8192
MAX_TOKEN = 32768  # tokeny dostępu (JWT) bywają długie
REFRESH_SKEW = 30
MAX_NAME = 120

# rodzaj → (wymagane pola sekretu, opcjonalne, pola meta wymagane, pola meta opcjonalne)
KINDS: dict[str, tuple[set[str], set[str], set[str], set[str]]] = {
    "api_key": ({"value"}, set(), set(), {"location", "name"}),
    "bearer": ({"token"}, set(), set(), set()),
    "basic": ({"username", "password"}, set(), set(), set()),
    "oauth2_client_credentials": (
        {"client_id", "client_secret"},
        set(),
        {"token_url"},
        {"scope", "audience", "client_auth"},
    ),
    "oauth2_jwt": (
        {"client_id", "private_key"},
        set(),
        {"token_url"},
        {"grant", "algorithm", "key_id", "scope", "audience", "subject"},
    ),
    # użytkownik z parą kluczy (np. bazy danych). Klucz może być zaszyfrowany hasłem
    "key_pair": ({"username", "private_key"}, {"passphrase"}, set(), set()),
    # podpis każdego żądania (``modules/services/sigv4.py``)
    "sigv4": (
        {"access_key_id", "secret_access_key"},
        {"session_token"},
        {"region", "service"},
        {"path_encoding"},
    ),
    # logowanie w przeglądarce: pola uzupełnia ``oauth_login``, nie formularz
    "oauth2_browser": (
        {"client_id", "access_token"},
        {"client_secret", "refresh_token", "expires_at"},
        {"token_url"},
        {"authorization_url", "resource_url", "redirect_uri", "scope", "resource", "client_auth"},
    ),
}
#: client credentials: sekret klienta w treści żądania (domyślnie) albo w nagłówku Basic
CLIENT_AUTH = ("body", "basic")
JWT_GRANTS = ("client_assertion", "jwt_bearer")
JWT_ALGORITHMS = ("RS256", "PS256", "ES256")
MAX_META = 16384
SIGV4_PATH_ENCODINGS = ("double", "single")
#: region i usługa trafiają do nagłówka ``Authorization``: bez spacji, ukośników i znaków sterujących
SIGV4_SCOPE = re.compile(r"[A-Za-z0-9._-]{1,64}")


#: (sekret, meta) → nowy sekret po odświeżeniu tokenu (wstrzykiwane w ``app/wiring.py``)
Refresher = Callable[[dict[str, str], dict[str, Any]], Awaitable[dict[str, str]]]


class UsageRef(str):
    """Miejsce użycia poświadczenia: napis dla człowieka i adres widoku w UI."""

    to: str

    def __new__(cls, label: str, to: str) -> UsageRef:
        ref = super().__new__(cls, label)
        ref.to = to
        return ref


#: sprawdzenie użycia poświadczenia przez inne moduły (wstrzykiwane w ``app/wiring.py``)
UsageCheck = Callable[[AsyncSession, str], Awaitable[list[str]]]


@dataclass
class ResolvedCredential:
    """Odszyfrowane poświadczenie — żyje tylko w pamięci wykonawcy wywołania."""

    id: str
    name: str
    kind: str
    secret: dict[str, str] = field(repr=False)
    meta: dict[str, Any] = field(default_factory=dict)

    def __repr__(self) -> str:  # nigdy nie wypisuj sekretów w logach/wyjątkach
        return f"ResolvedCredential(name={self.name!r}, kind={self.kind!r})"


def _validate(
    kind: str, secret: dict[str, Any], meta: dict[str, Any], *, with_secret: bool = True
) -> dict[str, Any]:
    if kind not in KINDS:
        raise ValidationFailed(
            "Nieznany rodzaj poświadczenia.",
            [Issue("credential.kind", "Wybierz rodzaj poświadczenia.", "kind")],
        )
    req_secret, opt_secret, req_meta, opt_meta = KINDS[kind]
    issues: list[Issue] = []
    for name in sorted(req_secret if with_secret else ()):
        value = secret.get(name)
        if not isinstance(value, str) or not value.strip():
            issues.append(
                Issue("credential.required", f"Uzupełnij pole „{name}”.", f"secret.{name}")
            )
        elif len(value) > (MAX_TOKEN if kind == "oauth2_browser" else MAX_SECRET):
            issues.append(
                Issue("credential.too_long", "Wartość jest zbyt długa.", f"secret.{name}")
            )
    for extra in sorted(set(secret) - req_secret - opt_secret):
        issues.append(
            Issue("credential.unknown_field", f"Nieznane pole „{extra}”.", f"secret.{extra}")
        )
    for name in sorted(req_meta):
        if not isinstance(meta.get(name), str) or not meta[name].strip():
            issues.append(Issue("credential.required", f"Uzupełnij pole „{name}”.", f"meta.{name}"))
    for extra in sorted(set(meta) - req_meta - opt_meta):
        issues.append(
            Issue("credential.unknown_field", f"Nieznane pole „{extra}”.", f"meta.{extra}")
        )
    if kind == "api_key":
        location = meta.get("location", "header")
        if location not in ("header", "query"):
            issues.append(
                Issue("credential.location", "Miejsce klucza: header albo query.", "meta.location")
            )
        header_name = meta.get("name", "X-API-Key")
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", str(header_name)):
            issues.append(
                Issue("credential.name", "Niepoprawna nazwa nagłówka/parametru.", "meta.name")
            )
        meta = {"location": location, "name": header_name}
    if kind == "oauth2_client_credentials":
        meta = {**meta, "client_auth": meta.get("client_auth") or CLIENT_AUTH[0]}
        if meta["client_auth"] not in CLIENT_AUTH:
            issues.append(Issue("credential.client_auth", "Nieznany sposób.", "meta.client_auth"))
    if kind == "oauth2_jwt":
        meta = {**meta, "grant": meta.get("grant") or JWT_GRANTS[0]}
        meta["algorithm"] = meta.get("algorithm") or JWT_ALGORITHMS[0]
        if meta["grant"] not in JWT_GRANTS:
            issues.append(Issue("credential.grant", "Nieznany sposób wymiany.", "meta.grant"))
        if meta["algorithm"] not in JWT_ALGORITHMS:
            issues.append(Issue("credential.algorithm", "Nieznany algorytm.", "meta.algorithm"))
        key = secret.get("private_key")
        if with_secret and key and not _private_key_ok(str(key)):
            issues.append(
                Issue(
                    "credential.private_key",
                    "Klucz prywatny nie jest poprawnym PEM (bez hasła).",
                    "secret.private_key",
                )
            )
    if kind == "key_pair" and with_secret and secret.get("private_key"):
        if not _private_key_ok(str(secret["private_key"]), str(secret.get("passphrase") or "")):
            issues.append(
                Issue(
                    "credential.private_key",
                    "Klucz prywatny nie jest poprawnym PEM albo hasło do klucza nie pasuje.",
                    "secret.private_key",
                )
            )
    if kind == "sigv4":
        meta = {**meta, "path_encoding": meta.get("path_encoding") or SIGV4_PATH_ENCODINGS[0]}
        if meta["path_encoding"] not in SIGV4_PATH_ENCODINGS:
            issues.append(
                Issue("credential.path_encoding", "Nieznany sposób.", "meta.path_encoding")
            )
        for name in ("region", "service"):
            value = str(meta.get(name) or "").strip()
            meta[name] = value
            if value and not SIGV4_SCOPE.fullmatch(value):
                issues.append(
                    Issue(
                        f"credential.{name}",
                        "Dozwolone są litery, cyfry, kropka, myślnik i podkreślenie.",
                        f"meta.{name}",
                    )
                )
        token = secret.get("session_token", "")
        if with_secret and (not isinstance(token, str) or len(token) > MAX_SECRET):
            issues.append(
                Issue("credential.too_long", "Wartość jest zbyt długa.", "secret.session_token")
            )
    for name, value in meta.items():
        if len(str(value)) > MAX_META:
            issues.append(Issue("credential.too_long", "Wartość jest zbyt długa.", f"meta.{name}"))
    if issues:
        raise ValidationFailed("Popraw dane poświadczenia.", issues)
    return {k: str(v) for k, v in meta.items()}


def _private_key_ok(pem: str, passphrase: str = "") -> bool:
    from cryptography.hazmat.primitives.serialization import load_pem_private_key

    try:
        load_pem_private_key(pem.strip().encode(), password=passphrase.encode() or None)
    except (ValueError, TypeError):
        return False
    return True


def clean_name(name: str) -> str:
    clean = " ".join(name.split())
    if not 2 <= len(clean) <= MAX_NAME:
        raise ValidationFailed(
            "Popraw nazwę poświadczenia.",
            [Issue("credential.name", f"Nazwa: od 2 do {MAX_NAME} znaków.", "name")],
        )
    return clean


def _seal(cred_id: str, secret: dict[str, Any]) -> str:
    return crypto.seal(secret, f"credential:{cred_id}")[crypto.SEALED]


def _open(cred: Credential) -> dict[str, str]:
    data = crypto.unseal({crypto.SEALED: cred.ciphertext}, f"credential:{cred.id}")
    return {str(k): str(v) for k, v in data.items()}


def open_secret(cred: Credential) -> dict[str, str]:
    """Sekret do ponownego logowania. Nigdy nie trafia do odpowiedzi API. Szablon bez sekretu daje pusty słownik."""
    return _open(cred) if cred.ciphertext else {}


#: ustawienia zależne od instalacji, których nie wynosimy do pliku (adres powrotu logowania w przeglądarce)
LOCAL_META = ("redirect_uri",)


def export_spec(cred: Credential) -> dict[str, Any]:
    """Poświadczenie do pliku: rodzaj i ustawienia (adresy, zakresy), bez żadnej wartości sekretu."""
    meta = {k: v for k, v in cred.meta.items() if k not in LOCAL_META}
    return {
        "name": cred.name,
        "kind": cred.kind,
        "meta": meta,
        "secret_fields": sorted(KINDS[cred.kind][0]) if cred.kind in KINDS else [],
    }


async def create_template(
    s: AsyncSession,
    *,
    name: str,
    kind: str,
    meta: dict[str, Any] | None,
    actor: Principal,
) -> Credential:
    """Poświadczenie z pliku: ustawienia są na miejscu, sekret użytkownik uzupełnia później (``has_secret`` = fałsz)."""
    new_name = clean_name(name)
    clean_meta = _validate(kind, {}, meta or {}, with_secret=False)
    if await name_taken(s, new_name):
        raise Conflict("credential.exists", "Poświadczenie o tej nazwie już istnieje.")
    cred = Credential(
        id=new_id(),
        name=new_name,
        kind=kind,
        ciphertext="",
        meta=clean_meta,
        owner_id=actor.user_id,
    )
    s.add(cred)
    await s.flush()
    audit.record(
        s,
        action="credential.import",
        actor_type=audit.ActorType.USER,
        actor_id=actor.user_id,
        target_type="credential",
        target_id=cred.id,
        data={"name": new_name, "kind": kind},
    )
    return cred


def _connected(cred: Credential) -> bool | None:
    """Logowanie w przeglądarce: czy jest token (po odłączeniu zostaje sam klient). Inne rodzaje: brak pojęcia."""
    if cred.kind != "oauth2_browser":
        return None
    try:
        return bool(cred.ciphertext) and bool(_open(cred).get("access_token"))
    except ValueError:
        # brak klucza (np. baza przywrócona bez niego): lista ma się wczytać, logowanie trzeba powtórzyć
        return False


def to_dict(cred: Credential) -> dict[str, Any]:
    """Widok bez sekretu — tylko metadane."""
    return {
        "id": cred.id,
        "name": cred.name,
        "kind": cred.kind,
        "folder_id": cred.folder_id,
        **access.sharing(cred),
        "meta": cred.meta,
        "has_secret": bool(cred.ciphertext),
        "connected": _connected(cred),
        "created_at": cred.created_at.isoformat(),
        "rotated_at": cred.rotated_at.isoformat() if cred.rotated_at else None,
    }


async def name_taken(s: AsyncSession, name: str, *, except_id: str | None = None) -> bool:
    stmt = select(Credential.id).where(func.lower(Credential.name) == name.lower())
    if except_id:
        stmt = stmt.where(Credential.id != except_id)
    return bool(await s.scalar(stmt))


async def create(
    s: AsyncSession,
    *,
    name: str,
    kind: str,
    secret: dict[str, Any],
    meta: dict[str, Any] | None,
    actor: Principal,
) -> Credential:
    new_name = clean_name(name)
    clean_meta = _validate(kind, secret, meta or {})
    if await name_taken(s, new_name):
        raise Conflict("credential.exists", "Poświadczenie o tej nazwie już istnieje.")
    cred_id = new_id()
    cred = Credential(
        id=cred_id,
        name=new_name,
        kind=kind,
        ciphertext=_seal(cred_id, secret),
        meta=clean_meta,
        owner_id=actor.user_id,
    )
    s.add(cred)
    await s.flush()
    audit.record(
        s,
        action="credential.create",
        actor_type=audit.ActorType.USER,
        actor_id=actor.user_id,
        target_type="credential",
        target_id=cred.id,
        data={"name": new_name, "kind": kind},
    )
    return cred


async def get(s: AsyncSession, cred_id: str) -> Credential:
    cred = await s.get(Credential, cred_id)
    if cred is None:
        raise NotFound("poświadczenie", cred_id)
    return cred


async def rename(s: AsyncSession, cred_id: str, name: str, actor: Principal) -> Credential:
    cred = await get(s, cred_id)
    new_name = clean_name(name)
    if await name_taken(s, new_name, except_id=cred.id):
        raise Conflict("credential.exists", "Poświadczenie o tej nazwie już istnieje.")
    before, cred.name = cred.name, new_name
    audit.record(
        s,
        action="credential.rename",
        actor_type=audit.ActorType.USER,
        actor_id=actor.user_id,
        target_type="credential",
        target_id=cred.id,
        data={"before": before, "after": new_name},
    )
    return cred


async def rotate(
    s: AsyncSession,
    cred_id: str,
    secret: dict[str, Any],
    actor: Principal,
    meta: dict[str, Any] | None = None,
    kind: str | None = None,
) -> Credential:
    cred = await get(s, cred_id)
    new_kind = kind or cred.kind
    changed = new_kind != cred.kind
    # zmiana rodzaju wymaga kompletu danych nowego rodzaju, stare meta nie pasuje
    base_meta = {} if changed else cred.meta
    if not changed and not secret and not cred.ciphertext and meta is not None:
        # szablon z paczki bez sekretu: zmiana samych ustawień (adresy, zakresy), sekret uzupełni logowanie
        cred.meta = _validate(new_kind, {}, meta, with_secret=False)
        audit.record(
            s,
            action="credential.rotate",
            actor_type=audit.ActorType.USER,
            actor_id=actor.user_id,
            target_type="credential",
            target_id=cred.id,
            data={"name": cred.name, "kind": new_kind},
        )
        return cred
    if not changed and not secret:
        if not cred.ciphertext:
            raise ValidationFailed(
                "Uzupełnij dane poświadczenia.",
                [Issue("credential.secret_missing", "Podaj sekret tego poświadczenia.", "secret")],
            )
        secret = _open(cred)  # zmiana samych ustawień (meta) zostawia login i hasło
    # odłączone logowanie nie ma tokenu: zmiana adresów nie może go wymagać
    detached = new_kind == "oauth2_browser" and not secret.get("access_token")
    clean_meta = _validate(
        new_kind, secret, meta if meta is not None else base_meta, with_secret=not detached
    )
    cred.kind = new_kind
    cred.ciphertext = _seal(cred.id, secret)
    cred.meta = clean_meta
    cred.rotated_at = utcnow()
    audit.record(
        s,
        action="credential.rotate",
        actor_type=audit.ActorType.USER,
        actor_id=actor.user_id,
        target_type="credential",
        target_id=cred.id,
        data={"name": cred.name, "kind": new_kind},
    )
    return cred


async def disconnect(s: AsyncSession, cred_id: str, actor: Principal) -> Credential:
    """Odbiera zapisane logowanie w przeglądarce: tokeny znikają, klient i adresy zostają.

    Agenci i usługi dostają wtedy „logowanie wygasło” aż do ponownego zalogowania.
    """
    cred = await get(s, cred_id)
    if cred.kind != "oauth2_browser":
        raise DomainError("credential.kind", "To poświadczenie nie loguje się w przeglądarce.")
    secret = {
        k: v
        for k, v in _open(cred).items()
        if k not in ("access_token", "refresh_token", "expires_at")
    }
    cred.ciphertext = _seal(cred.id, secret)
    cred.rotated_at = utcnow()
    audit.record(
        s,
        action="credential.disconnect",
        actor_type=audit.ActorType.USER,
        actor_id=actor.user_id,
        target_type="credential",
        target_id=cred.id,
        data={"name": cred.name},
    )
    return cred


async def delete(
    s: AsyncSession, cred_id: str, actor: Principal, usage_checks: list[UsageCheck]
) -> None:
    cred = await get(s, cred_id)
    used_by: list[str] = []
    for check in usage_checks:
        used_by += await check(s, cred.id)
    if used_by:
        raise Conflict(
            "credential.in_use",
            "To poświadczenie jest używane: " + ", ".join(sorted(used_by)[:5]) + ".",
        )
    await s.delete(cred)
    audit.record(
        s,
        action="credential.delete",
        actor_type=audit.ActorType.USER,
        actor_id=actor.user_id,
        target_type="credential",
        target_id=cred_id,
        data={"name": cred.name},
    )


async def search(
    s: AsyncSession,
    q: str = "",
    kind: str | None = None,
    limit: int = 20,
    offset: int = 0,
    actor: Principal | None = None,
    scope: str = "all",
) -> tuple[list[Credential], int]:
    stmt = select(Credential)
    if actor is not None:
        stmt = shared.apply_filters(stmt, Credential, actor, scope=scope)
    if q.strip():
        stmt = stmt.where(contains(Credential.name, q))
    if kind:  # kilka rodzajów po przecinku
        stmt = stmt.where(Credential.kind.in_(kind.split(",")))
    total = await s.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = await s.scalars(stmt.order_by(func.lower(Credential.name)).limit(limit).offset(offset))
    return list(rows), int(total or 0)


async def _usable(s: AsyncSession, cred_id: str) -> Credential:
    """Poświadczenie, które istnieje i ma sekret (bez jego otwierania)."""
    cred = await s.get(Credential, cred_id)
    if cred is None:
        raise DomainError(
            "credential.missing",
            "Poświadczenie usługi zostało usunięte. Dodaj je ponownie w Konfiguracji.",
        )
    if not cred.ciphertext:
        raise DomainError(
            "credential.empty",
            f"Poświadczenie „{cred.name}” nie ma jeszcze sekretu. Otwórz je w Poświadczeniach "
            "i uzupełnij dane.",
        )
    return cred


class CredentialStore:
    """Odszyfrowanie poświadczenia dla wywołania usługi (jedyny punkt dostępu do sekretu)."""

    def __init__(
        self,
        sessionmaker: async_sessionmaker[AsyncSession],
        refresher: Refresher | None = None,
    ) -> None:
        self.sessionmaker = sessionmaker
        self.refresher = refresher
        self._locks: dict[str, asyncio.Lock] = {}

    async def _fresh(self, cred_id: str, name: str) -> dict[str, str]:
        """Aktualny token logowania w przeglądarce. Jedno odświeżenie naraz, bo serwer może
        unieważnić stary token odświeżania po pierwszym użyciu."""
        expired = DomainError(
            "credential.oauth_expired",
            f"Logowanie poświadczenia „{name}” wygasło. Otwórz je w Poświadczeniach i zaloguj "
            "się ponownie.",
        )
        # druga blokada obejmuje cały klaster: dwa węzły nie odświeżą tego samego tokenu naraz
        async with (
            self._locks.setdefault(cred_id, asyncio.Lock()),
            cluster_lock(self.sessionmaker, f"credential-refresh:{cred_id}"),
        ):
            async with self.sessionmaker() as s:
                cred = await get(s, cred_id)
                secret, meta = _open(cred), dict(cred.meta)
            if not secret.get("access_token"):
                raise expired  # odłączone przez użytkownika
            expires = secret.get("expires_at")
            if not expires or int(expires) - REFRESH_SKEW > time.time():
                return secret
            if not secret.get("refresh_token") or self.refresher is None:
                raise expired
            try:
                secret = await self.refresher(secret, meta)
            except DomainError as exc:
                if exc.code == "credential.oauth_rejected":
                    raise expired from exc
                raise
            async with self.sessionmaker() as s:
                await s.execute(
                    update(Credential)
                    .where(Credential.id == cred_id)
                    .values(ciphertext=_seal(cred_id, secret))
                )
                await s.commit()
            return secret

    async def version(self, cred_id: str) -> tuple[str, str]:
        """Rodzaj i skrót wersji poświadczenia, bez otwierania sekretu, więc bez audytu użycia.

        Skrót zmienia każdy zapis sekretu albo ustawień. Zmiana samej nazwy go nie rusza. Do okresowego sprawdzania,
        czy coś się zmieniło. Usunięte albo puste poświadczenie zgłasza ten sam błąd co ``resolve``.
        """
        async with self.sessionmaker() as s:
            cred = await _usable(s, cred_id)
            raw = json.dumps([cred.kind, cred.meta, cred.ciphertext], sort_keys=True)
            return cred.kind, hashlib.sha256(raw.encode()).hexdigest()

    async def resolve(
        self, cred_id: str, *, run_id: str | None = None, audit_in: AsyncSession | None = None
    ) -> ResolvedCredential:
        """``audit_in``: ślad użycia trafia do tej sesji (i do jej transakcji), gdy wołający może trzymać zapis."""
        world.forbid("credentials.resolve", "Bliźniak nie otwiera poświadczeń.")
        async with self.sessionmaker() as s:
            cred = await _usable(s, cred_id)
            try:
                secret = _open(cred)
            except Exception as exc:  # zły klucz instalacji / uszkodzony szyfrogram
                raise DomainError(
                    "credential.unreadable",
                    f"Nie można odczytać poświadczenia „{cred.name}”. Wprowadź je ponownie albo "
                    "przywróć poprzedni klucz szyfrowania (ABPM_SECRET_KEY_PREVIOUS).",
                    technical=type(exc).__name__,
                ) from exc
            audit.record(
                audit_in or s,
                action="credential.use",
                actor_type=audit.ActorType.SYSTEM,
                target_type="credential",
                target_id=cred.id,
                run_id=run_id,
                data={"name": cred.name},
            )
            await s.commit()
            resolved = ResolvedCredential(
                id=cred.id, name=cred.name, kind=cred.kind, secret=secret, meta=cred.meta
            )
        if resolved.kind == "oauth2_browser":
            resolved.secret = await self._fresh(resolved.id, resolved.name)
        return resolved
