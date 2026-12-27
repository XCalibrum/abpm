# SPDX-License-Identifier: LicenseRef-ABPM
"""Porównanie dwóch definicji procesu (liczone na serwerze): zmienione kroki, przejścia, poole i pola procesu."""

from __future__ import annotations

from typing import Any

#: pola procesu porównywane jako całość (kroki, przejścia i poole mają osobne listy)
PROCESS_FIELDS = ("name", "description", "start", "trigger", "inputs")


def _by_id(items: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    return {str(i.get("id")): i for i in items}


def _changed_fields(old: dict[str, Any], new: dict[str, Any]) -> list[str]:
    return sorted(k for k in set(old) | set(new) if old.get(k) != new.get(k))


def _edge_label(edge: dict[str, Any]) -> str:
    return f"{edge.get('source')} → {edge.get('target')} ({edge.get('kind', 'next')})"


def diff_specs(old: dict[str, Any], new: dict[str, Any]) -> dict[str, Any]:
    """Zmiany z ``old`` do ``new``: ``steps``/``pools``/``edges`` (dodane, usunięte, zmienione) i ``fields``."""
    out: dict[str, Any] = {"fields": [], "steps": [], "pools": [], "edges": [], "checkpoints": []}
    out["fields"] = [f for f in PROCESS_FIELDS if old.get(f) != new.get(f)]
    for key, label in (("steps", "title"), ("pools", "name"), ("checkpoints", "title")):
        a, b = _by_id(old.get(key, [])), _by_id(new.get(key, []))
        rows: list[dict[str, Any]] = []
        for ident in sorted(set(a) | set(b)):
            if ident not in a:
                rows.append({"id": ident, "title": b[ident].get(label) or ident, "change": "added"})
            elif ident not in b:
                rows.append(
                    {"id": ident, "title": a[ident].get(label) or ident, "change": "removed"}
                )
            elif a[ident] != b[ident]:
                rows.append(
                    {
                        "id": ident,
                        "title": b[ident].get(label) or ident,
                        "change": "changed",
                        "fields": _changed_fields(a[ident], b[ident]),
                    }
                )
        out[key] = rows
    ea, eb = _by_id(old.get("edges", [])), _by_id(new.get("edges", []))
    for ident in sorted(set(ea) | set(eb)):
        if ident not in ea:
            out["edges"].append({"id": ident, "label": _edge_label(eb[ident]), "change": "added"})
        elif ident not in eb:
            out["edges"].append({"id": ident, "label": _edge_label(ea[ident]), "change": "removed"})
        elif ea[ident] != eb[ident]:
            out["edges"].append(
                {
                    "id": ident,
                    "label": _edge_label(eb[ident]),
                    "change": "changed",
                    "fields": _changed_fields(ea[ident], eb[ident]),
                }
            )
    out["changed"] = any(out[k] for k in ("fields", "steps", "pools", "edges", "checkpoints"))
    return out
