# SPDX-License-Identifier: LicenseRef-ABPM
"""XBPM jako serwer OAuth dla webhooków (client credentials).

Klient ma ``client_id`` i sekret (w bazie tylko skrót SHA-256, bo sekret to 256 bitów losowości, więc wolne haszowanie
nic nie dodaje). Za sekret dostaje token JWT podpisany kluczem ES256 XBPM, przypisany do jednej usługi (``aud`` = id usługi)
i ważny ``TOKEN_TTL`` sekund. Klucze po rotacji zostają (kilka bajtów), więc nic wydanego nie przestaje działać przed czasem. Usunięcie klienta od razu odcina jego tokeny, bo odbiornik sprawdza, czy ``sub`` nadal istnieje.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import time
from typing import Any

import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import crypto
from app.core.db import utcnow
from app.core.errors import Conflict, DomainError
from modules.triggers.models import OAuthClient, OAuthKey
from modules.triggers.oauth import LEEWAY, AuthRejected

ISSUER = "abpm"
ALGORITHM = "ES256"
TOKEN_TTL = 3600


def _hash(secret: str) -> str:
    return hashlib.sha256(secret.encode()).hexdigest()


def _seal(kid: str, pem: str) -> str:
    return crypto.seal(pem, f"oauth-key:{kid}")[crypto.SEALED]


async def _new_key(s: AsyncSession) -> OAuthKey:
    private = ec.generate_private_key(ec.SECP256R1())
    pem = private.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    ).decode()
    row = OAuthKey(private_sealed="", public_jwk={})
    row.kid = secrets.token_hex(8)
    jwk = json.loads(jwt.algorithms.ECAlgorithm.to_jwk(private.public_key()))
    row.public_jwk = {**jwk, "kid": row.kid, "alg": ALGORITHM, "use": "sig"}
    row.private_sealed = _seal(row.kid, pem)
    s.add(row)
    await s.flush()
    return row


async def active_key(s: AsyncSession) -> OAuthKey:
    key = await s.scalar(
        select(OAuthKey).where(OAuthKey.active.is_(True)).order_by(OAuthKey.created_at.desc())
    )
    return key or await _new_key(s)


async def rotate_key(s: AsyncSession) -> OAuthKey:
    """Nowy klucz podpisujący. Poprzednie przestają podpisywać, ale nadal weryfikują wydane wcześniej tokeny."""
    await active_key(s)
    for old in await s.scalars(select(OAuthKey).where(OAuthKey.active.is_(True))):
        old.active = False
    return await _new_key(s)


async def jwks(s: AsyncSession) -> dict[str, Any]:
    await active_key(s)
    rows = await s.scalars(select(OAuthKey).order_by(OAuthKey.created_at))
    return {"keys": [r.public_jwk for r in rows]}


def client_to_dict(c: OAuthClient) -> dict[str, Any]:
    return {
        "id": c.id,
        "name": c.name,
        "client_id": c.client_id,
        "created_at": c.created_at.isoformat(),
        "last_used_at": c.last_used_at.isoformat() if c.last_used_at else None,
    }


async def list_clients(s: AsyncSession, service_id: str) -> list[OAuthClient]:
    return list(
        await s.scalars(
            select(OAuthClient)
            .where(OAuthClient.service_id == service_id)
            .order_by(OAuthClient.created_at)
        )
    )


async def create_client(s: AsyncSession, service_id: str, name: str) -> tuple[OAuthClient, str]:
    """Nowy klient. Sekret widać tylko w tej odpowiedzi."""
    name = name.strip()
    if any(c.name == name for c in await list_clients(s, service_id)):
        raise Conflict("triggers.client_exists", "Klient o tej nazwie już istnieje.")
    secret = secrets.token_urlsafe(32)
    client = OAuthClient(
        service_id=service_id,
        name=name,
        client_id=f"abpm_{secrets.token_hex(8)}",
        secret_hash=_hash(secret),
    )
    s.add(client)
    await s.flush()
    return client, secret


async def delete_client(s: AsyncSession, service_id: str, client_row_id: str) -> None:
    client = await s.get(OAuthClient, client_row_id)
    if client is None or client.service_id != service_id:
        raise DomainError("triggers.client_missing", "Nie ma takiego klienta.", status_code=404)
    await s.delete(client)


class TokenError(Exception):
    def __init__(self, error: str, status: int = 400) -> None:
        super().__init__(error)
        self.error, self.status = error, status


async def client_service_id(s: AsyncSession, client_id: str) -> str | None:
    """Usługa, do której należy klient."""
    return await s.scalar(select(OAuthClient.service_id).where(OAuthClient.client_id == client_id))


async def issue_token(s: AsyncSession, client_id: str, secret: str) -> dict[str, Any]:
    client = await s.scalar(select(OAuthClient).where(OAuthClient.client_id == client_id))
    # porównanie także dla nieistniejącego klienta, by czas odpowiedzi nie zdradzał istnienia
    wanted = client.secret_hash if client else _hash("-")
    if not hmac.compare_digest(wanted, _hash(secret)) or client is None:
        raise TokenError("invalid_client", 401)
    key = await active_key(s)
    pem = crypto.unseal({crypto.SEALED: key.private_sealed}, f"oauth-key:{key.kid}")
    now = int(time.time())
    token = jwt.encode(
        {
            "iss": ISSUER,
            "sub": client.client_id,
            "aud": client.service_id,
            "iat": now,
            "exp": now + TOKEN_TTL,
            "jti": secrets.token_hex(8),
        },
        str(pem),
        algorithm=ALGORITHM,
        headers={"kid": key.kid},
    )
    client.last_used_at = utcnow()
    await s.commit()
    return {"access_token": token, "token_type": "Bearer", "expires_in": TOKEN_TTL}


async def sign_jwt(s: AsyncSession, claims: dict[str, Any]) -> str:
    """Podpisuje dowolne roszczenia aktywnym kluczem XBPM (``iss`` dopisany). Dla innych odbiorców niż usługi
    wyzwalające (np. API zewnętrzne z własnym ``aud``)."""
    key = await active_key(s)
    pem = crypto.unseal({crypto.SEALED: key.private_sealed}, f"oauth-key:{key.kid}")
    return jwt.encode(
        {**claims, "iss": ISSUER}, str(pem), algorithm=ALGORITHM, headers={"kid": key.kid}
    )


async def verify_jwt(s: AsyncSession, token: str, audience: str) -> dict[str, Any]:
    """Sprawdza podpis, ``alg``, ``kid``, wydawcę, odbiorcę i czas. Błąd = ``AuthRejected``."""
    try:
        header = jwt.get_unverified_header(token)
    except jwt.PyJWTError as exc:
        raise AuthRejected("token nie jest JWT") from exc
    if header.get("alg") != ALGORITHM:
        raise AuthRejected(f"niedozwolony algorytm {header.get('alg')}")
    key = await s.get(OAuthKey, str(header.get("kid") or ""))
    if key is None:
        raise AuthRejected("nieznany kid")
    try:
        claims: dict[str, Any] = jwt.decode(
            token,
            jwt.PyJWK(key.public_jwk).key,
            algorithms=[ALGORITHM],
            audience=audience,
            issuer=ISSUER,
            leeway=LEEWAY,
            options={"require": ["exp", "iss", "aud", "sub"]},
        )
    except jwt.PyJWTError as exc:
        raise AuthRejected(f"{exc.__class__.__name__}: {exc}") from exc
    return claims


async def verify_token(s: AsyncSession, service_id: str, token: str) -> dict[str, Any]:
    """Token wydany przez XBPM dla tej usługi, od klienta, który nadal istnieje."""
    claims = await verify_jwt(s, token, service_id)
    client = await s.scalar(
        select(OAuthClient).where(
            OAuthClient.client_id == claims["sub"], OAuthClient.service_id == service_id
        )
    )
    if client is None:
        raise AuthRejected("klient usunięty")
    return claims
