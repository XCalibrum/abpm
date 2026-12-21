# SPDX-License-Identifier: LicenseRef-ABPM
"""Dziedziczenie konfiguracji agenta (child agent): czyste funkcje, bez bazy.

Zapis childa = ``parent_id`` + ``overrides`` (tylko pola zmienione przez niego). Konfiguracja efektywna
(``merge``) trafia do ``Agent.spec`` i do migawek wersji, więc runtime (A09) pracuje na pełnym, zwalidowanym
``AgentSpec``. Reguły: skalar jest dziedziczony, dopóki child go nie nadpisze; lista jest zastępowana w całości;
``name`` jest zawsze własny; ``runtime`` nie jest nadpisywalny.
"""

from __future__ import annotations

from typing import Any

#: pola, które child może nadpisać (``name`` jest zawsze własne i zapisywane osobno)
OVERRIDABLE = (
    "role",
    "description",
    "goal",
    "avatar",
    "model",
    "effort",
    "skills",
    "rules",
    "sub_agents",
    "memory_mode",
    "anonymize",
    "output_template",
    "desktop",
    "mobile",
)


def merge(parent_effective: dict[str, Any], overrides: dict[str, Any], name: str) -> dict[str, Any]:
    """Konfiguracja efektywna childa: pola parenta z nadpisaniami childa (pola nieznane nadpisaniom — z parenta)."""
    out = dict(parent_effective)
    for key in OVERRIDABLE:
        if key in overrides:
            out[key] = overrides[key]
    out["name"] = name
    return out


def diff(parent_effective: dict[str, Any], spec: dict[str, Any]) -> dict[str, Any]:
    """Nadpisania: pola ``spec``, które różnią się od parenta (przywrócona wartość parenta czyści nadpisanie)."""
    return {k: spec[k] for k in OVERRIDABLE if k in spec and spec[k] != parent_effective.get(k)}


def would_cycle(agent_id: str, new_parent_id: str, parent_of: dict[str, str | None]) -> bool:
    """Czy ustawienie ``new_parent_id`` jako parenta ``agent_id`` zamknęłoby cykl (przejście całej ścieżki w górę)."""
    seen: set[str] = set()
    cur: str | None = new_parent_id
    while cur is not None:
        if cur == agent_id:
            return True
        if cur in seen:  # uszkodzone dane — nie zapętlaj się
            return True
        seen.add(cur)
        cur = parent_of.get(cur)
    return False
