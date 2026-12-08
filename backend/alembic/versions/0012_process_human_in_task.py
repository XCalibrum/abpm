# SPDX-License-Identifier: LicenseRef-ABPM
"""process_human_in_task: człowiek jako opcja zadania zamiast poola i kroków pytania/akceptacji

Revision ID: 0012
Revises: 0011
Create Date: 2026-11-23 18:00:00

Dane w ``processes.spec`` i ``process_versions.spec``:
- krok „Akceptacja” znika, a zadanie przed nim dostaje ``approval = true``;
- krok „Pytanie” znika, a zadanie przed nim (albo po nim) dostaje ``ask_human = true``;
  przejścia do usuniętego kroku prowadzą dalej tam, dokąd on prowadził (jak odłączenie na kanwie);
- poole człowieka znikają — ich pozostałe kroki (bramki, końce) trafiają do pierwszego poola agenta;
- pole ``kind`` poola znika (każdy pool to agent).
Schemat tabel bez zmian.
"""

from __future__ import annotations

import json
from typing import Any

import sqlalchemy as sa
from alembic import op

revision = "0012"
down_revision = "0011"
branch_labels = None
depends_on = None

HUMAN_STEPS = {"question": "ask_human", "approval": "approval"}


def _next(edges: list[dict[str, Any]], step_id: str) -> list[dict[str, Any]]:
    return [e for e in edges if e["source"] == step_id and e.get("kind", "next") == "next"]


def _detach(spec: dict[str, Any], step_id: str) -> None:
    """Usuwa krok; wejścia ``next`` prowadzą do jego jedynego następnika, zwroty do niego znikają."""
    edges: list[dict[str, Any]] = spec["edges"]
    out = _next(edges, step_id)
    cont = out[0]["target"] if len(out) == 1 else None
    kept: list[dict[str, Any]] = []
    seen: set[tuple[str, str, str]] = set()
    for e in edges:
        if e["source"] == step_id:
            continue
        if e["target"] == step_id:
            if e.get("kind", "next") != "next" or not cont or e["source"] == cont:
                continue
            e = {**e, "target": cont}
        key = (e["source"], e["target"], e.get("kind", "next"))
        if key in seen:
            continue
        seen.add(key)
        kept.append(e)
    spec["edges"] = kept
    spec["steps"] = [s for s in spec["steps"] if s["id"] != step_id]
    if spec.get("start") == step_id:
        spec["start"] = cont


def convert(spec: dict[str, Any]) -> bool:
    """Przerabia jedną definicję w miejscu; ``True``, gdy coś się zmieniło."""
    steps: list[dict[str, Any]] = spec.get("steps") or []
    pools: list[dict[str, Any]] = spec.get("pools") or []
    if not any(s.get("kind") in HUMAN_STEPS for s in steps) and not any("kind" in p for p in pools):
        return False
    spec.setdefault("edges", [])
    by_id = {s["id"]: s for s in steps}
    for step in [s for s in steps if s.get("kind") in HUMAN_STEPS]:
        flag = HUMAN_STEPS[step["kind"]]
        before = [
            by_id.get(e["source"])
            for e in spec["edges"]
            if e["target"] == step["id"] and e.get("kind", "next") == "next"
        ]
        after = [by_id.get(e["target"]) for e in _next(spec["edges"], step["id"])]
        candidates = before if flag == "approval" else [*before, *after]
        task = next((s for s in candidates if s and s.get("kind") == "task"), None)
        if task:
            task[flag] = True
            if flag == "approval":
                task["max_rounds"] = max(task.get("max_rounds", 3), step.get("max_rounds", 3))
        _detach(spec, step["id"])
    agent_pools = [p for p in pools if p.get("kind", "agent") == "agent" and p.get("agent_id")]
    human_ids = {p["id"] for p in pools} - {p["id"] for p in agent_pools}
    if agent_pools:
        for s in spec["steps"]:
            if s.get("pool") in human_ids:
                s["pool"] = agent_pools[0]["id"]
    spec["pools"] = [{k: v for k, v in p.items() if k != "kind"} for p in agent_pools]
    return True


def _migrate(table: str) -> None:
    conn = op.get_bind()
    for row_id, raw in conn.execute(sa.text(f"SELECT id, spec FROM {table}")).fetchall():
        spec: dict[str, Any] = json.loads(raw) if isinstance(raw, str) else raw
        if convert(spec):
            conn.execute(
                sa.text(f"UPDATE {table} SET spec = :spec WHERE id = :id"),
                {"spec": json.dumps(spec), "id": row_id},
            )


def upgrade() -> None:
    _migrate("processes")
    _migrate("process_versions")


def downgrade() -> None:
    pass  # poole człowieka i kroki pytania/akceptacji nie wracają (opcje zadania zostają w danych)
