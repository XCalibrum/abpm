# SPDX-License-Identifier: LicenseRef-ABPM
"""Pary „Rozdziel” (``fork``) i „Połącz” (``join``) wyliczane z grafu. Korzysta z tego walidacja i silnik.

Gałąź to kroki osiągalne z celu przejścia ``next`` rozgałęzienia (wszystkimi drogami) aż do pierwszego „Połącz”.
Zagnieżdżone rozgałęzienie zamyka się nawiasowo: jego własne „Połącz” należy do gałęzi zewnętrznej.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from modules.processes.spec import ProcessSpec

#: najwięcej gałęzi jednego rozgałęzienia
MAX_BRANCHES = 10


@dataclass
class Branch:
    start: str
    steps: set[str] = field(default_factory=set)
    #: „Połącz”, do których gałąź dochodzi (poprawna gałąź ma dokładnie jedno)
    joins: set[str] = field(default_factory=set)


@dataclass
class Fork:
    id: str
    branches: list[Branch] = field(default_factory=list)

    @property
    def join(self) -> str | None:
        """Wspólne „Połącz” wszystkich gałęzi (``None``: brak albo różne)."""
        found = {j for b in self.branches for j in b.joins}
        if len(found) != 1 or any(not b.joins for b in self.branches):
            return None
        return next(iter(found))

    @property
    def body(self) -> set[str]:
        return {s for b in self.branches for s in b.steps}


def analyze(spec: ProcessSpec) -> dict[str, Fork]:
    """Wszystkie rozgałęzienia procesu wraz z gałęziami (także niepoprawne, ocenia je walidacja)."""
    kinds = {s.id: s.kind for s in spec.steps}
    succ: dict[str, list[str]] = {}
    for e in spec.edges:
        if e.source in kinds and e.target in kinds:
            succ.setdefault(e.source, []).append(e.target)
    out: dict[str, Fork] = {}

    def resolve(fork_id: str, open_forks: frozenset[str]) -> Fork:
        if fork_id in out:
            return out[fork_id]
        fork = Fork(fork_id)
        inside = open_forks | {fork_id}
        for edge in spec.outgoing(fork_id, "next"):
            if edge.target in kinds:
                fork.branches.append(walk(fork_id, edge.target, inside))
        out[fork_id] = fork
        return fork

    def walk(fork_id: str, start: str, open_forks: frozenset[str]) -> Branch:
        branch = Branch(start)
        stack = [start]
        while stack:
            sid = stack.pop()
            if kinds[sid] == "join":
                branch.joins.add(sid)
                continue
            if sid in branch.steps or sid in open_forks:
                continue
            branch.steps.add(sid)
            if kinds[sid] != "fork":
                stack.extend(succ.get(sid, []))
                continue
            inner = resolve(sid, open_forks)
            branch.steps |= inner.body
            join = inner.join
            if join is not None:
                branch.steps.add(join)
                stack.extend(succ.get(join, []))
            # drogi wychodzące z samego „Rozdziel” poza gałęziami (np. „gdy błąd”)
            stack.extend(e.target for e in spec.outgoing(sid, "error") if e.target in kinds)
        return branch

    for s in spec.steps:
        if s.kind == "fork":
            resolve(s.id, frozenset())
    return out


def branch_steps(spec: ProcessSpec) -> set[str]:
    """Kroki leżące w jakiejkolwiek gałęzi (dla silnika: wznawianie i punkty zatrzymania)."""
    return {s for f in analyze(spec).values() for s in f.body}
