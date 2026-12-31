# SPDX-License-Identifier: LicenseRef-ABPM
"""Klienci API danych: OAuth 2.0 client credentials (RFC 6749 §4.4) dla systemów, które same pobierają rekordy.

Klient widzi tylko wybrane obiekty z włączonym API. Token (JWT ES256, 1 h, własny ``aud``) nie działa na żadnej
innej trasie, a każde żądanie sprawdza w bazie, czy klient istnieje i czy token pochodzi z obecnego sekretu.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
import time
from typing import Any

import jwt
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import utcnow
from app.core.errors import Conflict, Issue, NotFound, ValidationFailed
from modules import audit, objects, triggers
from modules.external_api.models import ExtApiClient
from modules.external_api.oauth import TokenError
from modules.identity import Principal

AUDIENCE = "xbpm-data"
TOKEN_TTL = 3600
CLIENT_PREFIX = "xbpm_api_"
SCOPE = "data.read"
MAX_CLIENTS = 500
MAX_OBJECTS = 200


def _hash(secret: str) -> str:
    return hashlib.sha256(secret.encode()).hexdigest()


def is_data_client(client_id: str) -> bool:
    return client_id.startswith(CLIENT_PREFIX)


def is_data_token(token: str) -> bool:
    """Czy token twierdzi, że jest tokenem klienta danych (bez sprawdzania podpisu, to robi ``verify``)."""
    try:
        claims = jwt.decode(token, options={"verify_signature": False})
    except jwt.PyJWTError:
        return False
    return claims.get("aud") == AUDIENCE


async def to_dict(s: AsyncSession, client: ExtApiClient) -> dict[str, Any]:
    found, _ = await objects.search(s, limit=MAX_OBJECTS, ids=list(client.object_ids))
    return {
        "id": client.id,
        "name": client.name,
        "client_id": client.client_id,
        "objects": [
            {"id": o.id, "key": o.key, "name": o.name, "api_enabled": o.api_enabled} for o in found
        ],
        "created_at": client.created_at.isoformat(),
        "last_used_at": client.last_used_at.isoformat() if client.last_used_at else None,
    }


async def list_clients(s: AsyncSession, object_id: str | None = None) -> list[ExtApiClient]:
    rows = list(await s.scalars(select(ExtApiClient).order_by(func.lower(ExtApiClient.name))))
    return [r for r in rows if object_id is None or object_id in r.object_ids]


async def get(s: AsyncSession, row_id: str) -> ExtApiClient:
    client = await s.get(ExtApiClient, row_id)
    if client is None:
        raise NotFound("klient API", row_id)
    return client


async def _check(
    s: AsyncSession,
    actor: Principal,
    name: str,
    object_ids: list[str],
    except_id: str | None,
    before: list[str] | None = None,
) -> tuple[str, list[str]]:
    name = name.strip()
    if not name:
        raise ValidationFailed(
            "Podaj nazwę klienta.",
            [Issue("external_api.client_name", "Podaj nazwę klienta.", "name")],
        )
    stmt = select(ExtApiClient.id).where(func.lower(ExtApiClient.name) == name.lower())
    if except_id:
        stmt = stmt.where(ExtApiClient.id != except_id)
    if await s.scalar(stmt):
        raise Conflict("external_api.client_exists", "Klient o tej nazwie już istnieje.")
    ids = list(dict.fromkeys(object_ids))
    found, _ = await objects.search(s, limit=MAX_OBJECTS, ids=ids)
    if len(found) != len(ids):
        raise ValidationFailed(
            "Popraw listę obiektów.",
            [Issue("external_api.client_object", "Któregoś z obiektów już nie ma.", "object_ids")],
        )
    await objects.access.ensure_usable_refs(s, actor, ids, "object_ids", before)
    return name, ids


def _audit(s: AsyncSession, actor: Principal, action: str, client: ExtApiClient) -> None:
    audit.record(
        s,
        action=action,
        actor_type=audit.ActorType.USER,
        actor_id=actor.user_id,
        target_type="ext_api_client",
        target_id=client.id,
        data={"name": client.name, "objects": list(client.object_ids)},
    )


async def create(
    s: AsyncSession, actor: Principal, name: str, object_ids: list[str]
) -> tuple[ExtApiClient, str]:
    """Nowy klient. Sekret widać tylko w tej odpowiedzi."""
    name, ids = await _check(s, actor, name, object_ids, None)
    if len(await list_clients(s)) >= MAX_CLIENTS:
        raise Conflict("external_api.client_limit", "Osiągnięto limit klientów API.")
    secret = secrets.token_urlsafe(32)
    client = ExtApiClient(
        name=name,
        client_id=f"{CLIENT_PREFIX}{secrets.token_hex(8)}",
        secret_hash=_hash(secret),
        object_ids=ids,
        created_by=actor.user_id,
    )
    s.add(client)
    await s.flush()
    _audit(s, actor, "ext.api_client_create", client)
    return client, secret


async def update(
    s: AsyncSession, actor: Principal, row_id: str, name: str, object_ids: list[str]
) -> ExtApiClient:
    client = await get(s, row_id)
    client.name, client.object_ids = await _check(
        s, actor, name, object_ids, row_id, list(client.object_ids)
    )
    _audit(s, actor, "ext.api_client_update", client)
    return client


async def detach(s: AsyncSession, actor: Principal, row_id: str, object_id: str) -> None:
    """Odbiera klientowi jeden obiekt (także taki, którego już nie ma)."""
    client = await get(s, row_id)
    client.object_ids = [x for x in client.object_ids if x != object_id]
    _audit(s, actor, "ext.api_client_update", client)


async def new_secret(s: AsyncSession, actor: Principal, row_id: str) -> tuple[ExtApiClient, str]:
    """Nowy sekret. Stary i tokeny wydane za niego przestają działać od razu."""
    client = await get(s, row_id)
    secret = secrets.token_urlsafe(32)
    client.secret_hash = _hash(secret)
    _audit(s, actor, "ext.api_client_secret", client)
    return client, secret


async def delete(s: AsyncSession, actor: Principal, row_id: str) -> None:
    client = await get(s, row_id)
    _audit(s, actor, "ext.api_client_delete", client)
    await s.delete(client)


def _version(client: ExtApiClient) -> str:
    """Odcisk sekretu w tokenie: po wymianie sekretu stare tokeny nie pasują."""
    return _hash(client.secret_hash)[:16]


async def issue_token(s: AsyncSession, client_id: str, secret: str) -> dict[str, Any]:
    client = await s.scalar(select(ExtApiClient).where(ExtApiClient.client_id == client_id))
    # porównanie także dla nieistniejącego klienta, by czas odpowiedzi nie zdradzał istnienia
    wanted = client.secret_hash if client else _hash("-")
    if not hmac.compare_digest(wanted, _hash(secret)) or client is None:
        raise TokenError("invalid_client", 401)
    now = int(time.time())
    token = await triggers.sign_jwt(
        s,
        {
            "sub": client.id,
            "aud": AUDIENCE,
            "sv": _version(client),
            "scope": SCOPE,
            "iat": now,
            "exp": now + TOKEN_TTL,
            "jti": secrets.token_hex(8),
        },
    )
    client.last_used_at = utcnow()
    await s.commit()
    return {"access_token": token, "token_type": "Bearer", "expires_in": TOKEN_TTL, "scope": SCOPE}


async def allowed_objects(s: AsyncSession, client: ExtApiClient) -> frozenset[str]:
    """Obiekty klienta, które nadal widzi osoba, która go dodała (utrata dostępu odcina też klienta)."""
    viewer = await objects.access.principal(s, client.created_by)
    hidden = await objects.access.hidden_from(s, viewer)
    return frozenset(client.object_ids) - hidden


async def verify(s: AsyncSession, token: str) -> ExtApiClient:
    """Klient, do którego należy token. ``triggers.AuthRejected``, gdy token jest zły albo nieaktualny."""
    claims = await triggers.verify_jwt(s, token, AUDIENCE)
    client = await s.get(ExtApiClient, str(claims["sub"]))
    if client is None:
        raise triggers.AuthRejected("klient usunięty")
    if claims.get("sv") != _version(client):
        raise triggers.AuthRejected("sekret klienta wymieniony")
    return client
