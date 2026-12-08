# SPDX-License-Identifier: LicenseRef-ABPM
"""harmonogram jako usługa wyzwalająca

Start procesu „Harmonogram” (``trigger.kind = schedule``) przechodzi do usług wyzwalających: każdy taki proces dostaje
usługę ``schedule`` z tym samym cronem i parametrami, a jego bloczek startowy staje się startem ręcznym. Stan terminu
(``schedule_state``) jest teraz per usługa, a historia uruchomień to dziennik zdarzeń usługi.

Revision ID: 0054
Revises: 0053
Create Date: 2026-12-01
"""

from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime
from typing import Any

import sqlalchemy as sa
from alembic import op

import app.core.db

revision = "0054"
down_revision = "0053"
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


def _manual(spec: dict[str, Any]) -> dict[str, Any]:
    """Bloczek startowy bez harmonogramu (to samo robi ``Trigger._drop_schedule`` przy odczycie)."""
    trigger = dict(spec.get("trigger") or {})
    trigger.pop("schedule", None)
    if trigger.get("kind") == "schedule":
        trigger.update(kind="manual", params={})
    return {**spec, "trigger": trigger}


def _free_name(taken: set[str], base: str) -> str:
    name, n = base[:120], 2
    while name in taken:
        suffix = f" ({n})"
        name, n = base[: 120 - len(suffix)] + suffix, n + 1
    taken.add(name)
    return name


def upgrade() -> None:
    op.drop_table("schedule_state")
    op.create_table(
        "schedule_state",
        sa.Column("service_id", sa.String(length=36), nullable=False),
        sa.Column("schedule", sa.String(length=120), nullable=False),
        sa.Column("next_at", app.core.db.UTCDateTime(timezone=True), nullable=False),
        sa.Column("last_at", app.core.db.UTCDateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["service_id"],
            ["trigger_services.id"],
            name=op.f("fk_schedule_state_service_id_trigger_services"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("service_id", name=op.f("pk_schedule_state")),
    )
    bind = op.get_bind()
    taken = {r[0] for r in bind.execute(sa.text("SELECT name FROM trigger_services"))}
    now = datetime.now(UTC)
    processes = bind.execute(
        sa.text("SELECT id, name, spec, owner_id, published_version FROM processes")
    ).all()
    for pid, pname, raw, owner, published in processes:
        draft = _load(raw)
        live = draft
        if published is not None:
            row = bind.execute(
                sa.text("SELECT spec FROM process_versions WHERE process_id = :p AND version = :v"),
                {"p": pid, "v": published},
            ).first()
            live = _load(row[0]) if row else draft
        # termin z wersji opublikowanej, a gdy jej nie ma albo nie ma tam harmonogramu, ze szkicu
        source = next(
            (
                s
                for s in (live, draft)
                if (s.get("trigger") or {}).get("kind") == "schedule"
                and str((s.get("trigger") or {}).get("schedule") or "").strip()
            ),
            None,
        )
        if source is not None:
            trigger = source["trigger"]
            enabled = published is not None and source is live
            config = {
                "cron": " ".join(str(trigger["schedule"]).split()),
                "process_id": pid,
                "params": trigger.get("params") or {},
            }
            bind.execute(
                sa.text(
                    "INSERT INTO trigger_services (id, name, kind, event_name, enabled, config, created_at, "
                    "owner_id, created_by, updated_by, updated_at) VALUES (:id, :name, 'schedule', '', :enabled, "
                    ":config, :now, :owner, :owner, :owner, :now)"
                ),
                {
                    "id": str(uuid.uuid4()),
                    "name": _free_name(taken, f"Harmonogram: {pname}"),
                    "enabled": enabled,
                    "config": json.dumps(config, ensure_ascii=False),
                    "now": now,
                    "owner": owner,
                },
            )
        if source is not None or any("schedule" in (s.get("trigger") or {}) for s in (draft, live)):
            bind.execute(
                sa.text("UPDATE processes SET spec = :s WHERE id = :p"),
                {"s": json.dumps(_manual(draft), ensure_ascii=False), "p": pid},
            )
    versions = bind.execute(sa.text("SELECT id, spec FROM process_versions")).all()
    for vid, raw in versions:
        spec = _load(raw)
        if (
            "schedule" in (spec.get("trigger") or {})
            or (spec.get("trigger") or {}).get("kind") == "schedule"
        ):
            bind.execute(
                sa.text("UPDATE process_versions SET spec = :s WHERE id = :v"),
                {"s": json.dumps(_manual(spec), ensure_ascii=False), "v": vid},
            )


def downgrade() -> None:
    # usługi „Harmonogram” zostają w tabeli, ale bez pętli harmonogramu dawnej wersji nic ich nie uruchomi
    op.drop_table("schedule_state")
    op.create_table(
        "schedule_state",
        sa.Column("process_id", sa.String(length=36), nullable=False),
        sa.Column("schedule", sa.String(length=120), nullable=False),
        sa.Column("next_at", app.core.db.UTCDateTime(timezone=True), nullable=False),
        sa.Column("last_at", app.core.db.UTCDateTime(timezone=True), nullable=True),
        sa.Column("last_run_id", sa.String(length=36), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("process_id", name=op.f("pk_schedule_state")),
    )
