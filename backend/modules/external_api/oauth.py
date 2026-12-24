# SPDX-License-Identifier: LicenseRef-ABPM
"""OAuth 2.0 Authorization Code + PKCE dla aplikacji zewnętrznych (RFC 6749, RFC 7636, RFC 8252, RFC 9700).

Przepływ: aplikacja otwiera stronę zgody XBPM (``/oauth/authorize`` w UI). Zalogowana osoba widzi nazwę aplikacji
i zakresy, po zgodzie dostaje kod (5 min, jednorazowy) przekazany na dokładnie ten adres zwrotny, który zna XBPM.
Aplikacja wymienia kod z ``code_verifier`` na token dostępu (JWT ES256, 15 min) i token odświeżający (rotowany
przy każdym użyciu). Zgodę unieważnia: odebranie dostępu, zmiana hasła, wyłączenie konta, powtórne użycie kodu
albo starego tokenu odświeżającego.
"""

from __future__ import annotations

import base64
import hashlib
import re
import secrets
import time
from dataclasses import dataclass
from datetime import timedelta
from typing import Any, NoReturn
from urllib.parse import urlencode

from sqlalchemy import delete, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import utcnow
from app.core.errors import DomainError
from modules import audit, triggers
from modules.external_api import clients
from modules.external_api.clients import Client
from modules.external_api.models import ExtAuthCode, ExtGrant
from modules.identity import User, new_id

AUDIENCE = "xbpm-ext"
CODE_TTL = timedelta(minutes=5)
ACCESS_TTL = 900
REFRESH_IDLE = timedelta(days=30)
#: Salesforce odświeża token równolegle w kilku transakcjach z tą samą kopią. Przez chwilę po rotacji spóźniona
#: prośba tej aplikacji dostaje tylko odmowę, bez odbierania zgody
RACE_GRACE = timedelta(seconds=30)
RACING_CLIENTS = frozenset({"xbpm-salesforce"})
#: ``code_verifier`` i ``code_challenge``: 43 do 128 znaków bez dopełnienia (RFC 7636 §4.1)
_PKCE = re.compile(r"[A-Za-z0-9\-._~]{43,128}")
_STATE = re.compile(r"[\x21-\x7e]{1,2048}")


def digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def password_tag(user: User) -> str:
    """Odcisk hasła: zmiana hasła (także reset przez administratora) daje inny odcisk i unieważnia zgody."""
    return digest(f"{user.id}:{user.password_hash or ''}")


def _rowcount(result: Any) -> int:
    return int(getattr(result, "rowcount", 0) or 0)


def s256(verifier: str) -> str:
    raw = hashlib.sha256(verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


class TokenError(Exception):
    """Błąd punktu tokenu w formacie RFC 6749 §5.2."""

    def __init__(self, error: str, status: int = 400) -> None:
        super().__init__(error)
        self.error, self.status = error, status


class RedirectError(Exception):
    """Błąd żądania autoryzacji, który wolno odesłać aplikacji (adres zwrotny jest już sprawdzony)."""

    def __init__(self, error: str, redirect: str) -> None:
        super().__init__(error)
        self.error, self.redirect = error, redirect


@dataclass(frozen=True)
class AuthRequest:
    client: Client
    redirect_uri: str
    scopes: list[str]
    state: str
    challenge: str

    def back(self, **params: str) -> str:
        sep = "&" if "?" in self.redirect_uri else "?"
        return f"{self.redirect_uri}{sep}{urlencode({**params, 'state': self.state})}"


async def check_request(
    s: AsyncSession, q: dict[str, str], own_origins: frozenset[str] = frozenset()
) -> AuthRequest:
    """Sprawdza żądanie autoryzacji. Nieznany klient albo obcy adres zwrotny: błąd na stronie XBPM (nigdy
    przekierowanie, bo adres mógł podać napastnik). Pozostałe błędy wracają do aplikacji (``RedirectError``)."""
    client = clients.get(q.get("client_id", ""))
    redirect_uri = q.get("redirect_uri", "")
    if client is None or not await clients.redirect_allowed(s, client, redirect_uri, own_origins):
        raise DomainError(
            "ext.bad_client",
            "Ta aplikacja nie jest dopuszczona w XBPM albo podała nieznany adres powrotu. "
            "Poproś administratora o sprawdzenie Ustawień, zakładka System.",
            status_code=400,
        )
    state = q.get("state", "")
    req = AuthRequest(client, redirect_uri, [], state, q.get("code_challenge", ""))

    def fail(error: str) -> RedirectError:
        return RedirectError(error, req.back(error=error))

    if not _STATE.fullmatch(state):
        raise fail("invalid_request")
    if q.get("response_type") != "code":
        raise fail("unsupported_response_type")
    if q.get("code_challenge_method") != "S256" or not _PKCE.fullmatch(req.challenge):
        raise fail("invalid_request")
    scopes = clients.parse_scopes(q.get("scope", ""))
    if scopes is None:
        raise fail("invalid_scope")
    return AuthRequest(client, redirect_uri, scopes, state, req.challenge)


async def approve(s: AsyncSession, user_id: str, req: AuthRequest, ip: str | None) -> str:
    """Zapisuje kod i zwraca adres powrotu z kodem."""
    code = secrets.token_urlsafe(32)
    s.add(
        ExtAuthCode(
            code_digest=digest(code),
            user_id=user_id,
            client_id=req.client.id,
            redirect_uri=req.redirect_uri,
            scopes=req.scopes,
            challenge=req.challenge,
            expires_at=utcnow() + CODE_TTL,
        )
    )
    # stare kody (także nieużyte) nie leżą w bazie
    await s.execute(delete(ExtAuthCode).where(ExtAuthCode.expires_at < utcnow() - CODE_TTL))
    audit.record(
        s,
        action="ext.consent",
        actor_type="user",
        actor_id=user_id,
        target_type="ext_client",
        target_id=req.client.id,
        data={"scopes": req.scopes},
        ip=ip,
    )
    await s.commit()
    return req.back(code=code)


async def _access_token(s: AsyncSession, grant: ExtGrant) -> str:
    now = int(time.time())
    return await triggers.sign_jwt(
        s,
        {
            "sub": grant.user_id,
            "aud": AUDIENCE,
            "azp": grant.client_id,
            "gid": grant.id,
            "scope": " ".join(grant.scopes),
            "iat": now,
            "exp": now + ACCESS_TTL,
            "jti": secrets.token_hex(8),
        },
    )


async def _tokens(s: AsyncSession, grant: ExtGrant) -> dict[str, Any]:
    refresh = f"xr_{secrets.token_urlsafe(32)}"
    if grant.refresh_digest:
        # rotacja warunkowa: dwa równoczesne odświeżenia tym samym tokenem (także na dwóch węzłach albo na
        # PostgreSQL) nie dostaną obu nowych tokenów, przegrany dostaje ``invalid_grant``
        old = grant.refresh_digest
        done = await s.execute(
            update(ExtGrant)
            .where(ExtGrant.id == grant.id, ExtGrant.refresh_digest == old)
            .values(
                refresh_digest=digest(refresh),
                previous_digest=old,
                refresh_expires_at=utcnow() + REFRESH_IDLE,
                last_used_at=utcnow(),
            )
            .execution_options(synchronize_session=False)
        )
        if _rowcount(done) != 1:
            await s.rollback()
            raise TokenError("invalid_grant")
        await s.refresh(grant)
    else:
        grant.refresh_digest = digest(refresh)
        grant.refresh_expires_at = utcnow() + REFRESH_IDLE
        grant.last_used_at = utcnow()
        await s.flush()
    access = await _access_token(s, grant)
    await s.commit()
    return {
        "access_token": access,
        "token_type": "Bearer",
        "expires_in": ACCESS_TTL,
        "refresh_token": refresh,
        "scope": " ".join(grant.scopes),
    }


async def _burn(s: AsyncSession, code_digest: str) -> NoReturn:
    """Kod przechwycony i użyty drugi raz: zgoda wydana nim przepada (RFC 6749 §4.1.2)."""
    row = await s.get(ExtAuthCode, code_digest, populate_existing=True)
    if row is not None and row.grant_id:
        await s.execute(delete(ExtGrant).where(ExtGrant.id == row.grant_id))
    await s.commit()
    raise TokenError("invalid_grant")


async def exchange_code(
    s: AsyncSession,
    client_id: str,
    code: str,
    redirect_uri: str,
    verifier: str,
    meta: dict[str, str],
) -> dict[str, Any]:
    row = await s.get(ExtAuthCode, digest(code)) if code else None
    if row is None or row.client_id != client_id:
        raise TokenError("invalid_grant")
    if row.used:
        await _burn(s, row.code_digest)
    if row.expires_at <= utcnow() or row.redirect_uri != redirect_uri:
        raise TokenError("invalid_grant")
    if not _PKCE.fullmatch(verifier) or not secrets.compare_digest(s256(verifier), row.challenge):
        raise TokenError("invalid_grant")
    user = await s.get(User, row.user_id)
    if user is None or not user.is_active:
        raise TokenError("invalid_grant")
    gid = new_id()
    # zużycie kodu warunkowe: z dwóch równoczesnych wymian tego samego kodu wygrywa jedna
    done = await s.execute(
        update(ExtAuthCode)
        .where(ExtAuthCode.code_digest == row.code_digest, ExtAuthCode.used.is_(False))
        .values(used=True, grant_id=gid)
        .execution_options(synchronize_session=False)
    )
    if _rowcount(done) != 1:
        # równoczesna wymiana: jedna z nich to kopia kodu, więc jak przy powtórnym użyciu zgoda przepada
        code_digest = row.code_digest
        await s.rollback()
        await _burn(s, code_digest)
    # bez zapisu przed nadaniem tokenu: skrót tokenu odświeżającego jest unikalny i nie może być pusty
    grant = ExtGrant(
        id=gid,
        user_id=user.id,
        client_id=client_id,
        scopes=list(row.scopes),
        refresh_digest="",
        password_tag=password_tag(user),
        meta=meta,
        refresh_expires_at=utcnow() + REFRESH_IDLE,
    )
    s.add(grant)
    return await _tokens(s, grant)


async def refresh(s: AsyncSession, client_id: str, token: str) -> dict[str, Any]:
    d = digest(token)
    grant = await s.scalar(
        select(ExtGrant).where(or_(ExtGrant.refresh_digest == d, ExtGrant.previous_digest == d))
    )
    if grant is None or grant.client_id != client_id:
        raise TokenError("invalid_grant")
    if grant.refresh_digest != d:
        rotated = grant.refresh_expires_at - REFRESH_IDLE
        if client_id in RACING_CLIENTS and utcnow() - rotated < RACE_GRACE:
            raise TokenError("invalid_grant")
        # stary token po rotacji: ktoś ma jego kopię, więc zgoda przepada (RFC 9700 §4.14.2)
        await s.delete(grant)
        audit.record(
            s,
            action="ext.refresh_reuse",
            actor_type="system",
            outcome="failure",
            target_type="ext_client",
            target_id=client_id,
            data={"user_id": grant.user_id},
        )
        await s.commit()
        raise TokenError("invalid_grant")
    user = await s.get(User, grant.user_id)
    if (
        grant.refresh_expires_at <= utcnow()
        or user is None
        or not user.is_active
        or grant.password_tag != password_tag(user)
    ):
        await s.delete(grant)
        await s.commit()
        raise TokenError("invalid_grant")
    return await _tokens(s, grant)


async def revoke(s: AsyncSession, client_id: str, token: str) -> None:
    """RFC 7009: odpowiedź zawsze 200, także dla nieznanego tokenu."""
    grant = await s.scalar(select(ExtGrant).where(ExtGrant.refresh_digest == digest(token)))
    if grant is not None and grant.client_id == client_id:
        await delete_grant(s, grant.user_id, grant.id, actor_type="ext_client")


async def delete_grant(
    s: AsyncSession,
    user_id: str,
    grant_id: str,
    *,
    actor_type: str = "user",
    actor_id: str | None = None,
) -> bool:
    grant = await s.get(ExtGrant, grant_id)
    if grant is None or grant.user_id != user_id:
        return False
    await s.delete(grant)
    audit.record(
        s,
        action="ext.revoke",
        actor_type=actor_type,
        actor_id=actor_id or user_id,
        target_type="ext_client",
        target_id=grant.client_id,
    )
    await s.commit()
    return True


async def list_grants(s: AsyncSession, user_id: str) -> list[dict[str, Any]]:
    rows = await s.scalars(
        select(ExtGrant).where(ExtGrant.user_id == user_id).order_by(ExtGrant.created_at.desc())
    )
    out = []
    for g in rows:
        client = clients.get(g.client_id)
        out.append(
            {
                "id": g.id,
                "client_id": g.client_id,
                "name": client.name if client else g.client_id,
                "scopes": g.scopes,
                "device": str((g.meta or {}).get("device") or ""),
                "created_at": g.created_at.isoformat(),
                "last_used_at": g.last_used_at.isoformat() if g.last_used_at else None,
            }
        )
    return out


@dataclass(frozen=True)
class Access:
    user: User
    grant: ExtGrant
    scopes: frozenset[str]


async def grant_alive(s: AsyncSession, grant_id: str) -> bool:
    """Zgoda nadal istnieje, konto aktywne i hasło bez zmian (otwarty strumień sprawdza to co chwilę)."""
    grant = await s.get(ExtGrant, grant_id)
    user = await s.get(User, grant.user_id) if grant else None
    return bool(grant and user and user.is_active and grant.password_tag == password_tag(user))


async def verify_access(s: AsyncSession, token: str) -> Access:
    """Token dostępu ważny, zgoda nadal istnieje, konto aktywne i hasło bez zmian. Błąd = ``AuthRejected``."""
    claims = await triggers.verify_jwt(s, token, AUDIENCE)
    grant = await s.get(ExtGrant, str(claims.get("gid") or ""))
    if grant is None or grant.user_id != claims["sub"] or grant.client_id != claims.get("azp"):
        raise triggers.AuthRejected("zgoda odebrana")
    user = await s.get(User, grant.user_id)
    if user is None or not user.is_active or grant.password_tag != password_tag(user):
        raise triggers.AuthRejected("konto zmienione")
    scopes = frozenset(str(claims.get("scope") or "").split()) & frozenset(grant.scopes)
    return Access(user, grant, scopes)
