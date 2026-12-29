# SPDX-License-Identifier: LicenseRef-ABPM
"""Drobne zmiany szkicu strony: nakładanie podanych pól na bieżącą definicję (narzędzie ``builder_edit_page``)."""

from __future__ import annotations

import copy
from typing import Any

from app.core.errors import DomainError

EDIT_TOOL = "builder_edit_page"
PAGE_FIELDS = ("name", "description", "parent_id", "in_menu")


def _bad(message: str) -> DomainError:
    return DomainError("builder.bad_args", message)


def _position(items: list[dict[str, Any]], item: dict[str, Any]) -> int | None:
    """Miejsce z ``after`` (pusty tekst = początek strony) albo ``before``. ``None`` = bez zmiany miejsca."""
    for key, shift in (("after", 1), ("before", 0)):
        if key not in item:
            continue
        if key == "after" and not item[key]:
            return 0
        found = next((i for i, c in enumerate(items) if c["id"] == item[key]), None)
        if found is None:
            raise _bad(f"{key}: nie ma elementu „{item[key]}”.")
        return found + shift
    return None


def apply_changes(spec: dict[str, Any], args: dict[str, Any]) -> dict[str, Any]:
    """Nowa definicja: ``components`` dopisują element albo zmieniają podane pola elementu o tym samym ``id``
    (``after`` i ``before`` ustawiają miejsce), ``remove`` usuwa po ``id``, ``name`` i podobne zmieniają stronę."""
    if not any(key in args for key in ("components", "remove", *PAGE_FIELDS)):
        raise _bad("Podaj co najmniej jedną zmianę.")
    out = copy.deepcopy(spec)
    items: list[dict[str, Any]] = out["components"]

    removed = args.get("remove") or []
    if not isinstance(removed, list):
        raise _bad("remove to lista id.")
    unknown = [str(i) for i in removed if i not in {c["id"] for c in items}]
    if unknown:
        raise _bad(f"remove: nie ma elementów {', '.join(unknown)}.")
    items[:] = [c for c in items if c["id"] not in removed]

    changes = args.get("components") or []
    if not isinstance(changes, list):
        raise _bad("components to lista elementów z id.")
    for change in changes:
        if not isinstance(change, dict) or not isinstance(change.get("id"), str):
            raise _bad("components: każdy element musi mieć id (tekst).")
        data = {k: v for k, v in change.items() if k not in ("after", "before")}
        at = next((i for i, c in enumerate(items) if c["id"] == data["id"]), None)
        item = data if at is None else {**items.pop(at), **data}
        if "type" not in item:
            raise _bad(f"components: nowy element „{item['id']}” potrzebuje type.")
        target = _position(items, change)
        items.insert(target if target is not None else len(items) if at is None else at, item)

    out.update({key: args[key] for key in PAGE_FIELDS if key in args})
    return out
