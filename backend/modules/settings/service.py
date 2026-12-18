# SPDX-License-Identifier: LicenseRef-ABPM
"""Odczyt i zapis ustawień systemowych: wartości domyślne z rejestru, walidacja, audyt.

Źródło: xbpm ``modules/settings/service.py`` (bez zmian logiki; model i audyt z modułów XBPM).
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import local_dirs
from app.core.db import utcnow
from app.core.errors import DomainError, Issue
from modules import audit
from modules.settings.models import SystemSetting
from modules.settings.registry import REGISTRY, SettingDef


def unknown_key(key: str) -> DomainError:
    return DomainError(
        "settings.unknown_key", f"Nie ma ustawienia „{key}”.", technical=key, status_code=404
    )


def invalid_value(definition: SettingDef, reason: str) -> DomainError:
    return DomainError(
        "settings.invalid_value",
        f"Ta wartość nie jest dozwolona. {reason}",
        issues=[Issue("settings.invalid_value", reason, "value")],
        status_code=422,
    )


def _item(d: SettingDef, row: SystemSetting | None) -> dict[str, Any]:
    value = d.default
    if row is not None and d.check(row.value) is None:  # wartość uszkodzona ręcznie → domyślna
        value = row.value
    updated_at: datetime | None = row.updated_at if row else None
    return {
        "key": d.key,
        **d.describe(),
        "value": value,
        "updated_at": updated_at,
        "updated_by": row.updated_by if row else None,
    }


async def list_items(s: AsyncSession) -> list[dict[str, Any]]:
    rows = {r.key: r for r in (await s.execute(select(SystemSetting))).scalars()}
    return [_item(d, rows.get(d.key)) for d in REGISTRY.values()]


async def get_value(s: AsyncSession, key: str) -> Any:
    d = REGISTRY.get(key)
    if d is None:
        raise unknown_key(key)
    return _item(d, await s.get(SystemSetting, key))["value"]


async def put(
    s: AsyncSession, key: str, value: Any, *, user_id: str, username: str
) -> dict[str, Any]:
    d = REGISTRY.get(key)
    if d is None:
        raise unknown_key(key)
    reason = d.check(value)
    if reason is None and d.kind == "path" and value and local_dirs.touches_data_dir(value):
        # załącznik czatu albo plik agenta nazwany claude.exe nie może stać się programem XBPM
        reason = "Program nie może leżeć w katalogu danych XBPM."
    if reason is not None:
        raise invalid_value(d, reason)
    row = await s.get(SystemSetting, key)
    before = _item(d, row)["value"]
    if row is None:
        row = SystemSetting(key=key, value=value)
        s.add(row)
    row.value = value
    row.updated_at = utcnow()
    row.updated_by_id = user_id
    row.updated_by = username
    audit.record(
        s,
        action="settings.update",
        actor_type=audit.ActorType.USER,
        actor_id=user_id,
        target_type="setting",
        target_id=key,
        data={"key": key, "before": before, "after": value},
    )
    await s.commit()
    return _item(d, row)
