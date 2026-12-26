# SPDX-License-Identifier: LicenseRef-ABPM
"""Audyt (A04): zapis akcji z sanitizacją, zapytania i eksport JSON/CSV."""

from __future__ import annotations

import csv
import io
import json
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Literal

from sqlalchemy import Select, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import world
from app.core.redaction import redact
from modules.audit.models import ActorType, AuditLog

Outcome = Literal["success", "failure", "denied"]
MAX_DATA_CHARS = 20_000
_CSV_DANGEROUS = ("=", "+", "-", "@", "\t", "\r")
EXPORT_COLUMNS = (
    "id",
    "ts",
    "actor_type",
    "actor_id",
    "action",
    "outcome",
    "target_type",
    "target_id",
    "run_id",
    "ip",
    "data",
)


def _bounded(data: dict[str, Any]) -> dict[str, Any]:
    clean: dict[str, Any] = redact(data, text=True)
    text = json.dumps(clean, ensure_ascii=False, default=str)
    if len(text) > MAX_DATA_CHARS:
        return {"truncated": True, "preview": text[:MAX_DATA_CHARS]}
    return clean


def record(
    session: AsyncSession,
    *,
    action: str,
    actor_type: ActorType | str,
    actor_id: str | None = None,
    outcome: Outcome = "success",
    target_type: str | None = None,
    target_id: str | None = None,
    run_id: str | None = None,
    data: dict[str, Any] | None = None,
    ip: str | None = None,
) -> AuditLog:
    """Dodaje wpis do bieżącej transakcji (zapis razem z akcją albo wcale). Wpis z przebiegu próbnego (bliźniak)
    niesie ``data.world``, więc nie da się go pomylić z prawdziwą pracą."""
    if here := world.current_id():
        data = {**(data or {}), "world": here}
    entry = AuditLog(
        action=action,
        actor_type=str(actor_type),
        actor_id=actor_id,
        outcome=outcome,
        target_type=target_type,
        target_id=target_id,
        run_id=run_id,
        data=_bounded(data or {}),
        ip=ip,
    )
    session.add(entry)
    return entry


@dataclass(frozen=True)
class AuditQuery:
    action: str | None = None
    actor_id: str | None = None
    actor_type: str | None = None
    target_type: str | None = None
    target_id: str | None = None
    run_id: str | None = None
    outcome: str | None = None
    since: datetime | None = None
    until: datetime | None = None

    def apply(self, stmt: Select[Any]) -> Select[Any]:
        for col, val in (
            (AuditLog.action, self.action),
            (AuditLog.actor_id, self.actor_id),
            (AuditLog.actor_type, self.actor_type),
            (AuditLog.target_type, self.target_type),
            (AuditLog.target_id, self.target_id),
            (AuditLog.run_id, self.run_id),
            (AuditLog.outcome, self.outcome),
        ):
            if val is not None:
                stmt = stmt.where(col == val)
        if self.since is not None:
            stmt = stmt.where(AuditLog.ts >= self.since)
        if self.until is not None:
            stmt = stmt.where(AuditLog.ts < self.until)
        return stmt


async def query(
    session: AsyncSession, q: AuditQuery, *, limit: int = 100, offset: int = 0
) -> tuple[list[AuditLog], int]:
    total = await session.scalar(q.apply(select(func.count()).select_from(AuditLog)))
    rows = await session.scalars(
        q.apply(select(AuditLog))
        .order_by(AuditLog.ts.desc(), AuditLog.id)
        .limit(limit)
        .offset(offset)
    )
    return list(rows), int(total or 0)


def to_dict(entry: AuditLog) -> dict[str, Any]:
    return {
        "id": entry.id,
        "ts": entry.ts.isoformat().replace("+00:00", "Z"),
        "actor_type": entry.actor_type,
        "actor_id": entry.actor_id,
        "action": entry.action,
        "outcome": entry.outcome,
        "target_type": entry.target_type,
        "target_id": entry.target_id,
        "run_id": entry.run_id,
        "ip": entry.ip,
        "data": entry.data,
    }


def _csv_safe(value: Any) -> str:
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, default=str)
    if text and text.startswith(_CSV_DANGEROUS):
        return "'" + text  # ochrona przed formułami w arkuszach
    return text


def export_csv(entries: list[AuditLog]) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(EXPORT_COLUMNS)
    for e in entries:
        d = to_dict(e)
        writer.writerow([_csv_safe(d[c]) if d[c] is not None else "" for c in EXPORT_COLUMNS])
    return buf.getvalue()


def export_json(entries: list[AuditLog]) -> str:
    return json.dumps([to_dict(e) for e in entries], ensure_ascii=False, indent=2)
