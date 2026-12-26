# SPDX-License-Identifier: LicenseRef-ABPM
"""Odcisk definicji kroku: kiedy dawne decyzje przestają mówić cokolwiek o nowych.

Zasada: historię odcina zmiana treści tego kroku, dowolnego kroku, który do niego prowadzi, przejścia między nimi, agenta
toru albo parametrów startu. Nie odcina jej nazwa, opis procesu, powiadomienie, przydział osób ani zmiana dalej w procesie.
Wersje o tym samym odcisku mają wspólną historię, więc przywrócenie starej definicji przywraca też historię.
"""

from __future__ import annotations

import hashlib
import json

from modules.processes import ProcessSpec

#: pola bez wpływu na to, co człowiek dostaje do decyzji
_COSMETIC = {"title", "notify", "assignees"}
#: drogi, którymi praca wraca albo ucieka z błędem, nie prowadzą do kroku po raz pierwszy
_FORWARD = "next"


def _before(spec: ProcessSpec, step_id: str) -> set[str]:
    found, todo = {step_id}, [step_id]
    while todo:
        here = todo.pop()
        for edge in spec.edges:
            if edge.kind == _FORWARD and edge.target == here and edge.source not in found:
                found.add(edge.source)
                todo.append(edge.source)
    return found


def fingerprint(spec: ProcessSpec, step_id: str) -> str:
    """Domyślne wartości nie wchodzą do odcisku, więc nowe pole w XBPM nie odcina historii."""
    inside = _before(spec, step_id)
    steps = [s for s in spec.steps if s.id in inside]
    lanes = {s.pool for s in steps}
    shape = {
        "step": step_id,
        "steps": sorted(
            (s.model_dump(mode="json", exclude_defaults=True, exclude=_COSMETIC) for s in steps),
            key=lambda d: str(d["id"]),
        ),
        "edges": sorted(
            (
                e.source,
                e.target,
                e.condition,
                e.when.model_dump_json(exclude_defaults=True) if e.when else "",
            )
            for e in spec.edges
            if e.kind == _FORWARD and e.source in inside and e.target in inside
        ),
        "agents": sorted((p.id, p.agent_id or "") for p in spec.pools if p.id in lanes),
        "inputs": spec.inputs.model_dump(mode="json", exclude_defaults=True),
    }
    raw = json.dumps(shape, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(raw.encode()).hexdigest()[:32]
