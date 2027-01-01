# SPDX-License-Identifier: LicenseRef-ABPM
"""Poprawność grafu procesu (adaptacja xbpm ``flow_def/validation.py``: przejścia, osiągalność,
wyjście z pętli). Wynik = lista uwag z miejscem (``path``) i krokiem (``params.step``).

Uwagi nie blokują zapisu; proces z uwagami nie może zostać uruchomiony.
"""

from __future__ import annotations

import re
from collections import deque
from collections.abc import Callable

from app.core import filter_expr, script
from app.core.errors import Issue
from modules.forms import FormField
from modules.processes import checkpoints as checkpoint_graph
from modules.processes.forks import MAX_BRANCHES, analyze
from modules.processes.spec import (
    OBJECT_KINDS,
    REWORK_SOURCES,
    SYSTEM_KINDS,
    Edge,
    ProcessSpec,
    Rule,
    Step,
)

KIND_LABELS = {
    "task": "Zadanie",
    "manual": "Zadanie manualne",
    "review": "Podgląd",
    "gate": "Bramka",
    "wait": "Oczekiwanie",
    "subprocess": "Uruchom proces",
    "object_save": "Zapisz do obiektu",
    "object_read": "Odczytaj z obiektu",
    "service_call": "Wywołaj usługę",
    "script": "Skrypt",
    "publish": "Publikuj wynik",
    "loop": "Pętla",
    "loop_end": "Koniec pętli",
    "fork": "Bramka",
    "join": "Połącz",
    "end": "Koniec",
}


class _V:
    def __init__(self, spec: ProcessSpec) -> None:
        self.spec = spec
        self.issues: list[Issue] = []

    def err(self, code: str, message: str, path: str, step: Step | None = None) -> None:
        params = {"step": step.id} if step else {}
        self.issues.append(Issue(f"processes.{code}", message, path, params))


def validate(spec: ProcessSpec) -> list[Issue]:
    v = _V(spec)
    _start_end(v)
    _trigger(v)
    _pools(v)
    _edges(v)
    _routing(v)
    _graph(v)
    _loops(v)
    _forks(v)
    _sources_reachable(v)
    _checkpoints(v)
    return v.issues


def _checkpoints(v: _V) -> None:
    """Linie poziome: wskazują istniejące kroki, przecinają jakieś przejście i się nie krzyżują."""
    steps = {s.id: s for s in v.spec.steps}
    lines: list[tuple[str, set[str], set[tuple[str, str]]]] = []
    for i, c in enumerate(v.spec.checkpoints):
        path = f"checkpoints[{i}]"
        name = f"„{c.title}”"
        if c.id in steps:
            v.err("checkpoint_id", f"Punkt {name} ma identyfikator kroku. Nadaj mu inny.", path)
        missing = [x for x in c.after if x not in steps]
        if missing:
            v.err(
                "checkpoint_step",
                f"Punkt {name} wskazuje krok, którego nie ma: {', '.join(missing)}.",
                f"{path}.after",
            )
        crossed = checkpoint_graph.cut(v.spec, c)
        if not crossed:
            v.err(
                "checkpoint_empty",
                f"Punkt {name} nie przecina żadnego przejścia. Przeciągnij linię między kroki.",
                f"{path}.after",
            )
            continue
        over = checkpoint_graph.above(v.spec, c)
        for other, their, their_cut in lines:
            if crossed == their_cut:
                v.err(
                    "checkpoint_same",
                    f"Punkty „{other}” i {name} leżą w tym samym miejscu. Zostaw jeden albo przesuń linię.",
                    f"{path}.after",
                )
            elif not (over <= their or their <= over):
                v.err(
                    "checkpoint_crossed",
                    f"Linie punktów „{other}” i {name} się krzyżują. Przesuń jedną z nich.",
                    f"{path}.after",
                )
        lines.append((c.title, over, crossed))


def _name(s: Step) -> str:
    return f"„{s.title}”"


def _start_end(v: _V) -> None:
    if not v.spec.steps:
        v.err("empty", "Dodaj pierwszy krok procesu.", "steps")
        return
    start = v.spec.step(v.spec.start) if v.spec.start else None
    if start is None:
        v.err("no_start", "Wskaż krok, od którego zaczyna się proces.", "start")
    elif start.kind == "end":
        v.err("start_is_end", "Proces nie może zaczynać się od końca.", "start", start)
    if not any(s.kind == "end" for s in v.spec.steps):
        v.err("no_end", "Dodaj krok „Koniec”.", "steps")


def _trigger(v: _V) -> None:
    t = v.spec.trigger
    keys = {f.key for f in v.spec.inputs.all_fields()}
    labels = {f.key: f.label or f.key for f in v.spec.inputs.all_fields()}
    for key, value in t.params.items():
        if key not in keys:
            v.err(
                "trigger_param",
                f"Parametr „{key}” startu nie istnieje wśród parametrów procesu.",
                "trigger.params",
            )
        elif (
            t.kind == "event"
            and isinstance(value, dict)
            and "event" in value
            and not str(value["event"]).strip()
        ):
            v.err(
                "trigger_param_event",
                f"Wskaż pole zdarzenia dla parametru „{labels[key]}” albo wpisz wartość stałą.",
                "trigger.params",
            )
        elif (
            t.kind == "event" and isinstance(value, dict) and isinstance(value.get("columns"), dict)
        ):
            known = {c.key for f in v.spec.inputs.all_fields() if f.key == key for c in f.columns}
            for col in value["columns"]:
                if col not in known:
                    v.err(
                        "trigger_param_column",
                        f"Parametr „{labels[key]}” nie ma kolumny „{col}”.",
                        "trigger.params",
                    )
    if v.spec.error_handling == "process" and not v.spec.error_process_id:
        v.err(
            "error_process_missing",
            "Wybierz proces, który obsłuży błąd, albo zostaw obsługę domyślną.",
            "error_process_id",
        )
    for ch in v.spec.channels:
        used = [ch.input_key, *ch.mail.keys().values()] if ch.kind == "mail" else [ch.input_key]
        for key in (k for k in used if k and k not in keys):
            v.err(
                "channel_param",
                f"Parametr „{key}” kanału aplikacji nie istnieje wśród parametrów procesu.",
                "channels",
            )
    if v.spec.channels and t.kind == "process":
        v.err(
            "channel_process_only",
            "Proces uruchamiany tylko przez inny proces nie może być dostępny w aplikacjach.",
            "channels",
        )
    if t.kind == "event" and not t.event:
        v.err("trigger_event", "Podaj zdarzenie, które uruchamia proces.", "trigger.event")
    if t.kind == "object" and not t.object_id:
        v.err("trigger_object", "Wybierz obiekt, dla którego działa proces.", "trigger.object_id")


#: rodzaje, które mogą stać w poolu systemowym albo w torze agenta. „Uruchom proces”: tylko układ. Zadanie manualne
#: w torze agenta nadal wykonuje człowiek, a agent toru jest jego asystentem (rozmowa i wypełnianie pól).
#: Koniec może stać też w poolu systemowym (proces bez agentów, np. quiz z samymi zadaniami manualnymi).
#: Bramka w poolu systemowym rozstrzyga wyłącznie z danych (bez agenta, bez tokenów), zob. ``_gates``
ANY_POOL_KINDS = frozenset({"subprocess", "manual", "end", "gate", "fork"})


def _pools(v: _V) -> None:
    for i, s in enumerate(v.spec.steps):
        pool = v.spec.pool(s.pool)
        if pool is None:
            v.err("pool_missing", f"Krok {_name(s)} nie ma toru.", f"steps.{i}.pool", s)
        elif s.kind not in ANY_POOL_KINDS and pool.system != (s.kind in SYSTEM_KINDS):
            v.err(
                "system_pool",
                f"Oczekiwanie, podgląd i kroki na danych stoją tylko w ścieżce systemowej. Przenieś krok {_name(s)}."
                if s.kind in SYSTEM_KINDS
                else f"Ścieżka systemowa nie ma agenta. Przenieś krok {_name(s)} do toru agenta.",
                f"steps.{i}.pool",
                s,
            )
    if len([p for p in v.spec.pools if p.system]) > 1:
        v.err("system_pools", "Proces ma tylko jedną ścieżkę systemową.", "pools")
    seen_agents: set[str] = set()
    for i, p in enumerate(v.spec.pools):
        if not p.agent_id:
            continue
        if p.agent_id in seen_agents:
            v.err(
                "pool_agent_duplicate",
                f"Agent z toru „{p.name or p.id}” ma już swój tor w tym procesie.",
                f"pools.{i}.agent_id",
            )
        seen_agents.add(p.agent_id)


def pool_is_system(v: _V, s: Step) -> bool:
    pool = v.spec.pool(s.pool)
    return bool(pool and pool.system)


def _edges(v: _V) -> None:
    seen: set[tuple[str, str, str]] = set()
    for i, e in enumerate(v.spec.edges):
        path = f"edges.{i}"
        source, target = v.spec.step(e.source), v.spec.step(e.target)
        if source is None or target is None:
            v.err("edge_dangling", "Przejście prowadzi do nieistniejącego kroku.", path, source)
            continue
        if e.source == e.target:
            v.err("edge_self", f"Krok {_name(source)} nie może prowadzić do siebie.", path, source)
        if (key := (e.source, e.target, e.kind)) in seen:
            v.err("edge_duplicate", "Dwa takie same przejścia między krokami.", path, source)
        seen.add(key)
        if e.kind == "rework" and source.kind not in REWORK_SOURCES:
            v.err(
                "rework_source",
                "Drogę „gdy odrzucone” ma tylko zadanie, podgląd albo oczekiwanie.",
                path,
                source,
            )
        if (e.condition or e.when) and source.kind not in ("gate", "fork"):
            v.err("condition_source", "Warunek mają tylko przejścia z bramki.", path, source)


def _routing(v: _V) -> None:
    for i, s in enumerate(v.spec.steps):
        path = f"steps.{i}"
        nxt = v.spec.outgoing(s.id, "next")
        rework = v.spec.outgoing(s.id, "rework")
        errors = v.spec.outgoing(s.id, "error")
        if s.kind == "end":
            if nxt or rework:
                v.err("end_outgoing", "Po kroku „Koniec” nie ma już przejść.", path, s)
            if errors:
                v.err(
                    "error_edge_from_end",
                    "Krok „Koniec” nie może mieć drogi „gdy błąd”.",
                    path,
                    s,
                )
            continue
        if len(errors) > 1:
            v.err(
                "error_edge_duplicate",
                f"Krok {_name(s)} ma kilka dróg „gdy błąd” — zostaw jedną.",
                path,
                s,
            )
        if s.kind == "gate":
            if len(nxt) < 2:
                v.err(
                    "gate_branches", f"Bramka {_name(s)} potrzebuje co najmniej 2 gałęzi.", path, s
                )
            data = [e for e in nxt if e.when]
            if data and any(e.condition for e in nxt):
                v.err(
                    "gate_mixed",
                    f"Bramka {_name(s)} ma warunki słowne i warunki z danych. Zostaw jeden rodzaj.",
                    path,
                    s,
                )
            if len([e for e in nxt if not e.condition and not e.when]) > 1:
                v.err(
                    "gate_ambiguous",
                    f"Bramka {_name(s)} ma kilka gałęzi bez warunku — zostaw najwyżej jedną.",
                    path,
                    s,
                )
            for n, e in enumerate(data, 1):
                _gate_rule(v, s, e.when, n, path)
            if not data and pool_is_system(v, s):
                v.err(
                    "gate_system_data",
                    f"Bramka {_name(s)} stoi w ścieżce systemowej, więc nie ma agenta. Ustaw warunki z danych albo przenieś ją do toru agenta.",
                    path,
                    s,
                )
            elif not data and not s.instructions:
                v.err(
                    "gate_question",
                    f"Napisz, co rozstrzyga bramka {_name(s)}.",
                    f"{path}.instructions",
                    s,
                )
            continue
        if s.kind == "fork":
            _fork_conditions(v, s, nxt, path)
        if s.kind == "review":
            earlier = {x.id for x in v.spec.steps if x.id != s.id}
            for fld in s.form.all_fields():
                if fld.source == "step" and fld.step not in earlier:
                    v.err(
                        "review_source",
                        f"Pole „{fld.label}” w kroku {_name(s)} korzysta z kroku, którego nie ma.",
                        f"{path}.form",
                        s,
                    )
        params = {f.key: f for f in v.spec.inputs.all_fields()}
        for fld in s.form.all_fields():
            src = params.get(fld.path)
            if (
                fld.source == "input"
                and fld.type == "table"
                and src is not None
                and src.type == "table"
            ):
                missing = [
                    c.label or c.key
                    for c in fld.columns
                    if c.key not in {x.key for x in src.columns}
                ]
                if missing:
                    v.err(
                        "input_table_columns",
                        f"Tabela „{fld.label}” w kroku {_name(s)} ma kolumny, których nie ma w parametrze "
                        f"„{src.label or src.key}”: {', '.join(missing)}.",
                        f"{path}.form",
                        s,
                    )
        if s.form.read_only:
            # tylko do odczytu: człowiek niczego nie wpisze, więc każde pole musi mieć skąd wziąć wartość
            for fld in s.form.all_fields():
                if fld.is_input and fld.source == "manual" and not fld.ai:
                    v.err(
                        "read_only_source",
                        f"Pole „{fld.label}” w kroku {_name(s)}: pole w formularzu tylko do odczytu "
                        "musi mieć źródło danych.",
                        f"{path}.form",
                        s,
                    )
        if s.kind == "publish":
            _publish_step(v, s, path)
        objects_shown = [f for f in s.form.all_fields() if f.type == "object"]
        for fld in objects_shown:
            _object_element(v, s, fld, path)
        if s.kind in ("manual", "review"):
            _assignee_sources(v, s, path)
        if s.kind == "manual" and s.ack and not s.instructions.strip():
            v.err(
                "ack_body",
                f"Krok {_name(s)}: wpisz treść zadania do odhaczenia.",
                f"{path}.instructions",
                s,
            )
        if (
            s.kind in ("manual", "review", "publish")
            and s.form.empty
            and not (s.kind == "manual" and (objects_shown or s.ack))
        ):
            v.err(
                "manual_form",
                f"Krok {_name(s)} nie ma pól — zbuduj formularz.",
                f"{path}.form",
                s,
            )
        if s.kind in OBJECT_KINDS:
            _object_step(v, s, path)
        if s.kind == "service_call":
            _service_step(v, s, path)
        if s.kind == "script":
            _script_step(v, s, path)
        if s.kind == "subprocess" and not s.process_id:
            v.err(
                "subprocess_missing",
                f"Wybierz proces, który uruchamia krok {_name(s)}.",
                f"{path}.process_id",
                s,
            )
        if not nxt:
            v.err("no_next", f"Wskaż, co dzieje się po kroku {_name(s)}.", path, s)
        elif len(nxt) > 1 and s.kind != "fork":
            v.err(
                "many_next",
                f"Krok {_name(s)} ma kilka dróg dalej — do rozgałęzienia użyj bramki.",
                path,
                s,
            )
        if len(rework) > 1:
            v.err(
                "many_rework",
                f"Krok {_name(s)} ma kilka dróg „gdy odrzucone” — zostaw jedną.",
                path,
                s,
            )


def _assignee_sources(v: _V, s: Step, path: str) -> None:
    """Osoby i grupy z parametrów: parametr istnieje i ma typ „Użytkownik” albo „Grupa”."""
    params = {f.key: f for f in v.spec.inputs.input_fields()}
    for src in s.assignees.sources:
        kind, _, key = src.partition(":")
        if kind != "input":
            continue
        fld = params.get(key)
        if fld is None or fld.type not in ("user", "group"):
            v.err(
                "assignee_source",
                f"Krok {_name(s)}: zadanie przydziela parametr „{key}”, którego nie ma albo nie jest typu "
                "„Użytkownik” ani „Grupa”.",
                f"{path}.assignees.sources",
                s,
            )


def _object_element(v: _V, s: Step, fld: FormField, path: str) -> None:
    """Element „Obiekt” w formularzu: tylko zadanie manualne, wybrany obiekt i sposób pobrania rekordów."""
    where = f"Element „{fld.label or 'Obiekt'}” w kroku {_name(s)}"
    if s.kind != "manual":
        v.err(
            "object_element_kind",
            f"{where}: obiekt można dodać tylko w zadaniu manualnym.",
            f"{path}.form",
            s,
        )
        return
    if not fld.object_id:
        v.err("object_element_object", f"{where}: wybierz typ obiektu.", f"{path}.form", s)
        return
    if fld.records_from:
        src = v.spec.step(fld.records_from)
        if src is None or src.kind != "object_read" or src.object_id != fld.object_id:
            v.err(
                "object_element_records",
                f"{where}: rekordy muszą pochodzić z kroku „Odczytaj z obiektu” tego samego obiektu.",
                f"{path}.form",
                s,
            )
        return
    conditions = list(filter_expr.conditions(fld.filters))
    if not conditions or any(not c.field or c.value in (None, "") for c in conditions):
        v.err(
            "object_element_records",
            f"{where}: określ, jak pobrać rekordy (warunki z polem i wartością albo krok odczytu).",
            f"{path}.form",
            s,
        )


def _publish_step(v: _V, s: Step, path: str) -> None:
    """Krok „Publikuj wynik”: źródła pól formularza i powiązania wyniku muszą wskazywać istniejące kroki."""
    others = {x.id for x in v.spec.steps if x.id != s.id}
    for fld in s.form.all_fields():
        if fld.source == "step" and fld.step not in others:
            v.err(
                "publish_source",
                f"Pole „{fld.label}” w kroku {_name(s)} korzysta z kroku, którego nie ma.",
                f"{path}.form",
                s,
            )
    exprs = [s.result_subject, s.result_status, *s.result_search]
    for expr in (e for e in exprs if e):
        kind, _, rest = expr.partition(":")
        ref = rest.split(".")[0]
        if kind not in ("const", "input", "data", "tool", "step", "field", "tpl", "system"):
            v.err("publish_source", f"Niepoprawne źródło „{expr}” w kroku {_name(s)}.", path, s)
        elif kind in ("data", "tool", "step", "field") and ref not in others:
            v.err("publish_source", f"Krok „{ref}” z źródła „{expr}” nie istnieje.", path, s)
    if s.result_subject and not (s.object_id and s.record_key):
        v.err(
            "publish_subject",
            f"Wskaż obiekt i pole klucza, z którym krok {_name(s)} wiąże wynik.",
            f"{path}.result_subject",
            s,
        )


_SOURCE = re.compile(
    r"^(input:[A-Za-z][A-Za-z0-9_]*(\.[A-Za-z0-9_]+)*|data:[a-z][a-z0-9_]*(\.[A-Za-z0-9_]+)*|tool:[a-z][a-z0-9_]*(\.@?[A-Za-z0-9_]+)+|step:[a-z][a-z0-9_]*|field:[a-z][a-z0-9_]*\.[a-z][a-z0-9_]*|row:\S+|tpl:.*|system:[a-z_]+|const:.*)$",
    re.S,
)


def _before(spec: ProcessSpec, step_id: str) -> set[str]:
    """Kroki, które poprzedzają ``step_id`` na jakiejkolwiek ścieżce (wstecz po wszystkich przejściach)."""
    incoming: dict[str, list[str]] = {}
    for e in spec.edges:
        incoming.setdefault(e.target, []).append(e.source)
    seen: set[str] = set()
    stack = list(incoming.get(step_id, []))
    while stack:
        sid = stack.pop()
        if sid in seen or sid == step_id:
            continue
        seen.add(sid)
        stack.extend(incoming.get(sid, []))
    return seen


def _fork_conditions(v: _V, s: Step, edges: list[Edge], path: str) -> None:
    """Bramka „wszystkimi naraz”: każda gałąź rusza zawsze, z warunku słownego (AI) albo z warunku z danych."""
    for n, e in enumerate(edges, 1):
        if e.condition and e.when:
            v.err(
                "gate_mixed",
                f"Gałąź {n} bramki {_name(s)} ma warunek słowny i z danych. Zostaw jeden.",
                path,
                s,
            )
        _gate_rule(v, s, e.when, n, path)
    if any(e.condition for e in edges) and pool_is_system(v, s):
        v.err(
            "gate_system_data",
            f"Bramka {_name(s)} stoi w ścieżce systemowej, więc nie ma agenta. Ustaw warunki z danych albo przenieś ją do toru agenta.",
            path,
            s,
        )


def _gate_rule(v: _V, s: Step, rule: Rule | None, n: int, path: str) -> None:
    """Warunek z danych: poprawne źródło z kroku przed bramką i wartość do porównania."""
    if rule is None:
        return
    where = f"Gałąź {n} bramki {_name(s)}"
    kind, _, rest = rule.source.partition(":")
    if not _SOURCE.match(rule.source) or kind not in (
        "input",
        "step",
        "field",
        "data",
        "tool",
        "system",
    ):
        v.err("gate_rule", f"{where}: wybierz, skąd wziąć wartość.", path, s)
        return
    if rule.value_from and not _SOURCE.match(rule.value_from):
        v.err("gate_rule", f"{where}: niepoprawne źródło wartości do porównania.", path, s)
    elif not rule.value_from and not rule.value.strip():
        v.err("gate_rule", f"{where}: wpisz wartość do porównania.", path, s)
    ref = rest.split(".")[0]
    if (
        kind == "input"
        and "." not in rest
        and ref not in {f.key for f in v.spec.inputs.all_fields()}
    ):
        v.err("gate_rule", f"{where}: parametr „{rest}” nie istnieje.", path, s)
    if kind in ("step", "field", "data", "tool") and v.spec.step(ref) is None:
        v.err("gate_rule", f"{where}: krok „{ref}” nie istnieje.", path, s)
    elif kind in ("step", "field", "data", "tool") and v.spec.step(v.spec.start or ""):
        if ref not in reachable_before(v.spec, s.id):
            v.err(
                "gate_rule",
                f"{where}: krok „{ref}” nie leży przed bramką na żadnej drodze od startu.",
                path,
                s,
            )


def _match_rules(v: _V, s: Step, path: str, check: Callable[[str, str, str], None]) -> None:
    """Reguły zaawansowanego odszukania rekordu: każda ma warunek z polem, a wartości biorą się z kroków przed nim."""
    before = _before(v.spec, s.id)
    for i, rule in enumerate(s.record_match):
        where = f"{path}.record_match.{i}"
        conds = list(filter_expr.conditions(rule.filters))
        if not conds:
            v.err("object_match", f"Reguła {i + 1} w kroku {_name(s)} nie ma warunku.", where, s)
        for c in conds:
            if not c.field:
                v.err(
                    "object_match",
                    f"Warunek reguły {i + 1} w kroku {_name(s)} nie ma pola.",
                    where,
                    s,
                )
            if not (isinstance(c.value, str) and _SOURCE.match(c.value)):
                continue
            kind, _, rest = c.value.partition(":")
            if kind in ("input", "step", "field", "data", "tool", "row", "system"):
                check(c.value, where, f"Reguła {i + 1}, pole „{c.field}”")
            ref = rest.split(".")[0]
            if kind in ("step", "field", "data", "tool") and ref != s.id and ref not in before:
                v.err(
                    "object_match",
                    f"Reguła {i + 1} w kroku {_name(s)} bierze wartość z kroku „{ref}”, "
                    "który nie poprzedza tego kroku.",
                    where,
                    s,
                )


def _service_step(v: _V, s: Step, path: str) -> None:
    """Krok „Wywołaj usługę”: usługa i operacja wybrane, a źródła wartości argumentów poprawne i z kroków przed nim.
    Zgodność z definicją operacji (nazwy, wymagane argumenty) sprawdza ``processes.service`` na bazie."""
    if not s.service_id or not s.service_operation:
        v.err(
            "service_missing",
            f"Wybierz usługę i operację w kroku {_name(s)}.",
            f"{path}.service_id",
            s,
        )
    steps = {x.id for x in v.spec.steps if x.id != s.id}
    inputs = {f.key for f in v.spec.inputs.all_fields()}
    sources = [(f"{path}.call_params.{k}", f"Argument „{k}”", e) for k, e in s.call_params.items()]
    if s.service_environment:
        sources.append((f"{path}.service_environment", "Środowisko", s.service_environment))
    for where, label, expr in sources:
        if not _SOURCE.match(expr):
            v.err("service_source", f"{label}: niepoprawne źródło „{expr}”.", where, s)
            continue
        kind, _, rest = expr.partition(":")
        ref = rest.split(".")[0]
        if kind in ("step", "field", "data", "tool") and ref not in steps:
            v.err("service_source", f"{label}: krok „{ref}” nie istnieje.", where, s)
        if kind == "input" and "." not in rest and rest not in inputs:
            v.err("service_source", f"{label}: parametr „{rest}” nie istnieje.", where, s)
        if kind == "row":
            v.err(
                "service_source",
                f"{label}: źródło „row:” działa tylko w zapisie wierszy.",
                where,
                s,
            )


def _script_step(v: _V, s: Step, path: str) -> None:
    """Krok „Skrypt”: kod parsuje się i ma ``main``, a źródła wartości są poprawne."""
    error = script.syntax_error(s.script) if s.script else "Wpisz kod skryptu."
    if error:
        v.err("script_code", f"Krok {_name(s)}: {error}", f"{path}.script", s)
    steps = {x.id for x in v.spec.steps if x.id != s.id}
    inputs = {f.key for f in v.spec.inputs.all_fields()}
    for key, expr in s.script_inputs.items():
        where, label = f"{path}.script_inputs.{key}", f"Wartość „{key}”"
        if not _SOURCE.match(expr):
            v.err("script_source", f"{label}: niepoprawne źródło „{expr}”.", where, s)
            continue
        kind, _, rest = expr.partition(":")
        ref = rest.split(".")[0]
        if kind in ("step", "field", "data", "tool") and ref not in steps:
            v.err("script_source", f"{label}: krok „{ref}” nie istnieje.", where, s)
        if kind == "input" and "." not in rest and rest not in inputs:
            v.err("script_source", f"{label}: parametr „{rest}” nie istnieje.", where, s)
        if kind == "row":
            v.err(
                "script_source", f"{label}: źródło „row:” działa tylko w zapisie wierszy.", where, s
            )


def _object_step(v: _V, s: Step, path: str) -> None:
    """Kroki „Zapisz do obiektu” i „Odczytaj z obiektu”: obiekt, mapowanie pól i źródła wartości."""
    if not s.object_id:
        v.err("object_missing", f"Wybierz obiekt w kroku {_name(s)}.", f"{path}.object_id", s)
    steps = {x.id for x in v.spec.steps if x.id != s.id}
    inputs = {f.key for f in v.spec.inputs.all_fields()}

    def check(expr: str, where: str, label: str) -> None:
        if not _SOURCE.match(expr):
            v.err("object_source", f"{label}: niepoprawne źródło „{expr}”.", where, s)
            return
        kind, _, rest = expr.partition(":")
        ref = rest.split(".")[0]
        if kind in ("step", "field", "data", "tool") and ref not in steps:
            v.err("object_source", f"{label}: krok „{ref}” nie istnieje.", where, s)
        if kind == "input" and "." in rest:
            pass  # ścieżka w danych zdarzenia (także w podprocesie, który dostaje je od rodzica)
        elif kind == "input" and rest not in inputs:
            v.err("object_source", f"{label}: parametr „{rest}” nie istnieje.", where, s)
        if kind == "row" and not s.record_rows:
            v.err("object_source", f"{label}: źródło „row:” wymaga wierszy kroku.", where, s)

    if s.kind == "object_save":
        if not s.record_map:
            v.err(
                "object_map",
                f"Wskaż, skąd brać wartości pól w kroku {_name(s)}.",
                f"{path}.record_map",
                s,
            )
        advanced = s.record_mode == "upsert" and bool(s.record_match)
        if advanced:
            _match_rules(v, s, path, check)
        match_keys = [] if advanced else [k for k in [s.record_key, *s.record_keys] if k]
        if s.record_mode == "upsert" and not advanced and not match_keys:
            v.err(
                "object_key",
                f"Wybierz pole, po którym krok {_name(s)} aktualizuje rekordy.",
                f"{path}.record_key",
                s,
            )
        for mk in match_keys if s.record_mode == "upsert" else []:
            if mk not in s.record_map:
                v.err(
                    "object_key",
                    f"Pole klucza „{mk}” musi mieć źródło wartości.",
                    f"{path}.record_key",
                    s,
                )
        for key, expr in s.record_map.items():
            check(expr, f"{path}.record_map.{key}", f"Pole „{key}”")
        if s.record_rows:
            check(s.record_rows, f"{path}.record_rows", "Wiersze")
            if not s.record_rows.startswith(("step:", "field:", "input:", "data:", "tool:")):
                v.err(
                    "object_source",
                    "Wiersze mogą pochodzić z kroku, z pola tabeli, z listy w danych kroku albo z tablicy zdarzenia.",
                    f"{path}.record_rows",
                    s,
                )
    else:
        for i, flt in enumerate(filter_expr.conditions(s.record_filters)):
            if not flt.field:
                v.err(
                    "object_filter",
                    f"Warunek {i + 1} filtra w kroku {_name(s)} nie ma pola.",
                    f"{path}.record_filters",
                    s,
                )
            elif isinstance(flt.value, str) and flt.value.startswith(("input:", "step:", "field:")):
                check(flt.value, f"{path}.record_filters", f"Filtr „{flt.field}”")


def _graph(v: _V) -> None:
    ids = {s.id for s in v.spec.steps}
    succ: dict[str, set[str]] = {i: set() for i in ids}
    pred: dict[str, set[str]] = {i: set() for i in ids}
    flow_pred: dict[str, set[str]] = {i: set() for i in ids}  # bez dróg „gdy błąd”
    for e in v.spec.edges:
        if e.source in ids and e.target in ids:
            succ[e.source].add(e.target)
            pred[e.target].add(e.source)
            if e.kind != "error":
                flow_pred[e.target].add(e.source)
    start = v.spec.start if v.spec.start in ids else None
    ends = [s.id for s in v.spec.steps if s.kind == "end"]
    # ścieżka błędu zaczyna się od jej kroków bez wejścia — silnik wchodzi tam po błędzie (A15)
    error_pools = {p.id for p in v.spec.pools if p.error}
    for p in v.spec.pools:
        members = [s for s in v.spec.steps if s.pool == p.id]
        if p.error and members and all(flow_pred[s.id] for s in members):
            v.err("error_entry", f"Ścieżka błędu „{p.name or p.id}” nie ma kroku wejścia.", "pools")
    entries = [s.id for s in v.spec.steps if s.pool in error_pools and not flow_pred[s.id]]
    reachable = _bfs([start, *entries], succ) if start else set()
    can_finish = _bfs(ends, pred)
    for i, s in enumerate(v.spec.steps):
        if start and s.id not in reachable:
            v.err("unreachable", f"Do kroku {_name(s)} nie prowadzi żadna droga.", f"steps.{i}", s)
        elif ends and s.id not in can_finish:
            v.err(
                "no_exit",
                f"Z kroku {_name(s)} nie da się dojść do końca (pętla bez wyjścia).",
                f"steps.{i}",
                s,
            )


#: źródła listy elementów pętli i liczby przejść
_LOOP_SOURCES = ("input", "step", "field", "data", "tool")


def loop_body(spec: ProcessSpec, loop_id: str) -> set[str]:
    """Kroki wewnątrz pętli: osiągalne z kroku ``loop`` drogami dalej i do poprawki, bez wejścia za jej koniec."""
    end = next((s.id for s in spec.steps if s.kind == "loop_end" and s.loop_of == loop_id), None)
    succ: dict[str, set[str]] = {}
    for e in spec.edges:
        if e.kind != "error":
            succ.setdefault(e.source, set()).add(e.target)
    seen: set[str] = set()
    stack = list(succ.get(loop_id, ()))
    while stack:
        sid = stack.pop()
        if sid in seen or sid in (loop_id, end):
            continue
        seen.add(sid)
        stack.extend(succ.get(sid, ()))
    return seen


def _loop_source(v: _V, s: Step, expr: str, where: str, label: str) -> None:
    kind, _, rest = expr.partition(":")
    if not _SOURCE.match(expr) or kind not in _LOOP_SOURCES:
        v.err("loop_source", f"{label} w kroku {_name(s)}: wybierz, skąd wziąć wartość.", where, s)
        return
    ref = rest.split(".")[0]
    if (
        kind == "input"
        and "." not in rest
        and ref not in {f.key for f in v.spec.inputs.all_fields()}
    ):
        v.err(
            "loop_source", f"{label} w kroku {_name(s)}: parametr „{rest}” nie istnieje.", where, s
        )
    if kind != "input" and v.spec.step(ref) is None:
        v.err("loop_source", f"{label} w kroku {_name(s)}: krok „{ref}” nie istnieje.", where, s)


def _loops(v: _V) -> None:
    """Pętla: para kroków „Pętla” i „Koniec pętli”, koniec leży za początkiem, a kroki w środku nie wychodzą
    z pętli inaczej niż przez jej koniec."""
    steps = v.spec.steps
    for i, s in enumerate(steps):
        path = f"steps.{i}"
        if s.kind == "loop":
            ends = [x for x in steps if x.kind == "loop_end" and x.loop_of == s.id]
            if len(ends) != 1:
                v.err(
                    "loop_end_missing",
                    f"Pętla {_name(s)} potrzebuje jednego kroku „Koniec pętli”.",
                    path,
                    s,
                )
                continue
            if s.id not in _before(v.spec, ends[0].id):
                v.err(
                    "loop_order", f"Koniec pętli {_name(s)} musi leżeć za jej początkiem.", path, s
                )
            if s.loop_mode == "list":
                if not s.loop_items:
                    v.err(
                        "loop_items",
                        f"Wskaż listę, po której idzie pętla {_name(s)}.",
                        f"{path}.loop_items",
                        s,
                    )
                else:
                    _loop_source(v, s, s.loop_items, f"{path}.loop_items", "Lista elementów")
            elif s.loop_count_from:
                _loop_source(v, s, s.loop_count_from, f"{path}.loop_count_from", "Liczba przejść")
            body = loop_body(v.spec, s.id)
            for x in steps:
                if x.id in body and x.kind == "end":
                    v.err(
                        "loop_escape",
                        f"Krok {_name(x)} kończy proces w środku pętli {_name(s)}. Wyjście z pętli prowadzi przez jej koniec.",
                        path,
                        s,
                    )
        elif s.kind == "loop_end":
            start = v.spec.step(s.loop_of) if s.loop_of else None
            if start is None or start.kind != "loop":
                v.err(
                    "loop_start_missing", f"Krok {_name(s)} nie ma swojego początku pętli.", path, s
                )
            rule = s.loop_check
            if rule is not None:
                _loop_source(v, s, rule.source, f"{path}.loop_check", "Warunek zliczania")
                if rule.value_from:
                    _loop_source(
                        v, s, rule.value_from, f"{path}.loop_check", "Wartość do porównania"
                    )
                elif not rule.value.strip():
                    v.err(
                        "loop_source",
                        f"Warunek zliczania w kroku {_name(s)}: wpisz wartość do porównania.",
                        f"{path}.loop_check",
                        s,
                    )


def _forks(v: _V) -> None:
    """„Rozdziel” i „Połącz”: co najmniej dwie gałęzie, wszystkie kończą się na tym samym „Połącz” i nie mają
    żadnych innych wejść ani wyjść."""
    forks = analyze(v.spec)
    error_pools = {p.id for p in v.spec.pools if p.error}
    steps = {s.id: s for s in v.spec.steps}
    index = {s.id: i for i, s in enumerate(v.spec.steps)}
    used_joins: set[str] = set()
    for fork_id, fork in forks.items():
        s, path = steps[fork_id], f"steps.{index[fork_id]}"
        if not 2 <= len(fork.branches) <= MAX_BRANCHES:
            v.err(
                "fork_branches",
                f"Krok {_name(s)} potrzebuje od 2 do {MAX_BRANCHES} gałęzi.",
                path,
                s,
            )
        used_joins |= {j for b in fork.branches for j in b.joins}
        if fork.branches and not any(b.joins for b in fork.branches):
            v.err("join_orphan", f"Krok {_name(s)} nie ma swojego kroku „Połącz”.", path, s)
            continue
        if fork.branches and fork.join is None:
            v.err(
                "fork_join",
                f"Wszystkie gałęzie kroku {_name(s)} muszą dojść do tego samego „Połącz”.",
                path,
                s,
            )
        for b in fork.branches:
            if steps[b.start].kind == "join":
                v.err("fork_join", f"Gałąź kroku {_name(s)} nie ma żadnego kroku.", path, s)
        body = fork.body
        seen: set[str] = set()
        for b in fork.branches:
            if seen & b.steps:
                v.err(
                    "fork_boundary",
                    f"Gałęzie kroku {_name(s)} łączą się przed „Połącz”.",
                    path,
                    s,
                )
                break
            seen |= b.steps
        starts = {b.start for b in fork.branches}
        for e in v.spec.edges:
            entering = e.target in body and e.source not in body
            if entering and not (e.source == fork_id and e.kind == "next" and e.target in starts):
                v.err(
                    "fork_boundary",
                    f"Przejście prowadzi do gałęzi kroku {_name(s)} z zewnątrz.",
                    f"edges.{v.spec.edges.index(e)}",
                    s,
                )
            leaving = e.source in body and e.target in steps and e.target not in body
            if leaving and steps[e.target].kind != "join":
                v.err(
                    "fork_boundary",
                    f"Przejście wyprowadza z gałęzi kroku {_name(s)}. Gałąź kończy się na „Połącz”.",
                    f"edges.{v.spec.edges.index(e)}",
                    s,
                )
            if e.source == fork_id and e.kind == "error" and e.target in body:
                v.err(
                    "fork_boundary",
                    f"Droga „gdy błąd” kroku {_name(s)} nie może prowadzić do jego gałęzi.",
                    path,
                    s,
                )
        for x in v.spec.steps:
            if x.id in body and x.kind == "end":
                v.err(
                    "fork_end",
                    f"Krok {_name(x)} kończy proces w środku gałęzi. Gałąź kończy się na „Połącz”.",
                    path,
                    x,
                )
            if x.id in body and x.pool in error_pools:
                v.err(
                    "fork_error_pool",
                    f"Krok {_name(x)} ze ścieżki błędu nie może stać w gałęzi.",
                    path,
                    x,
                )
            if x.kind == "loop_end" and x.loop_of in steps:
                inside = [b for b in fork.branches if (x.id in b.steps) != (x.loop_of in b.steps)]
                if inside:
                    v.err(
                        "fork_boundary",
                        f"Pętla {_name(steps[x.loop_of])} musi w całości leżeć w jednej gałęzi.",
                        path,
                        x,
                    )
    for i, s in enumerate(v.spec.steps):
        if s.kind == "join" and s.id not in used_joins:
            v.err("join_orphan", f"Krok {_name(s)} nie ma swojej bramki.", f"steps.{i}", s)


def _bfs(roots: list[str], adj: dict[str, set[str]]) -> set[str]:
    seen = set(roots)
    queue = deque(roots)
    while queue:
        for nxt in adj.get(queue.popleft(), ()):
            if nxt not in seen:
                seen.add(nxt)
                queue.append(nxt)
    return seen


_STEP_REF = re.compile(r"^(?:step|field|data|tool):([a-z][a-z0-9_]*)")


def _step_refs(raw: object, out: set[str]) -> None:
    """Kroki wskazane w źródłach wartości kroku: wyrażenia ``step:``/``field:``/``data:``/``tool:``
    i pola formularza ze źródłem ``step``."""
    if isinstance(raw, str):
        m = _STEP_REF.match(raw)
        if m:
            out.add(m.group(1))
    elif isinstance(raw, dict):
        if raw.get("source") == "step" and isinstance(raw.get("step"), str) and raw["step"]:
            out.add(raw["step"])
        for value in raw.values():
            _step_refs(value, out)
    elif isinstance(raw, list):
        for item in raw:
            _step_refs(item, out)


def reachable_before(spec: ProcessSpec, step_id: str) -> set[str]:
    """Kroki, z których ``step_id`` może brać wartości: leżą na jakiejś drodze od startu (albo od wejścia
    ścieżki błędu) do tego kroku. Krok ścieżki błędu widzi też cały główny przebieg, bo błąd mógł paść wszędzie."""
    ids = {s.id for s in spec.steps}
    if spec.start not in ids:
        return set()
    succ: dict[str, set[str]] = {}
    flow_pred: dict[str, set[str]] = {}
    for e in spec.edges:
        succ.setdefault(e.source, set()).add(e.target)
        if e.kind != "error":
            flow_pred.setdefault(e.target, set()).add(e.source)
    error_pools = {p.id for p in spec.pools if p.error}
    entries = [s.id for s in spec.steps if s.pool in error_pools and not flow_pred.get(s.id)]
    allowed = _before(spec, step_id) & _bfs([spec.start or "", *entries], succ)
    own = next((s for s in spec.steps if s.id == step_id), None)
    if own and own.pool in error_pools:
        allowed |= _bfs([spec.start or ""], succ)
    allowed.discard(step_id)
    return allowed


def _sources_reachable(v: _V) -> None:
    """Źródło wartości może wskazywać tylko krok, który leży przed krokiem na drodze od startu."""
    ids = {s.id: s for s in v.spec.steps}
    if v.spec.start not in ids:
        return
    for i, s in enumerate(v.spec.steps):
        refs: set[str] = set()
        # reguły dopasowania mają własny komunikat (``object_match``)
        _step_refs(s.model_dump(exclude={"record_match"}), refs)
        refs = {r for r in refs if r in ids and r != s.id}
        if not refs:
            continue
        allowed = reachable_before(v.spec, s.id)
        for ref in sorted(refs - allowed):
            v.err(
                "source_unreachable",
                f"Krok {_name(s)} bierze wartość z kroku {_name(ids[ref])}, który nie leży przed nim "
                "na żadnej drodze od startu. Wybierz źródło z kroku wcześniejszego.",
                f"steps.{i}",
                s,
            )
