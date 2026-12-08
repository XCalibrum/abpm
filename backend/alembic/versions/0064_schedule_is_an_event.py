# SPDX-License-Identifier: LicenseRef-ABPM
"""harmonogram to zwykłe zdarzenie

Usługa „Harmonogram” dostaje nazwę zdarzenia (jak webhook), a procesy z bloczkiem startowym
``kind=schedule`` (migracja 0063) czekają na to zdarzenie: ``trigger.{kind: "event", event: <nazwa>}``.
Klucz ``service_id`` znika z definicji.

Revision ID: 0064
Revises: 0063
Create Date: 2026-12-08
"""

from __future__ import annotations

import json
from typing import Any

import sqlalchemy as sa
from alembic import op

revision = "0064"
down_revision = "0063"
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


def upgrade() -> None:
    bind = op.get_bind()
    services = bind.execute(
        sa.text("SELECT id, name, event_name FROM trigger_services ORDER BY created_at, id")
    ).all()
    taken = {event for _, _, event in services if event}
    events: dict[str, str] = {}
    for sid, name, event in services:
        row = bind.execute(
            sa.text("SELECT kind FROM trigger_services WHERE id = :i"), {"i": sid}
        ).scalar_one()
        if row != "schedule":
            continue
        if not event:
            # nazwa zdarzenia z nazwy usługi, bez zderzenia z cudzym zdarzeniem
            base = (name or "harmonogram").strip()[:110]
            event, n = base, 2
            while event in taken:
                event, n = f"{base} {n}", n + 1
            taken.add(event)
            bind.execute(
                sa.text("UPDATE trigger_services SET event_name = :e WHERE id = :i"),
                {"e": event, "i": sid},
            )
        events[sid] = event

    for table in ("processes", "process_versions"):
        for row_id, raw in bind.execute(sa.text(f"SELECT id, spec FROM {table}")).all():
            spec = _load(raw)
            trigger = dict(spec.get("trigger") or {})
            if "service_id" not in trigger and trigger.get("kind") != "schedule":
                continue
            sid = trigger.pop("service_id", None)
            if trigger.get("kind") == "schedule":
                if sid in events:
                    trigger.update(kind="event", event=events[sid])
                else:
                    trigger.update(kind="manual", params={})
            bind.execute(
                sa.text(f"UPDATE {table} SET spec = :v WHERE id = :i"),
                {"v": json.dumps({**spec, "trigger": trigger}, ensure_ascii=False), "i": row_id},
            )


def downgrade() -> None:
    # powiązanie przez zdarzenie działa także w starszym kodzie, nazwy zdarzeń zostają
    pass
