# SPDX-License-Identifier: LicenseRef-ABPM
"""Składniki paczek Free MarketPlace: pliki eksportu `abpm.<rodzaj>/1` z odwołaniami po nazwach.

Identyfikatory w plikach są stałe (uuid5 z rodzaju i nazwy), więc kolejne budowanie daje ten sam wynik.
Przy imporcie odwołania i tak są szukane po nazwie, a nie po identyfikatorze.
"""

from __future__ import annotations

import uuid
from typing import Any

NAMESPACE = uuid.UUID("6f1c2a8e-4d3b-4c7a-9a55-1b2f3c4d5e60")


def uid(kind: str, name: str) -> str:
    return str(uuid.uuid5(NAMESPACE, f"{kind}:{name}"))


def ref(kind: str, name: str) -> dict[str, str]:
    return {"id": uid(kind, name), "kind": kind, "name": name}


def file(
    kind: str, body: dict[str, Any], refs: list[dict[str, str]] | None = None
) -> dict[str, Any]:
    return {"format": f"abpm.{kind}/1", "refs": refs or [], **body}


def entry(
    kind: str, name: str, body: dict[str, Any], refs: list[dict[str, str]] | None = None
) -> dict[str, Any]:
    return {"kind": kind, "name": name, "file": file(kind, body, refs)}


def package(name: str, description: str, items: list[dict[str, Any]]) -> dict[str, Any]:
    """Plik `abpm.package/1` w kolejności tworzenia elementów (jak robi to eksport z XBPM)."""
    order = (
        "credential",
        "object",
        "service",
        "mcp",
        "command",
        "knowledge",
        "skill",
        "agent",
        "process",
        "trigger",
        "page",
        "guide",
    )
    ordered = sorted(items, key=lambda e: order.index(e["kind"]))
    from modules.transfer.packages import min_version

    return {
        "format": "abpm.package/1",
        "name": name,
        "description": description,
        "min_version": min_version(i["kind"] for i in ordered),
        "items": ordered,
    }


def credential(name: str, kind: str, meta: dict[str, Any] | None = None) -> dict[str, Any]:
    return entry(
        "credential", name, {"name": name, "kind": kind, "meta": meta or {}, "secret_fields": []}
    )


def step(kind: str, title: str, text: str, **extra: Any) -> dict[str, Any]:
    return {"kind": kind, "title": title, "text": text, **extra}


def guide(name: str, description: str, steps: list[dict[str, Any]]) -> dict[str, Any]:
    return entry("guide", name, {"name": name, "description": description, "steps": steps})


def present(title: str, text: str, **where: str) -> dict[str, Any]:
    """Krok „Prezentuj”: dymek ośmiornicy z tekstem (HTML) na wskazanym ekranie (`route` albo `menu` i `item_name`)."""
    return step("present", title, text, **where)
