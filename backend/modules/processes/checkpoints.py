# SPDX-License-Identifier: LicenseRef-ABPM
"""Punkt kontrolny jako linia pozioma na procesie: co leży nad nią i które przejścia przecina.

Definicja zapisuje tylko kroki tuż nad linią (``Checkpoint.after``). „Nad linią” to te kroki i wszystko, co do nich
prowadzi przejściami „dalej”. Linia przecina każde przejście „dalej” z kroku nad nią do kroku pod nią, więc przecina
wszystkie ścieżki na tej wysokości, także po wstawieniu nowego kroku w przecięte przejście. Przejścia „gdy
odrzucone” i „gdy błąd” nie są przecinane: wracają w górę albo prowadzą obok zwykłego przebiegu.
"""

from __future__ import annotations

from modules.processes.spec import Checkpoint, ProcessSpec


def above(spec: ProcessSpec, checkpoint: Checkpoint) -> set[str]:
    """Kroki nad linią: ``after`` i ich wszyscy poprzednicy (przejścia „dalej”)."""
    before: dict[str, list[str]] = {}
    for e in spec.edges:
        if e.kind == "next":
            before.setdefault(e.target, []).append(e.source)
    known = {s.id for s in spec.steps}
    seen: set[str] = set()
    stack = [x for x in checkpoint.after if x in known]
    while stack:
        step = stack.pop()
        if step in seen:
            continue
        seen.add(step)
        stack.extend(x for x in before.get(step, []) if x in known)
    return seen


def cut(spec: ProcessSpec, checkpoint: Checkpoint) -> set[tuple[str, str]]:
    """Przecięte przejścia jako pary (krok nad linią, krok pod linią)."""
    over = above(spec, checkpoint)
    return {
        (e.source, e.target)
        for e in spec.edges
        if e.kind == "next" and e.source in over and e.target not in over
    }


def ordered(spec: ProcessSpec) -> list[Checkpoint]:
    """Punkty od góry procesu do dołu (linie się nie krzyżują, więc wyższa ma mniej kroków nad sobą)."""
    return sorted(spec.checkpoints, key=lambda c: (len(above(spec, c)), c.id))
