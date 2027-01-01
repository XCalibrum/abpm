# SPDX-License-Identifier: LicenseRef-ABPM
"""Przeszyfrowanie wszystkich sekretów w bazie na bieżący klucz (rotacja klucza, ADR-010).

Kolejność: nowy klucz w ``ABPM_SECRET_KEY`` (albo nowy plik ``ABPM_SECRET_KEY_FILE``), stary w
``ABPM_SECRET_KEY_PREVIOUS``, potem ``python -m app.key_rotation`` przy zatrzymanym API. Po udanym przebiegu stary klucz
można usunąć z ``ABPM_SECRET_KEY_PREVIOUS``. Przebieg jest idempotentny: wartości już na bieżącym kluczu zostają.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core import crypto
from modules import effects, guests, objects, twin
from modules.credentials import Credential
from modules.identity import IdentityProvider
from modules.mcp_gateway import McpServer
from modules.triggers import OAuthKey, TriggerService

BATCH = 500


def _raw(text: str | None, context: str) -> str | None:
    """Szyfrogram zapisany jako sam napis (bez ``{"$sealed": …}``)."""
    if not text:
        return text
    wrapped = {crypto.SEALED: text}
    return (
        crypto.rotate(wrapped, context)[crypto.SEALED] if crypto.needs_rotation(wrapped) else text
    )


async def _each(s: AsyncSession, model: Any, change: Callable[[Any], bool]) -> int:
    """Przechodzi tabelę porcjami po id i zapisuje porcję po porcji. Zwraca liczbę zmienionych wierszy."""
    changed, last = 0, ""
    key = model.kid if model is OAuthKey else model.id
    while True:
        rows = list(await s.scalars(select(model).where(key > last).order_by(key).limit(BATCH)))
        if not rows:
            return changed
        for row in rows:
            changed += bool(change(row))
        last = rows[-1].kid if model is OAuthKey else rows[-1].id
        await s.commit()


def _credential(row: Credential) -> bool:
    new = _raw(row.ciphertext, f"credential:{row.id}")
    if new == row.ciphertext:
        return False
    row.ciphertext = new or row.ciphertext
    return True


def _provider(row: IdentityProvider) -> bool:
    if not row.secret or not crypto.needs_rotation(row.secret):
        return False
    row.secret = crypto.rotate(row.secret, "identity_provider")
    return True


def _mcp(row: McpServer) -> bool:
    new = {k: _raw(v, f"mcp_env:{row.id}:{k}") for k, v in (row.env_sealed or {}).items()}
    if new == row.env_sealed:
        return False
    row.env_sealed = new
    return True


def _oauth_key(row: OAuthKey) -> bool:
    new = _raw(row.private_sealed, f"oauth-key:{row.kid}")
    if new == row.private_sealed:
        return False
    row.private_sealed = new or row.private_sealed
    return True


def _trigger(row: TriggerService) -> bool:
    sealed = (row.config or {}).get("token_sealed")
    new = _raw(sealed, f"trigger:{row.id}")
    if not sealed or new == sealed:
        return False
    row.config = {**row.config, "token_sealed": new}
    return True


async def rotate_all(sessionmaker: async_sessionmaker[AsyncSession]) -> dict[str, int]:
    """Przeszyfrowuje sekrety każdej tabeli. Zwraca liczbę zmienionych wierszy na tabelę."""
    steps: list[tuple[str, Any, Callable[[Any], bool]]] = [
        ("credentials", Credential, _credential),
        ("identity_providers", IdentityProvider, _provider),
        ("mcp_servers", McpServer, _mcp),
        ("oauth_keys", OAuthKey, _oauth_key),
        ("trigger_services", TriggerService, _trigger),
    ]
    out: dict[str, int] = {}
    async with sessionmaker() as s:
        for name, model, change in steps:
            out[name] = await _each(s, model, change)
        out["object_records"] = await objects.reseal_confidential(s)
        out["twin_records"] = await twin.reseal(s)
        out["effects"] = await effects.reseal(s)
        out["guests"] = await guests.reseal(s)
    return out


async def _main() -> None:
    from app.core import db_target
    from app.core.config import Settings
    from app.core.db import Database

    settings = Settings()
    crypto.configure(settings.resolved_secret_key(), settings.previous_secret_keys())
    db = Database(db_target.effective_url(settings))
    try:
        counts = await rotate_all(db.sessionmaker)
    finally:
        await db.dispose()
    if db_target.reseal(settings):
        counts["database_target"] = 1
    for name, count in counts.items():
        print(f"{name}: przeszyfrowano {count}")


if __name__ == "__main__":
    asyncio.run(_main())
