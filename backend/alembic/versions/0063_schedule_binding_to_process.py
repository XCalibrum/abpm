# SPDX-License-Identifier: LicenseRef-ABPM
"""powiązanie procesu z harmonogramem w specyfikacji procesu

Powiązanie proces↔harmonogram przenosi się z ``trigger_services.config.processes`` do specyfikacji
procesu: bloczek startowy deklaruje ``trigger.{kind: "schedule", service_id: <id usługi>, params: {...}}``
(wersja szkicu i opublikowana). W konfiguracji usługi zostaje samo ``cron`` — lista procesów jest teraz
wyprowadzana (``triggers.service.schedule_bindings``).

Revision ID: 0063
Revises: 0062
Create Date: 2026-12-08
"""

from __future__ import annotations

import json
from typing import Any

import sqlalchemy as sa
from alembic import op

revision = "0063"
down_revision = "0062"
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


def _schedule_services() -> list[tuple[str, dict[str, Any]]]:
    rows = op.get_bind().execute(
        sa.text("SELECT id, config FROM trigger_services WHERE kind = 'schedule'")
    )
    return [(sid, _load(raw)) for sid, raw in rows.all()]


def _bound_trigger(spec: dict[str, Any], service_id: str, params: dict[str, Any]) -> dict[str, Any]:
    """Bloczek startowy procesu powiązany z harmonogramem: ``kind=schedule`` + ``service_id`` + parametry."""
    trigger = dict(spec.get("trigger") or {})
    trigger.update(kind="schedule", service_id=service_id, params=params, event="")
    return {**spec, "trigger": trigger}


def upgrade() -> None:
    bind = op.get_bind()
    for sid, config in _schedule_services():
        targets = config.pop("processes", None) or []
        _save("trigger_services", "config", sid, config)
        for target in targets:
            pid = str(target.get("process_id") or "")
            if not pid:
                continue
            params = target.get("params") or {}
            row = bind.execute(sa.text("SELECT spec FROM processes WHERE id = :p"), {"p": pid}).first()
            if row is not None:
                _save("processes", "spec", pid, _bound_trigger(_load(row[0]), sid, params))
            versions = bind.execute(
                sa.text("SELECT id, spec FROM process_versions WHERE process_id = :p"), {"p": pid}
            ).all()
            for vid, raw in versions:
                _save("process_versions", "spec", vid, _bound_trigger(_load(raw), sid, params))


def downgrade() -> None:
    # dawną listę odtwarzamy z bloczków startowych procesów powiązanych z daną usługą
    bind = op.get_bind()
    processes = bind.execute(sa.text("SELECT id, spec FROM processes")).all()
    for pid, raw in processes:
        spec = _load(raw)
        trigger = spec.get("trigger") or {}
        if trigger.get("kind") != "schedule" or not trigger.get("service_id"):
            continue
        sid = str(trigger["service_id"])
        rows = bind.execute(
            sa.text("SELECT config FROM trigger_services WHERE id = :i AND kind = 'schedule'"),
            {"i": sid},
        ).first()
        if rows is None:
            continue
        config = _load(rows[0])
        targets = [t for t in config.get("processes") or [] if t.get("process_id") != pid]
        targets.append({"process_id": pid, "params": trigger.get("params") or {}})
        config["processes"] = targets
        _save("trigger_services", "config", sid, config)
    # wersje procesów wracają do startu ręcznego (stan sprzed 0054→0063)
    for table in ("processes", "process_versions"):
        column = "spec"
        rows = bind.execute(sa.text(f"SELECT id, {column} FROM {table}")).all()
        for row_id, raw in rows:
            spec = _load(raw)
            trigger = spec.get("trigger") or {}
            if trigger.get("kind") == "schedule":
                trigger.update(kind="manual", params={})
                trigger.pop("service_id", None)
                _save(table, column, row_id, {**spec, "trigger": trigger})