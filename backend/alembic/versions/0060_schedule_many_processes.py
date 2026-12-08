# SPDX-License-Identifier: LicenseRef-ABPM
"""harmonogram uruchamia wiele procesów

``config`` usługi ``schedule`` z ``{cron, process_id, params}`` staje się
``{cron, processes: [{process_id, params}]}``. Wpis dziennika uruchomień trzymał same parametry, teraz parametry
leżą pod identyfikatorem procesu (ponowne przetworzenie wie, który proces uruchomić).

Revision ID: 0060
Revises: 0059
Create Date: 2026-12-08
"""

from __future__ import annotations

import json
from typing import Any

import sqlalchemy as sa
from alembic import op

revision = "0060"
down_revision = "0059"
branch_labels = None
depends_on = None


def _load(raw: Any) -> dict[str, Any]:
    if isinstance(raw, dict):
        return raw
    try:
        data = json.loads(raw or "{}")
    except (TypeError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _save(table: str, column: str, row_id: str, value: dict[str, Any]) -> None:
    op.get_bind().execute(
        sa.text(f"UPDATE {table} SET {column} = :v WHERE id = :i"),
        {"v": json.dumps(value, ensure_ascii=False), "i": row_id},
    )


def _schedules() -> list[tuple[str, dict[str, Any]]]:
    rows = op.get_bind().execute(
        sa.text("SELECT id, config FROM trigger_services WHERE kind = 'schedule'")
    )
    return [(sid, _load(raw)) for sid, raw in rows.all()]


def _events(service_id: str) -> list[tuple[str, dict[str, Any]]]:
    rows = op.get_bind().execute(
        sa.text("SELECT id, payload FROM trigger_events WHERE service_id = :s"), {"s": service_id}
    )
    return [(eid, _load(raw)) for eid, raw in rows.all()]


def upgrade() -> None:
    for sid, config in _schedules():
        pid = str(config.pop("process_id", "") or "")
        params = config.pop("params", None) or {}
        config["processes"] = [{"process_id": pid, "params": params}] if pid else []
        _save("trigger_services", "config", sid, config)
        if pid:
            for eid, payload in _events(sid):
                _save("trigger_events", "payload", eid, {pid: payload})


def downgrade() -> None:
    # dawna wersja zna jeden proces: zostaje pierwszy z listy
    for sid, config in _schedules():
        targets = config.pop("processes", None) or [{}]
        pid = str(targets[0].get("process_id") or "")
        config.update(process_id=pid, params=targets[0].get("params") or {})
        _save("trigger_services", "config", sid, config)
        for eid, payload in _events(sid):
            _save("trigger_events", "payload", eid, payload.get(pid) or {})
