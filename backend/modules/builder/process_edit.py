# SPDX-License-Identifier: LicenseRef-ABPM
"""Drobne zmiany szkicu procesu: nakładanie podanych pól na bieżącą definicję (narzędzie ``builder_edit_process``)."""

from __future__ import annotations

import copy
from typing import Any

from app.core.errors import DomainError

EDIT_TOOL = "builder_edit_process"
LISTS = ("pools", "steps", "edges")
REMOVALS = {f"remove_{name}": name for name in LISTS}


def _bad(message: str) -> DomainError:
    return DomainError("builder.bad_args", message)


def apply_changes(spec: dict[str, Any], args: dict[str, Any]) -> dict[str, Any]:
    """Nowa definicja: ``pools``, ``steps`` i ``edges`` dopisują element albo zmieniają podane pola elementu o tym
    samym ``id``, ``remove_*`` usuwają po ``id`` (krok razem z jego przejściami), ``set`` zmienia pola procesu."""
    if not any(args.get(key) for key in ("set", *LISTS, *REMOVALS)):
        raise _bad("Podaj co najmniej jedną zmianę.")
    out = copy.deepcopy(spec)

    for key, name in REMOVALS.items():
        ids = args.get(key) or []
        if not isinstance(ids, list):
            raise _bad(f"{key} to lista id.")
        unknown = [i for i in ids if i not in {x["id"] for x in out[name]}]
        if unknown:
            raise _bad(f"{key}: nie ma elementów {', '.join(map(str, unknown))}.")
        out[name] = [x for x in out[name] if x["id"] not in ids]
        if name == "steps":
            out["edges"] = [
                e for e in out["edges"] if e["source"] not in ids and e["target"] not in ids
            ]
            if out.get("start") in ids:
                out["start"] = None

    for name in LISTS:
        items = args.get(name) or []
        if not isinstance(items, list):
            raise _bad(f"{name} to lista elementów z id.")
        by_id = {x["id"]: x for x in out[name]}
        for item in items:
            if not isinstance(item, dict) or not isinstance(item.get("id"), str):
                raise _bad(f"{name}: każdy element musi mieć id (tekst).")
            if item["id"] in by_id:
                by_id[item["id"]].update(item)
            else:
                by_id[item["id"]] = dict(item)
                out[name].append(by_id[item["id"]])

    fields = args.get("set") or {}
    if not isinstance(fields, dict) or set(fields) & set(LISTS):
        raise _bad(
            "set to pola procesu (np. name, start, trigger, inputs), bez pools, steps i edges."
        )
    out.update(fields)
    return out
