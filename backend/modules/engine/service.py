# SPDX-License-Identifier: LicenseRef-ABPM
"""Silnik procesów: przebieg krok po kroku w procesie API (jedno zadanie asyncio na przebieg).

Stan przebiegu żyje w bazie (``ProcessRun.state``), więc czekanie na człowieka lub zegar nie wymaga procesu:
po odpowiedzi człowieka (``on_task_done``) albo po upływie czasu (``tick``) przebieg jest wznawiany od zapisanego
miejsca. Przerwane restartem uruchomienie agenta kończy przebieg błędem (``recover``) — jak w A09.

Rodzaje kroków: zadanie (agent; opcje: pytanie do człowieka, akceptacja, droga „gdy odrzucone”), zadanie manualne
(człowiek, formularz), bramka (agent wybiera drogę), oczekiwanie (zegar, opcjonalne ponowienie), koniec.
Błąd kroku → ścieżka błędu (pool ``error``), a bez niej — koniec z błędem.
"""

from __future__ import annotations

import asyncio
import contextlib
import copy
import json
import logging
import random
import re
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any

from sqlalchemy import (
    ColumnElement,
    Select,
    column,
    delete,
    event,
    func,
    literal_column,
    or_,
    select,
    table,
    update,
)
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core import filter_expr, listing, script, world
from app.core.db import utcnow
from app.core.errors import Conflict, DomainError, Issue, NotFound
from app.core.filter_expr import Condition
from app.core.nodes import NODE_ID, RENEW_SECONDS, lease_until
from app.core.redaction import MASK, TOKEN_LITERAL, redact, redact_text
from app.core.taint import OWN_DATA, Mark, join
from modules import (
    agents,
    artifacts,
    audit,
    files,
    forms,
    human,
    identity,
    objects,
    processes,
    services,
    settings,
)
from modules.agents import ToolScope
from modules.engine import (
    checkpoints,
    excerpts,
    links,
    protocol,
    provenance,
    structured,
    visibility,
)
from modules.engine import search as step_search
from modules.engine.checkpoints import Checkpoints
from modules.engine.holds import PHASE as HOLD_PHASE
from modules.engine.holds import Holding
from modules.engine.locking import Locking
from modules.engine.models import OPEN_STATUSES, ProcessRun, StepRun
from modules.engine.parallel import Parallel, branch_tree, lost_race, rolled_back
from modules.engine.rewind import (
    Rewind,
    check_stop_at,
    next_reused,
    remember_saved,
)
from modules.engine.seats import Seat, released
from modules.engine.structured import dig
from modules.engine.worlds import Twin
from modules.forms import Form, FormField, parse_date_value, summarize, validate_values
from modules.identity import Permission, Principal, access, new_id
from modules.processes import ASK_PREFIX, Process, ProcessSpec, Rule, Step, analyze_forks, loop_body
from modules.runtime import AgentRun, LimitExceeded, RunEvent, RunManager, metrics
from modules.runtime import provenance as agent_provenance

log = logging.getLogger("abpm.engine")

#: dane wejściowe budowane przez silnik (parametry, wyniki rodzica, dane zdarzenia): limit z czytelnym błędem, bez ucinania
MAX_STORED_INPUT = structured.MAX_VALUE_CHARS
#: od tej wielkości odpowiedź usługi zapisujemy w stanie raz (w wywołaniu), nie drugi raz w ``data``
SINGLE_COPY_FROM = 100_000
MAX_SUMMARY = 300
TICK_SECONDS = 15
#: ile przebiegów naraz pracuje na bazie w jednym węźle, reszta czeka w kolejce (inaczej tysiące naraz wyczerpują
#: pulę połączeń i przebiegi kończą się błędem). Czekanie na agenta nie zajmuje miejsca.
MAX_DRIVING = 16
#: z tego tylu to przebiegi budzone przez zegar i przejęcie, żeby zaległości nie zatrzymały startów od ludzi
MAX_WOKEN_DRIVING = 8
#: ilu przebiegom zegar ustawia „w toku” jednym zapisem
WAKE_BATCH = 500
#: ile razy z rzędu (bez ukończonego kroku) przebieg wznawia się sam po restarcie serwera
MAX_AUTO_RESUMES = 10
#: losowy odczyt rekordów: z ilu pasujących rekordów losujemy
RANDOM_POOL = 1000
FULL_SCOPE_PROMPT = "Zakres narzędzi tego kroku został zdjęty: masz teraz wszystkie swoje narzędzia. Wykonaj krok do końca."
RESUME_PROMPT = (
    "Poprzednie uruchomienie tego kroku zostało przerwane (restart serwera XBPM). Sprawdź w katalogu roboczym, "
    "co już zrobiono, i dokończ krok od miejsca, w którym przerwano — nie zaczynaj od nowa."
)
#: ile razy asystent napraw może wznowić ten sam przebieg
MAX_REPAIR_RESUMES = 5
#: krok czeka na zgodę człowieka na obce dane w argumencie sterującym (bariera, A46)
TAINT_PHASE = "taint"
#: przebieg z obcą treścią czeka, aż właściciel procesu zdecyduje o usunięciu (A46, niezależnie od bariery)
DELETE_PHASE = "delete"
DELETE_CANCELLED = "Anulowano, nie usunięto."
TAINT_REFUSED = "Człowiek nie zgodził się na wywołanie z danymi spoza firmy."
TAINT_UNCHECKED = "Bariera nie mogła sprawdzić wywołania, więc zostało wstrzymane."
TAINT_APPROVED = (
    "Człowiek zgodził się na wstrzymane wywołanie. Wykonaj je teraz z dokładnie tymi samymi argumentami "
    "sterującymi i dokończ krok."
)
MESSAGES = {
    "discarded": "Odrzucony po błędzie.",
    "cancelled": "Przerwano na prośbę użytkownika.",
    "restart": "Przerwane — serwer XBPM został ponownie uruchomiony.",
    "internal": "Proces zatrzymał się nieoczekiwanie. Spróbuj uruchomić go ponownie.",
    "stopped": "Proces zatrzymany: wynik odrzucony po wyczerpaniu poprawek.",
    "no_step": "Proces odwołuje się do kroku, którego nie ma.",
    "no_agent": "Bramka nie ma agenta, który mógłby rozstrzygnąć — dodaj agenta do procesu.",
    "no_branch": "Agent nie wskazał drogi z bramki, a nie ma drogi „w pozostałych przypadkach”.",
    "no_rule": "Żaden warunek bramki nie pasuje do danych, a nie ma drogi „w pozostałych przypadkach”.",
}


_EDGE = re.compile(r"^[#*>\s-]+|[#*>\s-]+$")


def _json_object(text: str) -> Any:
    """Pierwszy obiekt JSON z odpowiedzi AI (cała odpowiedź, blok kodu albo pierwszy ``{`` w tekście)."""
    decoder = json.JSONDecoder()
    for start in [0, *(i for i, ch in enumerate(text) if ch == "{")]:
        try:
            value, _ = decoder.raw_decode(text[start:].lstrip())
        except ValueError:
            continue
        if isinstance(value, dict):
            return value
    return None


#: nagłówek bloku parametrów, który silnik dokleja na początku danych wejściowych (sam w sobie nic nie mówi)
_PARAMS_HEAD = "Parametry procesu:"


def _first_line(text: str) -> str:
    line = next(
        (c for ln in text.splitlines() if (c := _EDGE.sub("", ln)) and c != _PARAMS_HEAD), ""
    )
    return line if len(line) <= 120 else line[:119] + "…"


_URL = re.compile(r"https?://[^\s)>\]\"']+")


def _show_value(value: Any) -> str:
    if isinstance(value, bool):
        return "tak" if value else "nie"
    if isinstance(value, list):
        return ", ".join(str(v) for v in value)
    return str(value)


def _table_columns(spec: ProcessSpec, step_id: str) -> list[list[tuple[str, str]]]:
    """Kolumny (klucz, etykieta) tabel, które późniejsze formularze biorą z wyniku tego kroku."""
    out: list[list[tuple[str, str]]] = []
    for other in spec.steps:
        for f in other.form.input_fields():
            if f.type == "table" and f.source == "step" and f.part == "table" and f.step == step_id:
                if f.columns:
                    out.append([(c.key, c.label) for c in f.columns])
    return out


def _direct_result(spec: ProcessSpec, st: dict[str, Any], step_id: str) -> bool:
    """Wynik kroku wraca od razu do aplikacji (kanał z „Pokaż wynik od razu”, krok tuż przed końcem)."""
    if (st.get("source") or {}).get("kind") != "app" or not any(
        c.show_result for c in spec.channels
    ):
        return False
    ends = {s.id for s in spec.steps if s.kind == "end"}
    return any(e.target in ends for e in spec.outgoing(step_id))


#: element „Obiekt”: ile rekordów dostaje człowiek (z kroku odczytu lub zapisu, według warunków)
OBJECT_ELEMENT_IDS = 200
OBJECT_ELEMENT_MATCHES = 50


class _TableError(Exception):
    """Wymagana tabela z kroku agenta jest brakująca albo błędna."""


_OP_SIGNS = {
    "eq": "=",
    "ne": "≠",
    "gt": ">",
    "gte": "≥",
    "lt": "<",
    "lte": "≤",
    "contains": "zawiera",
}


def _source_name(spec: ProcessSpec, source: str) -> str:
    """Nazwa wartości dla człowieka (wyrażenia źródeł nie pokazujemy): etykieta pola albo ostatni człon ścieżki."""
    kind, _, rest = source.partition(":")
    head, _, tail = rest.partition(".")
    step = spec.step(head)
    if kind == "field" and step is not None:
        found = next((f for f in step.form.all_fields() if f.key == tail), None)
        return found.label if found and found.label else tail
    if kind == "input":
        param = next((f for f in spec.inputs.all_fields() if f.key == rest), None)
        return param.label if param and param.label else rest.split(".")[-1]
    if kind == "step" and step is not None:
        return step.title
    if kind in ("data", "tool"):
        last = rest.split(".")[-1]
        if last != head:
            return last
        return step.title if step is not None else last
    return rest


def _rule_label(spec: ProcessSpec, rule: Rule) -> str:
    return f"{_source_name(spec, rule.source)} {_OP_SIGNS[rule.op]} {rule.value}"


def _clip_value(value: Any) -> str:
    if value is None:
        return "brak"
    text = _cell_text(value)
    return text if len(text) <= 200 else text[:200] + "…"


def _value_text(value: Any) -> str:
    """Wartość pola z wcześniejszego zadania jako tekst (tabela → wiersze „kolumna: wartość”)."""
    if value is None:
        return ""
    if isinstance(value, list):
        return "\n".join(
            "; ".join(f"{k}: {v}" for k, v in item.items()) if isinstance(item, dict) else str(item)
            for item in value
        )
    return _show_value(value)


def _cell_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "tak" if value else "nie"
    if isinstance(value, dict | list):
        return json.dumps(value, ensure_ascii=False)
    return str(value)


def _typed(field: FormField, value: Any) -> Any:
    """Wartość strukturalna (JSON z danych albo zdarzenia) w kształcie typu pola. Niepasująca = ``None``.
    Ponad limit = błąd, nigdy obcięta."""
    out = _shaped(field, value)
    if out is not None and (size := structured.size_of(out)) > structured.MAX_VALUE_CHARS:
        raise structured.too_big(f"Pole „{field.label}”", size)
    return out


def _shaped(field: FormField, value: Any) -> Any:
    if value is None:
        return None
    if field.type == "table":
        if not isinstance(value, list):
            return None
        keys = {c.key for c in field.columns}
        return [
            {str(k): _cell_text(v) for k, v in row.items() if not keys or k in keys}
            for row in value
            if isinstance(row, dict)
        ]
    if field.type == "json":
        return value
    if field.type == "data":
        return value if isinstance(value, dict) else {"wartość": value}
    if field.type == "status":
        return str(value).lower() if isinstance(value, bool) else _cell_text(value).strip()
    if field.type in ("number", "amount"):
        try:
            num = float(str(value).replace(",", "."))
        except ValueError:
            return None
        return int(num) if num == int(num) else num
    return _coerce(field, _cell_text(value))


def _coerce(field: FormField, raw: str) -> Any:
    """Tekst ze źródła → wartość pola; niepasujący do typu = ``None`` (człowiek zdecyduje)."""
    raw = raw.strip()
    if not raw or field.type == "table":
        return None
    if field.type == "number":
        try:
            num = float(raw.replace(",", "."))
        except ValueError:
            return None
        return int(num) if num == int(num) else num
    if field.type == "date":
        return raw if parse_date_value(field.date_format, raw) else None
    if field.type == "boolean":
        low = raw.lower()
        return (
            True
            if low in ("tak", "true", "yes")
            else False
            if low in ("nie", "false", "no")
            else None
        )
    if field.type == "choice":
        return field.option_key(raw)
    if field.type == "multi":
        picked = [p.strip() for p in raw.split(",")]
        keys = [field.option_key(p) for p in picked]
        return [k for k in keys if k is not None] if keys and None not in keys else None
    return raw


def system_actor(user_id: str) -> Principal:
    """Podproces działa w imieniu właściciela przebiegu nadrzędnego."""
    return Principal(
        user_id=user_id, username="", display_name="", permissions=frozenset({"process.run"})
    )


#: ``app``: aplikacja zewnętrzna (``external_api``), etykieta = nazwa aplikacji,
#: ``record_trigger``: wyzwalacz rekordu (A34), etykieta = nazwa wyzwalacza
SOURCE_KINDS = frozenset(
    {
        "manual",
        "chat",
        "event",
        "schedule",
        "web_form",
        "subprocess",
        "error",
        "app",
        "record_trigger",
    }
)


def _clean_source(source: dict[str, Any] | None) -> dict[str, Any]:
    """Źródło startu: rodzaj z listy + krótki opis (nazwa zdarzenia, harmonogram, adres formularza)."""
    kind = str((source or {}).get("kind") or "manual")
    depth = int((source or {}).get("depth") or 0)
    return {
        "kind": kind if kind in SOURCE_KINDS else "manual",
        "label": str((source or {}).get("label") or "")[:200],
        # ile działań agentów stoi nad tym przebiegiem (ochrona przed pętlą, ``modules/addons/agent_servers.py``)
        **({"depth": depth} if depth else {}),
    }


def _fresh_state() -> dict[str, Any]:
    return {"results": [], "rounds": {}, "notes": {}, "pending": None, "error": None}


def _status_from_form(step: Step, values: dict[str, Any]) -> str:
    """Status wyniku publikacji z pierwszego pola typu ``status`` w formularzu (etykieta opcji, gdy jest)."""
    for f in step.form.all_fields():
        if f.type == "status" and values.get(f.key) not in (None, ""):
            return f.option_label(_value_text(values[f.key]).strip())[:60]
    return ""


def _arg_typed(value: Any, schema: dict[str, Any]) -> Any:
    """Wartość źródła w typie ze schematu argumentu (liczba, tak/nie, JSON dla obiektu i listy); inaczej bez zmian."""
    kind = schema.get("type") if isinstance(schema, dict) else None
    if isinstance(value, str):
        text = value.strip()
        if kind == "integer":
            try:
                return int(float(text.replace(",", ".")))
            except ValueError:
                return value
        if kind == "number":
            try:
                return float(text.replace(",", "."))
            except ValueError:
                return value
        if kind == "boolean":
            return text.lower() in ("tak", "true", "yes", "1")
        if kind in ("object", "array"):
            try:
                return json.loads(text)
            except ValueError:
                return value
    elif kind == "string" and isinstance(value, int | float) and not isinstance(value, bool):
        return f"{value:g}" if isinstance(value, float) else str(value)
    return value


def _put_result(
    st: dict[str, Any],
    step: Step,
    text: str,
    mark: Mark | None = None,
    fields: provenance.Fields | None = None,
) -> None:
    """Wynik kroku razem z pochodzeniem (bez ``mark`` i ``fields`` wynika ono z definicji kroku)."""
    provenance.note(st, step, mark, fields)
    item = {"step": step.id, "title": step.title, "text": text}
    results: list[dict[str, Any]] = st["results"]
    for i, r in enumerate(results):
        if r["step"] == step.id:
            results[i] = item
            return
    results.append(item)


#: ile wierszy wyniku dopasowania trzymamy w stanie przebiegu i w audycie
MAX_MATCH_LOG = 200


def _match_summary(matches: list[dict[str, Any]]) -> str:
    """„reguła 1: 2, reguła 2: 1, bez trafień: 1 (dodano)” w kolejności reguł."""
    counts: dict[int | None, int] = {}
    for m in matches:
        counts[m["rule"]] = counts.get(m["rule"], 0) + 1
    parts = [
        f"reguła {r}: {n}" for r, n in sorted((r, n) for r, n in counts.items() if r is not None)
    ]
    if None in counts:
        result = next((m["result"] for m in matches if m["rule"] is None), "created")
        label = "dodano" if result == "created" else "pominięto"
        parts.append(f"bez trafień: {counts[None]} ({label})")
    return ", ".join(parts) or "brak wierszy"


#: dopisek pod tekstem, który AI napisała, widząc skrócone wyniki
PARTIAL_NOTE = "_Napisane na podstawie skróconych wyników kroków: całość jest w przebiegu._"


def _state_error(st: dict[str, Any]) -> str:
    """Komunikat, gdy stan przebiegu przekracza limit (inaczej pusty tekst)."""
    size = structured.size_of(st)
    if size <= structured.MAX_STATE_CHARS:
        return ""
    return structured.too_big("Dane zebrane w przebiegu", size, structured.MAX_STATE_CHARS).message


def _whole_context(lines: list[str]) -> str:
    """Dane dla AI budującej parametry: w całości albo czytelny błąd (kawałek dałby błędne parametry)."""
    text = "\n\n".join(lines)
    if len(text) > structured.AI_CONTEXT_CHARS:
        raise structured.too_big(
            "Dane z przebiegu są za duże dla AI, podaj źródła parametrów zamiast pytać AI",
            len(text),
            structured.AI_CONTEXT_CHARS,
        )
    return text


def _previous(st: dict[str, Any], step: Step) -> str:
    return next((r["text"] for r in st["results"] if r["step"] == step.id), "")


#: ile znaków tego, co proces wie, dostaje od razu asystent zadania manualnego
ASSISTANT_CONTEXT = 12_000
#: najwięcej osobnych zadań z jednego kroku (każda osoba z grupy dostaje własne)
MAX_SPLIT_TASKS = 200
#: wstawki w tytule i treści zadania człowieka, np. ``{input:tytul}`` (inne nawiasy klamrowe zostają)
_TASK_SLOT = re.compile(r"\{((?:input|field|data|system):[^{}\n]{1,200})\}")


def _people_ids(value: Any) -> list[str]:
    """Identyfikatory osób i grup z wartości z danych przebiegu: tekst (także po przecinku), lista, obiekt z ``id``."""
    if isinstance(value, dict):
        value = value.get("id")
    if isinstance(value, str):
        return [x.strip() for x in value.split(",") if x.strip()]
    if isinstance(value, list):
        return [i for v in value[:500] for i in _people_ids(v)]
    return []


async def _task_assignees(
    s: AsyncSession, step: Step, st: dict[str, Any], *, split: bool
) -> list[dict[str, Any]]:
    """Komu przydzielić zadanie z tego kroku: jedno przydzielenie na zadanie (puste = tylko osoby z dostępem do
    procesu). Osoby i grupy z kroku oraz ze źródeł w danych przebiegu (parametr „Użytkownik” albo „Grupa”).
    ``split``: każda osoba (także każdy członek grupy) dostaje własne zadanie."""
    given = step.assignees
    if not given.given:
        return [{}]
    picked: list[str] = []
    for src in given.sources:
        picked += _people_ids(Engine._resolve(src, st))
    users, groups = await identity.groups.resolve_people(s, picked)
    user_ids = list(dict.fromkeys([*given.user_ids, *users]))
    group_ids = list(dict.fromkeys([*given.group_ids, *groups]))
    if given.sources and not (users or groups) and not (given.user_ids or given.group_ids):
        raise DomainError(
            "engine.no_assignees",
            f"Krok „{step.title}”: dane przebiegu nie wskazują żadnej istniejącej osoby ani grupy.",
        )
    if not (split and given.split):
        return [{"user_ids": user_ids, "group_ids": group_ids, "only": given.only}]
    people = list(dict.fromkeys([*user_ids, *await identity.groups.member_ids(s, group_ids)]))
    if not people:
        raise DomainError(
            "engine.no_assignees", f"Krok „{step.title}”: wskazane grupy nie mają członków."
        )
    if len(people) > MAX_SPLIT_TASKS:
        raise DomainError(
            "engine.too_many_assignees",
            f"Krok „{step.title}”: najwyżej {MAX_SPLIT_TASKS} osób dostaje osobne zadania, "
            f"a wskazano {len(people)}.",
        )
    return [{"user_ids": [u], "group_ids": [], "only": True} for u in people]


def _task_text(text: str, st: dict[str, Any]) -> str:
    """Tytuł albo treść zadania z wartościami z przebiegu w miejscu wstawek ``{input:…}``."""
    return _TASK_SLOT.sub(lambda m: _value_text(Engine._resolve(m.group(1), st)), text)


def watch_of(gateway: services.ServiceGateway | None) -> services.ToolWatch | None:
    return gateway.watch if gateway is not None else None


def _next_target(spec: ProcessSpec, step: Step) -> str | None:
    edges = spec.outgoing(step.id, "next")
    return edges[0].target if edges else None


def _object_elements(step: Step) -> list[FormField]:
    return [f for f in step.form.all_fields() if f.type == "object" and f.object_id]


def _start_constants(spec: ProcessSpec) -> dict[str, Any]:
    """Stałe dane wpisane w bloczku startowym: wartości domyślne parametrów, których start nie podał."""
    return {
        k: v for k, v in spec.trigger.params.items() if not (isinstance(v, dict) and "event" in v)
    }


async def _param_files(
    s: AsyncSession, actor: Principal, owner_id: str, spec: ProcessSpec, params: dict[str, Any]
) -> list[dict[str, Any]]:
    """Parametry „Plik”: tylko plik, który osoba może czytać, albo stały plik wpisany w procesie przez
    właściciela. Uzupełnia opis w ``params`` i zwraca pliki, które agenci dostaną w ``attachments/``."""
    constants = {files.file_id(v) for v in _start_constants(spec).values()} - {None}
    out: list[dict[str, Any]] = []
    for f in spec.inputs.input_fields():
        if f.type != "file" or not params.get(f.key):
            continue
        stored = await s.get(files.StoredFile, str(params[f.key]["id"]))
        allowed = stored is not None and (
            (stored.id in constants and stored.created_by == owner_id)
            or await files.can_read(s, actor, stored)
        )
        if stored is None or not allowed:
            message = f"{f.label}: wskazany plik nie istnieje."
            raise DomainError(
                "engine.bad_inputs",
                message,
                issues=[Issue("forms.invalid", message, f"values.{f.key}")],
                status_code=422,
            )
        params[f.key] = files.ref(stored)
        out.append(params[f.key])
    return out


def _new_records(
    inputs: Form, values: dict[str, Any]
) -> tuple[dict[str, Any], dict[str, tuple[FormField, dict[str, Any]]]]:
    """Parametry „rekord” z polami zamiast id: ``(wartości z zaślepką, klucz → (pole, dane nowego rekordu))``."""
    given = dict(values)
    fresh: dict[str, tuple[FormField, dict[str, Any]]] = {}
    for f in inputs.input_fields():
        if f.type != "record":
            continue
        raw = given.get(f.key)
        if isinstance(raw, str) and raw.lstrip().startswith("{"):
            with contextlib.suppress(ValueError):
                raw = json.loads(raw)
        if not isinstance(raw, dict):
            continue
        data = {k: v for k, v in raw.items() if v not in (None, "", [])}
        if data:
            fresh[f.key] = (f, data)
            given[f.key] = "new"
        else:
            given.pop(f.key)
    return given, fresh


def _coerce_record(fields: list[dict[str, Any]], data: dict[str, Any]) -> dict[str, Any]:
    """Źródła z procesu dają teksty: pola tak/nie i wielokrotnego wyboru dostają właściwy typ."""
    types = {f["key"]: f["type"] for f in fields}
    out = dict(data)
    for key, value in data.items():
        if not isinstance(value, str):
            continue
        if types.get(key) == "boolean":
            word = value.strip().lower()
            if word in ("true", "tak", "1", "false", "nie", "0"):
                out[key] = word in ("true", "tak", "1")
        elif types.get(key) == "multi":
            out[key] = [x.strip() for x in value.split(",") if x.strip()]
    return out


def _describe_column(column: dict[str, Any]) -> str:
    options = ", ".join(str(o.get("key")) for o in column.get("options") or [])
    return (
        f"{column['key']} ({column['label']}, typ {column['type']}"
        f"{', wymagane' if column.get('required') else ''}{', jedna z: ' + options if options else ''})"
    )


class Engine(Parallel, Checkpoints, Rewind, Locking, Holding, Twin):
    def __init__(
        self,
        sessionmaker: async_sessionmaker[AsyncSession],
        runs: RunManager,
        gateway: services.ServiceGateway | None = None,
    ) -> None:
        self.sessionmaker = sessionmaker
        self.runs = runs
        #: wywołania usług z kroku „Wywołaj usługę” (bez agenta); bez bramy krok kończy się błędem
        self.gateway = gateway
        self._tasks: dict[str, asyncio.Task[None]] = {}
        self._gate = asyncio.Semaphore(MAX_DRIVING)
        self._woken_gate = asyncio.Semaphore(MAX_WOKEN_DRIVING)
        #: wszystkie żyjące zadania przebiegów, także te, które jeszcze powiadamiają przebieg nadrzędny
        self._driving: set[asyncio.Task[None]] = set()
        #: limit równoległych agentów gałęzi, po przebiegu głównym
        self._slots: dict[str, asyncio.Semaphore] = {}
        self._again: set[str] = set()
        #: zamki punktów kontrolnych, po jednym na przebieg główny
        self._checkpoint_locks: dict[str, asyncio.Lock] = {}
        self._world_drives: dict[str, int] = {}
        self._background: set[asyncio.Task[None]] = set()
        #: haki awarii (asystent napraw): ``await hook(s, run, message)``; zwrócone ``True`` = sprawa przejęła
        #: błąd (jest zadanie dla człowieka), więc zwykła obsługa błędów (proces z Ustawień) nie rusza
        self.failure_hooks: list[Callable[[AsyncSession, ProcessRun, str], Awaitable[bool]]] = []

        #: haki udanego kroku agenta (kompilator): ``hook(s, run, step_id, state, agent_run_id, tokens)`` przed
        #: zatwierdzeniem. Synchroniczne i bez zapytań, więc nie mogą zatrzymać ani popsuć kroku
        self.task_hooks: list[
            Callable[[AsyncSession, ProcessRun, str, dict[str, Any], str, int], None]
        ] = []

        #: program zamiast agenta (kompilator): ``f(run_id, step_id, agent_id)`` → ``(dane, tekst)`` albo ``None``.
        #: Nigdy nie rzuca. Pytany tylko przy świeżym wejściu do kroku
        self.step_program: (
            Callable[[str, str, str], Awaitable[tuple[dict[str, Any], str] | None]] | None
        ) = None

    #: ile razy (co 0,5 s) czekać, aż poprzedni właściciel odda przebieg, zanim uznamy, że prowadzi go inny węzeł
    claim_attempts = 8

    # ---------------------------------------------------------------- API publiczne

    async def start(
        self,
        s: AsyncSession,
        actor: Principal,
        process_id: str,
        input_text: str = "",
        summary: str = "",
        values: dict[str, Any] | None = None,
        source: dict[str, Any] | None = None,
        waive: frozenset[str] = frozenset(),
        records: list[tuple[str, str]] | None = None,
        files: list[dict[str, Any]] | None = None,
        stop_at: str | None = None,
        delegated: bool = False,
    ) -> ProcessRun:
        """``delegated``: rekordy wejściowe pokazał i sprawdził wywołujący (element strony), więc startujący nie
        potrzebuje własnego dostępu do ich obiektów.
        ``stop_at``: krok, przed którym przebieg się zatrzyma (status ``paused``).
        ``records``: rekordy ``(object_id, record_id)`` dołączone do danych wejściowych.
        ``files``: opisy plików z magazynu (A25), które agent dostanie w ``attachments/`` swojego katalogu roboczego.
        ``source`` — skąd start: ``{"kind": manual|chat|event|schedule|web_form, "label": …}`` (audyt i widok przebiegu),
        opcjonalnie ``origin`` z etykietą pochodzenia danych (``app.core.taint.Mark.to_dict``)."""
        if records:
            viewer = await objects.access.principal(s, actor.user_id)
            for object_id, _ in records:
                await objects.access.ensure_user_view(s, actor.user_id, object_id)
            attached = [
                await objects.records.context_text(
                    s, o, r, lambda target: objects.access.visible_to(viewer, target)
                )
                for o, r in records
            ]
            input_text = "\n\n".join([input_text.strip(), *attached]).strip()
        run = await self._create(
            s,
            actor,
            process_id,
            input_text,
            summary,
            values=values,
            source=source,
            waive=waive,
            delegated=delegated,
        )
        if stop := check_stop_at(ProcessSpec.model_validate(run.spec), stop_at):
            run.state = {**run.state, "stop_at": stop}
        for object_id, record_id in records or []:
            await links.link(s, run.id, object_id, record_id, "attached")
        if files:
            run.state = {**run.state, "files": [*run.state.get("files", []), *files]}
        if records or files:
            read = await objects.records.origin(s, [r for _, r in records or []])
            run.state = provenance.widen_input(
                run.state, join(read, provenance.of_files(files or []))
            )
        await s.commit()
        self._launch(run)
        return run

    def _launch(self, run: ProcessRun) -> None:
        if not run.summary and run.input and run.world_id is None:
            task = asyncio.create_task(self._summarize(run.id, run.input, run.owner_id))
            self._background.add(task)
            task.add_done_callback(self._background.discard)
        self.spawn(run.id)

    async def _create(
        self,
        s: AsyncSession,
        actor: Principal,
        process_id: str,
        input_text: str = "",
        summary: str = "",
        parent: dict[str, Any] | None = None,
        values: dict[str, Any] | None = None,
        source: dict[str, Any] | None = None,
        waive: frozenset[str] = frozenset(),
        delegated: bool = False,
    ) -> ProcessRun:
        """Zapisuje przebieg (bez commitu i bez startu pracy). ``parent`` — przebieg nadrzędny podprocesu."""
        if (size := len(input_text)) > MAX_STORED_INPUT:
            raise structured.too_big("Dane wejściowe procesu", size, MAX_STORED_INPUT)
        process = await processes.get_for(s, actor, process_id)  # cudzy prywatny proces = 404
        spec = await processes.published_spec(
            s, process
        )  # tylko opublikowana wersja, szkic nie startuje
        if spec.trigger.kind == "process" and (source or {}).get("kind") not in (
            "subprocess",
            "error",
        ):
            raise DomainError(
                "engine.process_only",
                f"Proces „{spec.name}” uruchamia tylko inny proces (krok „Uruchom proces”).",
                status_code=409,
            )
        # ``waive``: uwagi, które człowiek świadomie pominął (asystent napraw startuje z zatwierdzonymi wartościami)
        found = [i for i in await processes.issues(s, spec, process.id) if i.code not in waive]
        if found:
            raise DomainError(
                "engine.not_ready",
                "Proces ma uwagi do poprawy — popraw je w edytorze i uruchom ponownie.",
                issues=found,
                status_code=409,
            )
        await self._check_objects(
            s, process.owner_id, None if delegated else actor.user_id, spec, values
        )
        params: dict[str, Any] = {}
        given_mark = provenance.of_source(source)
        attached_files: list[dict[str, Any]] = []
        if not spec.inputs.empty:
            # rekord podany polami: najpierw sprawdź pozostałe parametry, dopiero potem załóż rekord
            # stałe startu ze zdarzenia dokłada samo zdarzenie, ręczny start takiego procesu ich nie dostaje
            defaults = {} if spec.trigger.kind == "event" else _start_constants(spec)
            given, fresh = _new_records(spec.inputs, {**defaults, **(values or {})})
            params, bad = validate_values(spec.inputs, given)
            if bad:
                raise DomainError("engine.bad_inputs", bad[0].message, issues=bad, status_code=422)
            if fresh:
                if (source or {}).get("kind", "manual") in ("manual", "chat"):
                    actor.require(Permission.RECORD_MANAGE)
                for key, (field, data) in fresh.items():
                    params[key] = await self._create_input_record(s, actor, field, data, given_mark)
            attached_files = await _param_files(s, actor, process.owner_id, spec, params)
            # parametry trafiają do agentów jako informacja o zadaniu (przed daną wejściową od człowieka)
            block = f"{_PARAMS_HEAD}\n" + await self._params_text(s, spec.inputs, params)
            input_text = f"{block}\n\n{input_text}".strip()
        start_source = _clean_source(source)
        read_records = [
            str(params[f.key])
            for f in spec.inputs.input_fields()
            if f.type == "record" and params.get(f.key)
        ]
        read = await objects.records.origin(s, read_records) if read_records else None
        run = ProcessRun(
            owner_id=actor.user_id,
            process_id=process.id,
            process_version=process.published_version,
            name=spec.name,
            spec=spec.model_dump(),
            current_step=spec.start,
            input=input_text.strip(),
            summary=summary.strip()[:MAX_SUMMARY],
            state={
                **_fresh_state(),
                "params": params,
                "source": start_source,
                provenance.KEY: provenance.begin(
                    source, join(read, provenance.of_files(attached_files))
                ),
            },
            world_id=world.current_id(),
        )
        if run.world_id and not run.summary:  # bez streszczenia od AI
            run.summary = _first_line(run.input)
        payload = (source or {}).get("payload")
        if isinstance(
            payload, dict
        ):  # pełny JSON zdarzenia: źródła ``input:a.b.c`` czytają go po ścieżce
            run.state = {**run.state, "event": payload}
        if parent:
            run.state = {**run.state, "parent": parent, "lineage": parent["lineage"]}
        if attached_files:
            run.state = {**run.state, "files": attached_files}
        s.add(run)
        await s.flush()
        run.state = {**run.state, "run_id": run.id, "process_id": process.id}
        for f in spec.inputs.input_fields():
            if f.type == "record" and params.get(f.key):
                await links.link(s, run.id, f.object_id, str(params[f.key]), "input")
        audit.record(
            s,
            action="process.run",
            actor_type=audit.ActorType.USER,
            actor_id=actor.user_id,
            target_type="process",
            target_id=process.id,
            data={"run": run.id, "version": process.published_version, "source": start_source},
        )
        return run

    @staticmethod
    async def _check_objects(
        s: AsyncSession,
        owner_id: str,
        starter_id: str | None,
        spec: ProcessSpec,
        values: dict[str, Any] | None,
    ) -> None:
        """Proces działa na obiektach prawami właściciela. Kto podaje rekord przy starcie, też musi widzieć jego
        obiekt, inaczej wyciągnąłby treść rekordu przez dane wejściowe."""
        owner = await objects.access.principal(s, owner_id)
        if await objects.access.private_refs(s, owner, spec.model_dump()):
            raise DomainError(
                "engine.private",
                "Proces korzysta z obiektu prywatnego dla innej osoby. Poproś o udostępnienie obiektu "
                "właścicielowi procesu.",
                status_code=409,
            )
        given = [
            f.object_id
            for f in spec.inputs.input_fields()
            if f.type == "record" and starter_id and (values or {}).get(f.key)
        ]
        for object_id in given:
            await objects.access.ensure_user_view(s, starter_id, object_id)

    @staticmethod
    async def _create_input_record(
        s: AsyncSession, actor: Principal, field: FormField, data: dict[str, Any], mark: Mark
    ) -> str:
        """Nowy rekord z pól podanych zamiast istniejącego rekordu. Błędy pól wracają pod parametrem."""
        try:
            obj = await objects.get_live(s, field.object_id)
            record = await objects.records.create_record(
                s, obj, _coerce_record(obj.fields, data), created_by=actor.user_id
            )
            await objects.records.mark_origin(s, record, mark.label)
        except DomainError as exc:
            issues = [
                Issue(
                    i.code, i.message, f"values.{field.key}.{(i.path or '').removeprefix('data.')}"
                )
                for i in exc.issues
            ]
            detail = "; ".join(i.message for i in exc.issues) or exc.message
            raise DomainError(
                "engine.bad_inputs", f"{field.label}: {detail}", issues=issues, status_code=422
            ) from None
        return record.id

    @staticmethod
    async def _params_text(s: AsyncSession, inputs: Form, params: dict[str, Any]) -> str:
        """Parametry dla agentów: parametr „rekord” to treść rekordu zamiast samego identyfikatora."""
        shown = dict(params)
        for f in inputs.input_fields():
            if f.type != "record" or not params.get(f.key):
                continue
            try:
                shown[f.key] = await objects.records.context_text(s, f.object_id, params[f.key])
            except NotFound:
                message = f"{f.label}: wskazany rekord nie istnieje."
                raise DomainError(
                    "engine.bad_inputs",
                    message,
                    issues=[Issue("forms.invalid", message, f"values.{f.key}")],
                    status_code=422,
                ) from None
        return summarize(inputs, shown)

    async def _spawn_digest(
        self,
        result_id: str,
        process_name: str,
        step: Step,
        values: dict[str, Any],
        status: str,
        subject: dict[str, str] | None,
        owner_id: str,
    ) -> None:
        """Wynik zadania dostaje od AI tytuł, opis i najważniejsze informacje (w tle, po zapisie wyniku)."""
        world.forbid("engine.digest", "Bliźniak nie opisuje wyników.")
        async with self.sessionmaker() as s:
            if not await settings.get_value(s, settings.RESULTS_AI_DIGEST):
                return
        data = summarize(step.form, values)[:8000]
        if not data.strip():
            return
        about = f"Proces: {process_name}\nKrok: {step.title}\n"
        if status:
            about += f"Status: {status}\n"
        if subject and subject.get("value"):
            about += f"Rekord: {subject.get('object', '')} {subject['value']}\n"
        task = asyncio.create_task(
            self._digest(result_id, about + "\nDane wyniku:\n" + data, owner_id)
        )
        self._background.add(task)
        task.add_done_callback(self._background.discard)

    async def _digest(self, result_id: str, material: str, owner_id: str) -> None:
        prompt = (
            "Przygotuj opis wyniku zadania na listę wyników, tak żeby po jednym spojrzeniu było wiadomo, czego "
            "dotyczy. Odpowiedz samym obiektem JSON z kluczami: "
            '"title" (konkretny tytuł po polsku do 80 znaków, rozróżniający ten wynik od innych z tego samego '
            'procesu, np. z nazwą klienta, numerem albo tematem), "description" (jedno lub dwa zdania, do 200 '
            'znaków, co to jest i co z tego wynika), "highlights" (do 4 najważniejszych informacji jako lista '
            'obiektów {"label": krótka nazwa, "value": wartość}, np. kwota, termin, decyzja, numer). '
            "Używaj tylko danych poniżej, nie zmyślaj. Bez myślników „—” i bez średników.\n\n"
            + material
        )
        try:
            answer = await self.runs.complete(
                prompt, timeout=90.0, purpose="process", owner_id=owner_id
            )
        except LimitExceeded as exc:  # opis to dodatek: wynik zostaje na liście bez niego
            log.info("Wynik %s bez opisu AI: %s", result_id, exc.message)
            return
        built = _json_object(answer or "")
        if not isinstance(built, dict) or not str(built.get("title", "")).strip():
            return
        raw = built.get("highlights")
        highlights = [
            {"label": str(h.get("label", "")), "value": str(h.get("value", ""))}
            for h in (raw if isinstance(raw, list) else [])
            if isinstance(h, dict)
        ]
        try:
            async with self.sessionmaker() as s:
                await human.set_digest(
                    s,
                    result_id,
                    headline=str(built["title"]),
                    summary=str(built.get("description", "")),
                    highlights=highlights,
                )
                await s.commit()
        except Exception:
            log.warning("Nie zapisano opisu wyniku %s", result_id, exc_info=True)

    async def _summarize(self, run_id: str, input_text: str, owner_id: str) -> None:
        """Podsumowanie nie podane przez człowieka: AI streszcza dane wejściowe (przy porażce i po
        przekroczeniu limitu tokenów ich początek)."""
        text = ""
        with contextlib.suppress(LimitExceeded):
            text = await self.runs.complete(
                "Napisz po polsku jedno krótkie zdanie (do 120 znaków) streszczające poniższe zadanie. "
                "Odpowiedz samym zdaniem, bez cudzysłowów i wstępu.\n\n" + input_text[:8000],
                timeout=60.0,
                purpose="process",
                context_ref=run_id,
                owner_id=owner_id,
            )
        text = " ".join((text or _first_line(input_text)).split())[:MAX_SUMMARY]
        try:
            async with self.sessionmaker() as s:
                run = await s.get(ProcessRun, run_id)
                if run is not None and not run.summary:
                    run.summary = text
                    await s.commit()
        except Exception:
            log.warning("Nie zapisano podsumowania przebiegu %s", run_id, exc_info=True)

    async def cancel(self, s: AsyncSession, actor: Principal, run_id: str) -> ProcessRun:
        run = await self.get(s, run_id)
        if run.status not in OPEN_STATUSES:
            raise Conflict("engine.not_active", "Ten przebieg już się zakończył.")
        pending = run.state.get("pending") or {}
        agent_run, child = pending.get("agent_run"), pending.get("child")
        await self._finish(s, run, "cancelled", MESSAGES["cancelled"], actor_id=actor.user_id)
        await s.commit()
        await self._cancel_below(run_id, MESSAGES["cancelled"])
        if child:  # anulowanie nadrzędnego anuluje aktywny podproces
            child_run = await s.get(ProcessRun, child)
            if child_run is not None and child_run.status in OPEN_STATUSES:
                await self.cancel(s, actor, child)
        await self._notify_parent(run_id)
        if agent_run:
            try:
                await self.runs.cancel(agent_run)
            except DomainError:
                pass  # agent zdążył skończyć
        return run

    async def delete_runs(self, s: AsyncSession, actor: Principal, run_ids: list[str]) -> list[str]:
        """Usuwa zakończone przebiegi (razem z krokami i zadaniami człowieka). Trwający przebieg = 409 i nic
        nie jest usuwane."""
        runs = [await self.get(s, rid) for rid in dict.fromkeys(run_ids)]
        busy = [r for r in runs if r.status in OPEN_STATUSES]
        if busy:
            raise Conflict(
                "engine.run_active",
                "Przebieg jeszcze trwa — zatrzymaj go, zanim go usuniesz.",
            )
        for run in [*await self._descendants(s, [r.id for r in runs]), *runs]:
            await human.cancel_for_run(s, run.id)
            await s.execute(delete(human.HumanTask).where(human.HumanTask.run_id == run.id))
            await s.execute(delete(StepRun).where(StepRun.run_id == run.id))
            await excerpts.drop(s, run.id)
            audit.record(
                s,
                action="process.run_delete",
                actor_type=audit.ActorType.USER,
                actor_id=actor.user_id,
                target_type="process",
                target_id=run.process_id or run.id,
                data={"run": run.id, "owner": run.owner_id, "name": run.name},
            )
            await s.delete(run)
        await s.commit()
        return [r.id for r in runs]

    @staticmethod
    async def _descendants(s: AsyncSession, ids: list[str]) -> list[ProcessRun]:
        """Przebiegi gałęzi (także zagnieżdżonych), najgłębsze pierwsze."""
        found: list[ProcessRun] = []
        while ids:
            rows = list(
                await s.scalars(select(ProcessRun).where(ProcessRun.parent_run_id.in_(ids)))
            )
            found = [*rows, *found]
            ids = [r.id for r in rows]
        return found

    async def get(self, s: AsyncSession, run_id: str) -> ProcessRun:
        run = await s.get(ProcessRun, run_id)
        if run is None:
            raise DomainError("not_found", "Nie znaleziono: przebieg procesu.", status_code=404)
        return run

    def run_access(self, viewer: Principal) -> Select[str]:
        """Przebiegi, do których oglądający ma dostęp: własne albo procesu, który może oglądać (A16, lista zadań).
        Zapytanie, nie lista: widoczność zadań liczy baza przed stronicowaniem."""
        owner = ProcessRun.owner_id == viewer.user_id
        visible = access.visible_clause(Process, viewer)
        allowed = Process.id.is_not(None) if visible is None else visible
        return (
            select(ProcessRun.id)
            .outerjoin(Process, Process.id == ProcessRun.process_id)
            .where(or_(owner, allowed))
        )

    def run_name_column(self) -> ColumnElement[str]:
        """Nazwa przebiegu zadania jako podzapytanie (A16: szukanie i filtr listy zadań)."""
        return (
            select(ProcessRun.name)
            .where(ProcessRun.id == human.HumanTask.run_id)
            .correlate(human.HumanTask)
            .scalar_subquery()
        )

    async def run_names(self, s: AsyncSession, run_ids: list[str]) -> dict[str, str]:
        rows = await s.execute(
            select(ProcessRun.id, ProcessRun.name).where(ProcessRun.id.in_(run_ids))
        )
        return {run_id: name for run_id, name in rows}

    async def run_loop_steps(self, s: AsyncSession, run_ids: list[str]) -> dict[str, set[str]]:
        """Kroki wewnątrz pętli w każdym z przebiegów, według migawki procesu (A16, lista zadań)."""
        rows = await s.execute(
            select(ProcessRun.id, ProcessRun.spec).where(ProcessRun.id.in_(run_ids))
        )
        out: dict[str, set[str]] = {}
        for run_id, raw in rows:
            spec = ProcessSpec.model_validate(raw)
            out[run_id] = {
                sid for x in spec.steps if x.kind == "loop" for sid in loop_body(spec, x.id)
            }
        return out

    async def wait(self, run_id: str) -> None:
        """Testy: poczekaj, aż przebieg przestanie pracować (skończy się albo zaczeka na człowieka/zegar)."""
        while (task := self._tasks.get(run_id)) is not None and not task.done():
            await task

    def active_count(self) -> int:
        """Ile przebiegów prowadzi ten węzeł (zadania w tle)."""
        return sum(1 for t in self._tasks.values() if not t.done())

    def spawn(self, run_id: str, *, woken: bool = False) -> None:
        """``woken``: przebieg budzony hurtem (zegar, przejęcie), czeka w węższej kolejce."""
        task = self._tasks.get(run_id)
        if task is not None and not task.done():
            self._again.add(run_id)  # wznowienie w trakcie pracy — pętla obejdzie się jeszcze raz
            return
        gates = (self._woken_gate, self._gate) if woken else (self._gate,)
        task = self._tasks[run_id] = asyncio.create_task(self._drive(run_id, Seat(gates)))
        self._driving.add(task)
        task.add_done_callback(self._driving.discard)

    async def on_task_done(self, task: human.HumanTask) -> None:
        """Nasłuchiwacz A16: odpowiedź człowieka budzi przebieg, który na nią czekał."""
        async with self.sessionmaker() as s:
            run = await s.get(ProcessRun, task.run_id)
            if run is None or run.status != "waiting_human":
                return
            st = copy.deepcopy(run.state)
            pending = st.get("pending") or {}
            split = pending.get("tasks")
            if split:
                # osobne zadania dla kilku osób: krok idzie dalej, gdy wszystkie są zamknięte
                if task.id not in split:
                    return
                rows = list(
                    await s.scalars(select(human.HumanTask).where(human.HumanTask.id.in_(split)))
                )
                if any(r.status == "open" for r in rows):
                    return
                order = {tid: i for i, tid in enumerate(split)}
                answers = [
                    {
                        **(r.response or {}),
                        "by": ((r.assignees or {}).get("user_ids") or [""])[0],
                        "status": r.status,
                    }
                    for r in sorted(rows, key=lambda r: order.get(r.id, 0))
                ]
                done = [a for a in answers if a["status"] == "done"]
                pending["response"] = {
                    "values": (done[-1].get("values") if done else None) or {},
                    "answers": answers,
                }
            elif pending.get("task") != task.id:
                return
            else:
                pending["response"] = task.response
            st["pending"] = pending
            run.state, run.status = st, "running"
            await s.commit()
        self.spawn(task.run_id)

    async def tick(self) -> int:
        """Budzi przebiegi, którym minął czas oczekiwania. Każdy przebieg zajmuje się warunkowym UPDATE,
        więc dwa węzły nie obudzą tego samego dwa razy. Obudzony dostaje od razu dzierżawę tego węzła (czeka
        w kolejce), więc po śmierci węzła przejmie go inny."""
        async with self.sessionmaker() as s:
            ids = list(
                await s.scalars(
                    select(ProcessRun.id)
                    .where(
                        ProcessRun.status == "waiting_time",
                        ProcessRun.wake_at <= utcnow(),
                        ProcessRun.world_id.is_(None),  # próby budzi wirtualny zegar
                    )
                    .order_by(ProcessRun.wake_at)
                )
            )
        woken: list[str] = []
        for start in range(0, len(ids), WAKE_BATCH):
            async with self.sessionmaker() as s:
                taken = await s.scalars(
                    update(ProcessRun)
                    .where(
                        ProcessRun.id.in_(ids[start : start + WAKE_BATCH]),
                        ProcessRun.status == "waiting_time",
                    )
                    .values(status="running", owner_node=NODE_ID, lease_until=lease_until())
                    .returning(ProcessRun.id)
                    .execution_options(synchronize_session=False)
                )
                batch = set(taken)
                await s.commit()
            woken += [i for i in ids[start : start + WAKE_BATCH] if i in batch]
        for run_id in woken:
            self.spawn(run_id, woken=True)
        return len(woken)

    async def loop(self) -> None:
        while True:
            await asyncio.sleep(TICK_SECONDS)
            try:
                await self.tick()
            except Exception:
                log.exception("Cykl silnika zawiódł")
            try:
                await self._sweep_locks()
                await self._wake_lock_waiters()
            except Exception:
                log.exception("Sprzątanie blokad rekordów zawiodło")
            try:
                await self._wake_forks()
                await self._wake_checkpoints()
            except Exception:
                log.exception("Budzenie rozgałęzień zawiodło")
            try:
                await self.settle_worlds()
            except Exception:
                log.exception("Przesunięcie zegarów bliźniaka zawiodło")
            try:
                await self.recover(startup=False)
            except Exception:
                log.exception("Przejęcie porzuconych przebiegów zawiodło")

    async def lease_loop(self) -> None:
        """Działa na każdym węźle: odnawia dzierżawy przebiegów prowadzonych tutaj (ADR-005)."""
        while True:
            await asyncio.sleep(RENEW_SECONDS)
            try:
                mine = [i for i, task in self._tasks.items() if not task.done()]
                if mine:
                    async with self.sessionmaker() as s:
                        await s.execute(
                            update(ProcessRun)
                            .where(ProcessRun.id.in_(mine), ProcessRun.owner_node == NODE_ID)
                            .values(lease_until=lease_until())
                        )
                        await s.commit()
            except Exception:
                log.exception("Odnowienie dzierżaw przebiegów procesów zawiodło")

    async def _claim(self, run_id: str) -> bool:
        """Zajmuje przebieg dla tego węzła. ``False`` = prowadzi go inny żywy węzeł (albo przebiegu nie ma)."""
        for _attempt in range(self.claim_attempts):
            async with self.sessionmaker() as s:
                res = await s.execute(
                    update(ProcessRun)
                    .where(
                        ProcessRun.id == run_id,
                        or_(
                            ProcessRun.owner_node.is_(None),
                            ProcessRun.owner_node == NODE_ID,
                            ProcessRun.lease_until.is_(None),
                            ProcessRun.lease_until < utcnow(),
                        ),
                    )
                    .values(owner_node=NODE_ID, lease_until=lease_until())
                )
                await s.commit()
                if res.rowcount == 1:  # type: ignore[attr-defined]
                    return True
                if await s.get(ProcessRun, run_id) is None:
                    return False
            # poprzedni właściciel właśnie kończy swój obieg (oddaje przebieg), chwila cierpliwości
            await asyncio.sleep(0.5)
        return False

    async def _release(self, run_id: str) -> None:
        async with self.sessionmaker() as s:
            await s.execute(
                update(ProcessRun)
                .where(ProcessRun.id == run_id, ProcessRun.owner_node == NODE_ID)
                .values(owner_node=None, lease_until=None)
            )
            await s.commit()

    async def _resume_info(self, s: AsyncSession, run: ProcessRun) -> dict[str, Any]:
        """Gdzie agent skończył: sesja i katalog ostatniego uruchomienia bieżącego kroku (``resume`` — czy CLI
        zdążyło założyć sesję, więc można ją wznowić)."""
        rec = await s.scalar(
            select(StepRun)
            .where(
                StepRun.run_id == run.id,
                StepRun.step_id == run.current_step,
                StepRun.agent_run_id.is_not(None),
                StepRun.voided.is_(False),
            )
            .order_by(StepRun.seq.desc())
            .limit(1)
        )
        agent_run = await s.get(AgentRun, rec.agent_run_id) if rec and rec.agent_run_id else None
        if agent_run is None:
            return {}
        sessions = await s.scalar(
            select(func.count())
            .select_from(RunEvent)
            .where(RunEvent.run_id == agent_run.id, RunEvent.kind == "session")
        )
        return {
            "session": agent_run.session_id,
            "workdir": agent_run.workdir,
            "resume": bool(sessions),
        }

    async def resume_run(
        self,
        s: AsyncSession,
        actor: Principal,
        run_id: str,
        *,
        fixes: dict[str, Any] | None = None,
        note: str = "",
        via: str = "",
        respec: tuple[ProcessSpec, int] | None = None,
        from_step: str | None = None,
        stop_at: str | None = None,
    ) -> ProcessRun:
        """Wznawia przerwany albo nieudany przebieg od bieżącego kroku (agent dostaje swoją sesję, jeśli istnieje).

        ``fixes`` — poprawione dane wejściowe (ścieżka źródła ``input:`` → wartość): zastępują parametry i dane
        zdarzenia, więc wcześniejsze kroki nie są powtarzane, a krok z błędem dostaje dobre wartości. ``note`` —
        wskazówka dla agenta kroku. ``via`` — kto wznawia (``repair`` = asystent napraw, z limitem wznowień).
        ``from_step``: wznów od wybranego kroku (także po sukcesie i z punktu zatrzymania), ``stop_at``: zatrzymaj
        przed tym krokiem."""
        run = await self.get(s, run_id)
        spec = ProcessSpec.model_validate(run.spec)
        if run.status == "paused" and from_step is None:
            return await self.continue_run(s, actor, run_id, stop_at)
        allowed: tuple[str, ...] = ("failed", "cancelled")
        if from_step is not None:
            allowed = (*allowed, "succeeded", "paused")
        current = spec.step(run.current_step or "")
        if (
            run.status not in allowed
            or (from_step is None and current is None)
            or (run.state or {}).get("voided")
        ):
            raise Conflict("engine.not_resumable", "Tego przebiegu nie da się wznowić.")
        if run.parent_run_id and (run.state or {}).get("tx"):
            raise Conflict(
                "engine.branch_in_transaction",
                "Zapisy tej gałęzi zostały cofnięte razem z odcinkiem transakcji. Wznów przebieg nadrzędny "
                "od kroku „Rozdziel”.",
            )
        # nieudane rozgałęzienie rusza od nowa z nowymi gałęziami
        if from_step is None and current is not None and current.kind == "fork":
            from_step = current.id
        if (
            respec is not None
        ):  # przebieg jedzie dalej na nowej, poprawionej definicji (ten sam krok musi istnieć)
            if respec[0].step(run.current_step or "") is None:
                raise Conflict(
                    "engine.step_missing",
                    "Poprawiony proces nie ma już kroku, na którym przebieg stanął.",
                )
            run.spec, run.process_version = respec[0].model_dump(), respec[1]
            spec = respec[0]
        st = copy.deepcopy(run.state)
        if via == "repair":
            if int(st.get("repair_resumes", 0)) >= MAX_REPAIR_RESUMES:
                raise Conflict(
                    "engine.too_many_resumes",
                    "Ten przebieg był już wznawiany wiele razy po błędach. Sprawdź proces w edytorze.",
                )
            st["repair_resumes"] = int(st.get("repair_resumes", 0)) + 1
        stop = check_stop_at(spec, stop_at)
        st.pop("stop_at", None)
        if stop:
            st["stop_at"] = stop
        previous = run.current_step
        if from_step is not None:
            await self._rewind(s, run, spec, st, from_step)
            run.current_step = from_step
            st["pending"], st["error"] = None, None
            st.pop(checkpoints.DUE, None)
        if fixes:
            merged = dict(st.get("fixes") or {})
            merged.update({str(k): v for k, v in fixes.items()})
            st["fixes"] = merged
        step = spec.step(run.current_step or "")
        hint = (note or "").strip()
        if fixes and step is not None:
            lines = "\n".join(f"- {k}: {_value_text(v)}" for k, v in fixes.items())
            hint = f"{hint}\nPoprawione dane wejściowe:\n{lines}".strip()
        if hint and step is not None:
            st.setdefault("notes", {})[step.id] = hint[:4000]
        # agent kontynuuje swoją sesję tylko wtedy, gdy wznawiamy krok, na którym przebieg stanął
        if from_step is None or (from_step == previous and run.status != "succeeded"):
            st["resume"] = await self._resume_info(s, run)
        else:
            st.pop("resume", None)
        st["repair"] = None
        run.state, run.status, run.error, run.finished_at = st, "running", None, None
        restart = await self._reopen_parent(s, run) if run.parent_run_id else []
        audit.record(
            s,
            action="process.resume",
            actor_type=audit.ActorType.USER,
            actor_id=actor.user_id,
            target_type="process",
            target_id=run.process_id or run.id,
            data={
                "run": run.id,
                "step": run.current_step,
                "via": via or "manual",
                "fixes": sorted((fixes or {}).keys()),
                "from_step": from_step,
                "stop_at": stop,
            },
        )
        await s.commit()
        for sibling in restart:
            self.spawn(sibling)
        self.spawn(run.id)
        return run

    async def discard_run(
        self, s: AsyncSession, actor: Principal, run_id: str, reason: str = ""
    ) -> ProcessRun:
        """Odrzucenie nieudanego przebiegu po błędzie: kończy się jako anulowany z powodem (bez wznawiania)."""
        run = await self.get(s, run_id)
        if run.status != "failed":
            raise Conflict(
                "engine.not_discardable", "Odrzucić można tylko przebieg zakończony błędem."
            )
        run.status, run.finished_at = "cancelled", utcnow()
        run.error = (reason.strip() or MESSAGES["discarded"])[:1000]
        st = copy.deepcopy(run.state)
        st["repair"] = None
        run.state = st
        audit.record(
            s,
            action="process.discard",
            actor_type=audit.ActorType.USER,
            actor_id=actor.user_id,
            target_type="process",
            target_id=run.process_id or run.id,
            outcome="success",
            data={"run": run.id, "step": run.current_step},
        )
        await s.commit()
        return run

    async def retry_run(self, s: AsyncSession, actor: Principal, run_id: str) -> ProcessRun:
        """Ponowienie: nowy przebieg tego samego procesu (bieżąca opublikowana wersja) z tym samym zdarzeniem i wejściem."""
        old = await self.get(s, run_id)
        if old.process_id is None:
            raise Conflict("engine.not_retryable", "Tego przebiegu nie da się ponowić.")
        event = (old.state or {}).get("event")
        label = f"Ponowienie przebiegu {old.id[:8]}"
        return await self.start(
            s,
            actor,
            old.process_id,
            old.input,
            old.summary,
            dict((old.state or {}).get("params") or {}),
            {
                "kind": "event" if event is not None else "manual",
                "label": label,
                "payload": event,
                "origin": provenance.of_input(old.state or {}).to_dict(),
            },
        )

    async def recover(self, *, startup: bool = True) -> int:
        """Przebiegi „w toku” bez żywego prowadzącego wznawiają się same od bieżącego kroku (z sesją agenta,
        jeśli istnieje). Po ``MAX_AUTO_RESUMES`` próbach bez postępu kończą się błędem.

        Porzucony = dzierżawa wygasła (węzeł zginął). Przy starcie węzła także przebiegi bez dzierżawy (sprzed
        wielowęzłowości). Przebieg zajmuje warunkowy UPDATE, więc przy wielu węzłach wznawia go tylko jeden."""
        resumed: list[str] = []
        async with self.sessionmaker() as s:
            now = utcnow()
            abandoned = ProcessRun.lease_until < now
            if startup:
                abandoned = or_(abandoned, ProcessRun.lease_until.is_(None))
            rows = list(
                await s.scalars(
                    select(ProcessRun).where(
                        ProcessRun.status == "running",
                        abandoned,
                        ProcessRun.id.not_in(
                            [i for i, task in self._tasks.items() if not task.done()]
                        ),
                    )
                )
            )
            for run in rows:
                claim = await s.execute(
                    update(ProcessRun)
                    .where(ProcessRun.id == run.id, ProcessRun.status == "running", abandoned)
                    .values(owner_node=NODE_ID, lease_until=lease_until(now))
                )
                if claim.rowcount != 1:  # type: ignore[attr-defined]
                    continue  # przejął go inny węzeł
                n = int(run.state.get("restarts", 0))
                if n >= MAX_AUTO_RESUMES:
                    await s.refresh(run)
                    await self._finish(s, run, "failed", MESSAGES["restart"])
                    continue
                await s.refresh(run)
                st = copy.deepcopy(run.state)
                st["restarts"] = n + 1
                st["resume"] = await self._resume_info(s, run)
                run.state = st
                for rec in await s.scalars(
                    select(StepRun).where(StepRun.run_id == run.id, StepRun.status == "running")
                ):
                    self._end_rec(rec, "failed", note=MESSAGES["restart"])
                resumed.append(run.id)
            await s.commit()
        for run_id in resumed:
            self.spawn(run_id, woken=True)
        return len(rows)

    async def shutdown(self) -> None:
        tasks = list(self._driving)
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)

    # ---------------------------------------------------------------- pętla

    async def _drive(self, run_id: str, seat: Seat) -> None:
        async with seat:
            # zadanie dziedziczy kontekst wołającego, a o świecie przebiegu rozstrzyga baza
            with world.entered(None):
                world_id = await self._world_of(run_id)
                if world_id is None:
                    await self._drive_run(run_id)
                else:
                    await self._drive_in_world(run_id, world_id)

    async def _drive_run(self, run_id: str) -> None:
        if not await self._claim(run_id):
            self._tasks.pop(run_id, None)
            return  # prowadzi go inny węzeł
        try:
            while True:
                while await self._advance(run_id):
                    pass
                if run_id in self._again:
                    self._again.discard(run_id)
                    continue
                break
        except Exception as exc:
            log.exception("Przebieg %s zakończył się błędem", run_id)
            async with self.sessionmaker() as s:
                run = await s.get(ProcessRun, run_id)
                if run is not None and run.status in OPEN_STATUSES:
                    message = exc.message if isinstance(exc, DomainError) else MESSAGES["internal"]
                    await self._finish(s, run, "failed", message)
                    await s.commit()
        finally:
            self._tasks.pop(run_id, None)
            await self._release(run_id)
        await self._reap(run_id)
        await self._poke_checkpoints(run_id)
        await self._notify_parent(run_id)
        await self._wake_lock_waiters()

    async def _advance(self, run_id: str) -> bool:
        """Jeden ruch przebiegu; ``True`` = idź dalej, ``False`` = przebieg czeka albo się skończył."""
        async with self.sessionmaker() as s:
            run = await s.get(ProcessRun, run_id)
            if run is None or run.status != "running":
                return False
            spec = ProcessSpec.model_validate(run.spec)
            step = spec.step(run.current_step or "")
            if step is None:
                await self._finish(s, run, "failed", MESSAGES["no_step"])
                await s.commit()
                return False
            state = run.state or {}
            asked = state.get("pending") or {}
            idle_run = not asked and not state.get("lock_wait") and run.world_id is None
            # koniec gałęzi na „Połącz” nie jest zatrzymaniem (robi to przebieg nadrzędny)
            own_end = run.parent_run_id is not None and state.get("join") == step.id
            idle = not state.get("pending") and not state.get("lock_wait")
            if state.get("stop_at") == step.id and idle and not own_end:
                run.status, run.wake_at = "paused", None
                await s.commit()
                return False
        if asked.get("phase") == DELETE_PHASE and not asked.get("own") and "response" in asked:
            return await self._delete_answered(run_id)
        watch = watch_of(self.gateway)
        if idle_run and watch is not None:
            try:
                holds = await watch.delete_waiting(run_id)
            except Exception:
                # prośby zostają w bazie jako czekające: nic nie jest usuwane, pytanie padnie przy następnym kroku
                log.warning(
                    "Prośby o usunięcie przebiegu %s: nie sprawdzone", run_id, exc_info=True
                )
                holds = []
            if holds:
                return await self._ask_delete(run_id, step, holds, {})
        if (here := world.current()) is not None:
            return await self._advance_in_world(run_id, spec, step, here)
        try:
            return await self._dispatch(run_id, spec, step)
        except objects.locks.RecordLocked as locked:
            return await self._lock_wait(run_id, step, locked)

    async def _dispatch(self, run_id: str, spec: ProcessSpec, step: Step) -> bool:
        kind = step.kind
        if spec.checkpoints and await self._checkpoint_due(run_id):
            return await self._at_checkpoint(run_id)
        if kind == "fork":
            return await self._at_fork(run_id, step)
        if kind == "join":
            return await self._at_join(run_id, step)
        if kind == "end":
            return await self._at_end(run_id, step)
        if kind == "wait":
            return await self._at_wait(run_id, step)
        if kind == "manual":
            return await self._at_manual(run_id, step)
        if kind == "review":
            return await self._at_review(run_id, step)
        if kind == "gate":
            if any(e.when for e in spec.outgoing(step.id, "next")):
                return await self._at_data_gate(run_id, step)
            return await self._at_gate(run_id, step)
        if kind == "subprocess":
            return await self._at_subprocess(run_id, step)
        if kind in ("object_save", "object_read"):
            return await self._at_object(run_id, step)
        if kind == "service_call":
            return await self._at_service_call(run_id, step)
        if kind == "script":
            return await self._at_script(run_id, step)
        if kind == "publish":
            return await self._at_publish(run_id, step)
        if kind == "loop":
            return await self._at_loop(run_id, step)
        if kind == "loop_end":
            return await self._at_loop_end(run_id, step)
        return await self._at_task(run_id, step)

    async def _checkpoint_due(self, run_id: str) -> bool:
        """Czy przebieg stoi przed linią punktu kontrolnego (przed wykonaniem bieżącego kroku)."""
        async with self.sessionmaker() as s:
            run = await s.get(ProcessRun, run_id)
            return run is not None and bool((run.state or {}).get(checkpoints.DUE))

    async def _task_people(
        self, s: AsyncSession, point: processes.Checkpoint, st: dict[str, Any]
    ) -> dict[str, Any]:
        """Kto rozstrzyga poprawki punktu kontrolnego (jak w zadaniu manualnym)."""
        step = checkpoints.pseudo_step(point)
        return (await _task_assignees(s, step, st, split=False))[0]

    # ---------------------------------------------------------------- pomocnicze

    async def _load(
        self, s: AsyncSession, run_id: str
    ) -> tuple[ProcessRun, ProcessSpec, dict[str, Any]]:
        run = await self.get(s, run_id)
        return run, ProcessSpec.model_validate(run.spec), copy.deepcopy(run.state)

    async def _record(self, s: AsyncSession, run: ProcessRun, step: Step) -> StepRun:
        count = await s.scalar(
            select(func.count()).select_from(StepRun).where(StepRun.run_id == run.id)
        )
        rec = StepRun(
            run_id=run.id, seq=(count or 0) + 1, step_id=step.id, title=step.title, kind=step.kind
        )
        s.add(rec)
        await s.flush()
        return rec

    @staticmethod
    async def _still_open(s: AsyncSession, run: ProcessRun, rec: StepRun) -> bool:
        """Czy przebieg nadal trwa po pytaniu do AI (w tym czasie ktoś mógł go anulować)."""
        await s.refresh(run)
        if run.status in OPEN_STATUSES:
            return True
        await s.refresh(rec)
        if rec.status == "running":
            Engine._end_rec(rec, "failed", note=run.error or MESSAGES["cancelled"])
        await s.commit()
        return False

    @staticmethod
    def _end_rec(
        rec: StepRun, status: str, output: str | None = None, note: str | None = None
    ) -> None:
        rec.status, rec.finished_at = status, world.now()
        if output is not None:
            rec.output = output
        if note is not None:
            rec.note = note

    @staticmethod
    def _go(
        run: ProcessRun, st: dict[str, Any], target: str | None, via: str | None = None
    ) -> None:
        """``via``: krok, z którego prowadzi przejście, gdy to nie bieżący (np. „Połącz”)."""
        checkpoints.crossed(run.spec, st, via or run.current_step, target or "")
        st["pending"] = None
        st.pop("resume", None)
        st.pop("lock_wait", None)
        st["restarts"] = 0  # krok ukończony — kolejne restarty liczą się od zera
        run.state = st
        run.current_step = target
        run.status = "running"

    async def _finish(
        self,
        s: AsyncSession,
        run: ProcessRun,
        status: str,
        error: str | None = None,
        actor_id: str | None = None,
    ) -> None:
        run.status, run.error, run.finished_at, run.wake_at = status, error, world.now(), None
        st = copy.deepcopy(run.state)
        st["pending"] = None
        st.pop("lock_wait", None)
        run.state = st
        if status in ("failed", "cancelled") and run.world_id is None:
            await self._undo_run(s, run)
            if self.holds is not None:
                below = await self._descendants(s, [run.id])
                await self.holds.stop_runs(s, [run.id, *(r.id for r in below)])
        await human.cancel_for_run(s, run.id)
        for rec in await s.scalars(
            select(StepRun).where(
                StepRun.run_id == run.id, StepRun.status.in_(("running", "waiting"))
            )
        ):
            self._end_rec(rec, "failed", note=error or "")
        audit.record(
            s,
            action="process.finish",
            actor_type=audit.ActorType.USER if actor_id else audit.ActorType.SYSTEM,
            actor_id=actor_id,
            target_type="process",
            target_id=run.process_id or run.id,
            outcome="success" if status == "succeeded" else "failure",
            data={"run": run.id, "status": status},
        )
        if run.world_id is not None:
            # próba: bez asystenta napraw, a proces obsługi błędów tylko w tym samym, otwartym świecie
            here = world.current()
            inside = here is not None and here.id == run.world_id and not here.refused
            if status == "failed" and not run.parent_run_id and inside:
                await self._start_error_handler(s, run, error or "")
            return
        if status == "failed" and not run.parent_run_id:  # błąd gałęzi obsługuje przebieg główny
            for hook in self.failure_hooks:
                try:
                    if await hook(s, run, error or ""):
                        break  # sprawa naprawy działa obok obsługi błędów, nie zamiast niej
                except Exception:
                    log.exception("Hak awarii zawiódł (przebieg %s)", run.id)
            await self._start_error_handler(s, run, error or "")

    async def _start_error_handler(self, s: AsyncSession, run: ProcessRun, message: str) -> None:
        """Obsługa błędów: proces wskazany w procesie (``error_handling``), a gdy domyślna, ustawienie
        systemowe. Nowy przebieg dostaje dane o błędzie."""
        if ((run.state or {}).get("source") or {}).get("kind") == "error":
            return  # błąd w obsłudze błędu nie uruchamia jej ponownie
        spec = ProcessSpec.model_validate(run.spec)
        if spec.error_handling == "none":
            return
        if spec.error_handling == "process":
            handler_id = (spec.error_process_id or "").strip()
        else:
            handler_id = str(await settings.get_value(s, settings.DEFAULT_ERROR_PROCESS)).strip()
        if not handler_id or run.process_id == handler_id:
            return
        failed = (run.state or {}).get("error") or {}
        current = spec.step(run.current_step or "")
        step_title = str(failed.get("title") or (current.title if current else ""))
        params = {
            "process_name": run.name,
            "step_title": step_title,
            "error_message": message,
            "run_id": run.id,
            "run_link": f"/runs/{run.id}",
            "started_at": run.created_at.isoformat(),
            "source": ((run.state or {}).get("source") or {}).get("label", ""),
        }
        try:
            process = await processes.get(s, handler_id)
            handler = await processes.published_spec(s, process)
            keys = {f.key for f in handler.inputs.input_fields()}
            values = {k: v for k, v in params.items() if k in keys}
            rest = "\n".join(f"{k}: {v}" for k, v in params.items() if k not in keys and v)
            child = await self._create(
                s,
                system_actor(run.owner_id),
                handler_id,
                rest,
                values=values,
                source={
                    "kind": "error",
                    "label": f"Błąd w {run.name}, krok {step_title}".strip(", "),
                    "origin": provenance.context(run.state or {}).to_dict(),
                    "depth": ((run.state or {}).get("source") or {}).get("depth", 0),
                },
            )
        except DomainError as exc:
            audit.record(
                s,
                action="run.error_handler_failed",
                actor_type=audit.ActorType.SYSTEM,
                target_type="process",
                target_id=run.process_id or run.id,
                outcome="failure",
                data={"run": run.id, "handler": handler_id, "reason": exc.message},
            )
            return
        event.listen(s.sync_session, "after_commit", lambda _s: self._launch(child), once=True)

    def _to_error(
        self, run: ProcessRun, st: dict[str, Any], step: Step, message: str, target: str
    ) -> None:
        st["error"] = {"step": step.id, "title": step.title, "message": message}
        provenance.note_error(st, step)
        st["results"].append(
            {"step": "_error", "title": f"Błąd w kroku „{step.title}”", "text": message}
        )
        self._go(run, st, target)

    async def _fail_step(self, run_id: str, rec_id: str | None, step: Step, message: str) -> bool:
        """Błąd kroku: ścieżka błędu, a bez niej koniec przebiegu."""
        async with self.sessionmaker() as s:
            run, spec, st = await self._load(s, run_id)
            if run.status != "running":
                return False
            rec = await s.get(StepRun, rec_id) if rec_id else None
            if rec is not None:
                self._end_rec(rec, "failed", note=message)
            pool = spec.pool(step.pool)
            on_step = spec.outgoing(step.id, "error")
            rounds = st.setdefault("error_rounds", {})
            if on_step and int(rounds.get(step.id, 0)) < step.max_rounds:
                # przewód „gdy błąd” z tego kroku; limit chroni przed pętlą błędów
                rounds[step.id] = int(rounds.get(step.id, 0)) + 1
                self._to_error(run, st, step, message, on_step[0].target)
                await s.commit()
                return True
            entries = [
                e
                for e in spec.steps
                if (p := spec.pool(e.pool)) is not None
                and p.error
                and not [i for i in spec.incoming(e.id) if i.kind != "error"]
            ]
            if entries and not (pool and pool.error) and not run.parent_run_id:
                self._to_error(run, st, step, message, entries[0].id)
                await s.commit()
                return True
            await self._finish(s, run, "failed", message)
            await s.commit()
            return False

    @staticmethod
    async def check_usable(s: AsyncSession, run: ProcessRun, row: Any, kind: str) -> None:
        """Krok działa uprawnieniami właściciela procesu: agent i usługa muszą być nadal dla niego widoczne
        (przy zapisie procesu sprawdza to moduł procesów, tu przypadek zmiany widoczności po zapisie)."""
        process = await s.get(Process, run.process_id) if run.process_id else None
        owner_id = process.owner_id if process is not None else run.owner_id
        if row.owner_id == owner_id or row.visibility == "public":
            return
        user = await s.get(identity.User, owner_id)
        if user is None or not access.can_view(
            await identity.principal_for(s, user), row.owner_id, row.visibility, row.id
        ):
            raise DomainError(
                "engine.private",
                f"{kind} jest prywatny dla innej osoby. Wybierz w procesie inny albo poproś o udostępnienie.",
            )

    async def _stage_files(
        self, s: AsyncSession, given: list[dict[str, Any]], key: str, agent_id: str
    ) -> str:
        """Pliki dołączone do przebiegu (z aplikacji) trafiają do ``attachments/`` katalogu roboczego agenta.
        Zwraca dopisek do promptu z nazwami. Agent bez umiejętności „Odczyt plików” dostaje tylko informację."""
        target = self.runs.runs_dir / key / "attachments"
        target.mkdir(parents=True, exist_ok=True)
        names: list[str] = []
        for item in given:
            try:
                stored, data = await files.content(s, str(item["id"]))
            except NotFound:
                continue
            name = files.safe_name(stored.name, stored.content_type)
            stem, dot, ext = name.rpartition(".")
            n = 2
            while (target / name).exists():
                name = f"{stem} ({n}).{ext}" if dot else f"{name} ({n})"
                n += 1
            (target / name).write_bytes(data)
            names.append(f"attachments/{name} ({stored.content_type})")
        if not names:
            return ""
        spec = await agents.resolve(
            s, agents.AgentSpec.model_validate((await agents.get(s, agent_id)).spec)
        )
        listing = "\n".join(f"- {n}" for n in names)
        if "files_read" in spec.builtin_tools:
            return (
                "\n\nOsoba dołączyła pliki do zadania (w Twoim katalogu roboczym). Odczytaj je narzędziem "
                f"Read, obrazy też:\n{listing}"
            )
        if await agents.effective_mcp_servers(s, spec):
            return (
                "\n\nOsoba dołączyła pliki do zadania (w Twoim katalogu roboczym). Nie czytasz ich "
                "bezpośrednio, ale otworzą je narzędzia, które przyjmują ścieżkę pliku (np. X-Reader i X-Office). "
                f"Podaj im ścieżkę z listy:\n{listing}"
            )
        return (
            "\n\nOsoba dołączyła pliki do zadania, ale nie masz umiejętności odczytu plików, więc ich "
            f"nie otworzysz. Napisz o tym w odpowiedzi, jeśli są potrzebne:\n{listing}"
        )

    async def _reader(
        self, s: AsyncSession, agent_id: str | None, scope: ToolScope | None
    ) -> protocol.Excerpts | None:
        """Skracanie z doczytywaniem tylko dla agenta z narzędziami. Model bez nich (czat przez API) dostaje
        samo „skrócone”, bo dołożenie narzędzia zmieniłoby sposób jego uruchomienia."""
        if agent_id and await self.runs.can_use_tools(s, agent_id, scope):
            return protocol.Excerpts()
        return None

    async def _call_agent(
        self,
        run_id: str,
        rec_id: str,
        agent_id: str,
        prompt: str,
        *,
        owner_id: str,
        session_id: str | None = None,
        workdir: str | None = None,
        resume: bool = False,
    ) -> tuple[AgentRun | None, str]:
        """Uruchamia agenta i czeka na koniec; zwraca uruchomienie i komunikat błędu (pusty = sukces)."""
        async with self.sessionmaker() as s:
            row = await s.get(ProcessRun, run_id)
            root = (row.state or {}).get("root") if row is not None else None
        slot = await self._slot(root)
        held = False
        try:
            # czekanie na miejsce dla agenta bez miejsca w silniku: inaczej czekające gałęzie zajmują wszystkie,
            # a ta, która skończyła agenta, nie może wrócić i zwolnić swojego (zakleszczenie)
            if isinstance(slot, asyncio.Semaphore):
                async with released():
                    await slot.acquire()
                    held = True
            if root:  # czekając na miejsce gałąź mogła zostać anulowana
                async with self.sessionmaker() as s:
                    row = await s.get(ProcessRun, run_id)
                    if row is None or row.status != "running":
                        return None, MESSAGES["cancelled"]
            return await self._agent_work(
                run_id,
                rec_id,
                agent_id,
                prompt,
                owner_id=owner_id,
                session_id=session_id,
                workdir=workdir,
                resume=resume,
            )
        finally:
            if held and isinstance(slot, asyncio.Semaphore):
                slot.release()

    async def _agent_work(
        self,
        run_id: str,
        rec_id: str,
        agent_id: str,
        prompt: str,
        *,
        owner_id: str,
        session_id: str | None,
        workdir: str | None,
        resume: bool,
    ) -> tuple[AgentRun | None, str]:
        mark: Mark | None = None
        try:
            async with self.sessionmaker() as s:
                run = await s.get(ProcessRun, run_id)
                if run is not None:
                    mark = provenance.context(run.state or {})
                    await self.check_usable(s, run, await agents.get(s, agent_id), "Agent")
                    if not resume and run.state.get("files"):
                        prompt += await self._stage_files(
                            s, run.state["files"], workdir or f"{run_id}-{rec_id}", agent_id
                        )
            started = await self.runs.start(
                agent_id=agent_id,
                prompt=prompt,
                owner_id=owner_id,
                conversation_id=rec_id,
                kind="process",
                context_ref=run_id,
                workdir_key=workdir or f"{run_id}-{rec_id}",
                session_id=session_id,
                resume=resume,
                taint=mark,
            )
        except DomainError as exc:
            return None, exc.message
        async with self.sessionmaker() as s:
            rec = await s.get(StepRun, rec_id)
            run = await s.get(ProcessRun, run_id)
            if rec is not None:
                rec.agent_run_id = started.id
            if run is not None:
                st = copy.deepcopy(run.state)
                st["pending"] = {
                    **(st.get("pending") or {}),
                    "agent_run": started.id,
                    "session": started.session_id,
                    "workdir": started.workdir,
                }
                run.state = st
            await s.commit()
        async with released():  # praca agenta trwa minuty i nie dotyka bazy przebiegu
            await self.runs.wait(started.id)
        async with self.sessionmaker() as s:
            done = await s.get(AgentRun, started.id)
            if done is None:
                return None, MESSAGES["internal"]
            if done.status != "succeeded":
                return done, done.error or "Agent nie zakończył pracy."
            return done, ""

    # ---------------------------------------------------------------- kroki

    async def _at_end(self, run_id: str, step: Step) -> bool:
        async with self.sessionmaker() as s:
            run, _spec, st = await self._load(s, run_id)
            rec = await self._record(s, run, step)
            self._end_rec(rec, "done")
            err = (st.get("error") or {}).get("message")
            note = f"Obsłużony błąd: {err}" if err else None
            await self._finish(s, run, "succeeded", note)
            await s.commit()
        return False

    async def _at_object(self, run_id: str, step: Step) -> bool:
        """Zapis albo odczyt rekordów obiektu (A22) bez agenta: natychmiast, w jednej transakcji."""
        failure = ""
        async with self.sessionmaker() as s:
            if step.kind == "object_save" and not await self._hold_turn(s, run_id):
                return False
            run, spec, st = await self._load(s, run_id)
            waited = (st.get("lock_wait") or {}).get("rec")
            rec = await s.get(StepRun, waited) if waited else None
            if rec is None:
                rec = await self._record(s, run, step)
            else:
                rec.status, rec.note = "running", ""
            st["at_seq"] = rec.seq
            # błąd po zapisie w obcym systemie: kończy się ten sam, już zapisany rekord kroku
            kept: str | None = None
            try:
                if step.object_id is None:
                    raise DomainError("engine.object", "Krok nie ma wybranego obiektu.")
                obj = await objects.get_live(s, step.object_id)
                if obj.external:
                    # rozmowa z innym systemem nie może trzymać blokady bazy. Wznowiony krok użyje tego rekordu
                    run.state = {**run.state, "lock_wait": {"rec": rec.id}}
                    await s.commit()
                    kept = rec.id
                await self.check_usable(s, run, obj, "Obiekt")
                if step.kind == "object_save":
                    with objects.locks.writing(self._writer(run, st)):
                        output = await self._save_records(s, run, st, step, obj)
                else:
                    output = await self._read_records(s, run, st, step, obj)
            except objects.locks.RecordLocked:
                raise  # przebieg poczeka na blokadę (``_lock_wait``)
            except DomainError as exc:
                await s.rollback()  # zapisy tego kroku (rekordy, wpis historii) są wycofane
                detail = "; ".join(i.message for i in exc.issues[:5])
                failure = f"{exc.message} {detail}".strip()
                if kept:
                    return await self._fail_step(run_id, kept, step, failure)
            else:
                self._end_rec(rec, "done", output=output)
                st.pop("lock_wait", None)
                read = (
                    await objects.records.origin(s, st["records"][step.id])
                    if step.kind == "object_read"
                    else None
                )
                _put_result(st, step, output, read)
                self._go(run, st, _next_target(spec, step))
                await s.commit()
                return True
        async with self.sessionmaker() as s:
            run, _spec, _st = await self._load(s, run_id)
            rec = await self._record(s, run, step)
            await s.commit()
            rec_id = rec.id
        return await self._fail_step(run_id, rec_id, step, failure)

    async def _at_service_call(self, run_id: str, step: Step) -> bool:
        """Wywołanie operacji usługi (A07) bez agenta: argumenty ze źródeł kroku, odpowiedź do danych przebiegu.
        Odpowiedź czyta się dalej jak narzędzie agenta (``tool:<krok>.<operacja>.<ścieżka>``, ``@status``)
        albo jak dane (``data:<krok>.<ścieżka>``). Status poza 2xx i błąd połączenia kończą krok błędem."""
        failure = ""
        origin = OWN_DATA
        hold_id: str | None = None
        warning = ""
        answer = await self._taint_answer(run_id)
        if answer is not None and not answer["approved"]:
            return await self._fail_step(run_id, answer["record"], step, answer["message"])
        async with self.sessionmaker() as s:
            run, _spec, st = await self._load(s, run_id)
            waits = (st.get("pending") or {}).get("phase") == HOLD_PHASE
            decided = dict(st.get("pending") or {})
        if waits:
            return await self._at_effect(run_id, step)
        #: zatwierdzone usunięcie: kto zdecydował i które prośby
        approved_by: str | None = None
        if decided.get("phase") == DELETE_PHASE and "response" in decided:
            response = decided["response"]
            approved = response.get("decision") == "approve"
            assert self.gateway is not None and self.gateway.watch is not None
            await self.gateway.watch.delete_answer(decided["holds"], approved, response.get("by"))
            if not approved:
                return await self._delete_cancelled(run_id, decided["record"], step)
            approved_by = str(response.get("by"))
            answer = {"record": decided["record"]}
        async with self.sessionmaker() as s:
            run, _spec, st = await self._load(s, run_id)
            rec = await s.get(StepRun, answer["record"]) if answer else None
            if rec is None:
                rec = await self._record(s, run, step)
            rec.status = "running"
            await s.commit()
            rec_id = rec.id
            try:
                if self.gateway is None or not step.service_id or not step.service_operation:
                    raise DomainError("engine.service", "Krok nie ma wybranej usługi i operacji.")
                svc = await services.get(s, step.service_id)
                await self.check_usable(s, run, svc, "Usługa")
                op = services.operations_of(svc).get(step.service_operation)
                if op is None:
                    raise DomainError(
                        "engine.service",
                        f"Usługa „{svc.name}” nie ma operacji „{step.service_operation}”.",
                    )
                args = self._call_args(step, st, op)
                environment = self._call_environment(step, st)
                origin = services.response_mark(svc)
                shape = services.operation_shape(svc, step.service_operation, op)
                holds_effect = op.holds() and not step.skip_hold and run.world_id is None
                #: usunięcie w przebiegu z obcą treścią: decyduje człowiek
                asks = (
                    shape.destructive
                    and run.world_id is None
                    and join(
                        provenance.context(st), *provenance.call_args(step, st).values()
                    ).foreign
                )
                version = svc.updated_at.isoformat()
                if approved_by and version != decided.get("version"):
                    raise DomainError(
                        "engine.changed",
                        "Usługa zmieniła się od czasu prośby o usunięcie, więc nic nie zostało usunięte.",
                    )
                if approved_by:
                    await self._may_delete(s, approved_by, svc)
            except DomainError as exc:
                failure = f"{exc.message} " + "; ".join(i.message for i in exc.issues[:5])
        if not failure and asks and not approved_by and watch_of(self.gateway) is not None:
            watch = watch_of(self.gateway)
            assert watch is not None and step.service_operation
            mark = join(provenance.context(st), *provenance.call_args(step, st).values())
            hold = await watch.step_delete(
                run_id, rec_id, shape, args, mark, step.service_operation
            )
            own = {"own": True, "record": rec_id, "version": version}
            return await self._ask_delete(run_id, step, [hold], own)
        if not failure and not approved_by:
            gate = await self._watch_call(run_id, rec_id, step, st, shape, args)
            if gate is None:
                failure = TAINT_UNCHECKED
            elif not gate.ok:
                if gate.holds:
                    return await self._ask_taint(run_id, rec_id, step, list(gate.holds), {})
                failure = gate.message
            else:
                warning = gate.warning
        if not failure and holds_effect:
            async with self.sessionmaker() as s:
                run, _spec, st = await self._load(s, run_id)
                # numer skutku przed odłożeniem: po awarii krok wróci do niego, zamiast odłożyć drugi
                hold_id = new_id()
                st["pending"] = {"phase": HOLD_PHASE, "effect": hold_id, "record": rec_id}
                run.state = st
                await s.commit()
        if not failure:
            try:
                assert self.gateway is not None and step.service_id is not None
                async with released():
                    result = await self.gateway.call(
                        step.service_id,
                        step.service_operation,
                        args,
                        environment=environment,
                        actor_type=audit.ActorType.USER if approved_by else audit.ActorType.SYSTEM,
                        actor_id=approved_by,
                        run_id=run_id,
                        step_run_id=rec_id,
                        hold_id=hold_id,
                    )
            except DomainError as exc:
                failure = f"{exc.message} " + "; ".join(i.message for i in exc.issues[:5])
            else:
                if approved_by:
                    watch = watch_of(self.gateway)
                    assert watch is not None
                    status = f"status {result.get('status')}"
                    await watch.delete_step_done(decided["holds"], status)
                if result.get("held"):
                    return await self._at_effect(run_id, step)
                return await self._service_done(run_id, rec_id, step, args, result, origin, warning)
        return await self._fail_step(run_id, rec_id, step, failure.strip())

    async def _watch_call(
        self,
        run_id: str,
        rec_id: str,
        step: Step,
        st: dict[str, Any],
        shape: services.ToolShape,
        args: dict[str, Any],
    ) -> services.Gate | None:
        """Zgłasza argumenty i ich pochodzenie obserwatorowi i pyta barierę (A46). ``None``: w trybie blokady nie dało
        się sprawdzić, poza nim błąd obserwatora nie zmienia kroku."""
        watch = self.gateway.watch if self.gateway is not None else None
        if watch is None:
            return services.Gate()
        try:
            return await watch.step_call(
                run_id, rec_id, shape, args, provenance.call_args(step, st)
            )
        except Exception:
            log.warning("Bariera kroku %s zawiodła", step.id, exc_info=True)
            return None if await self._blocking() else services.Gate()

    async def _blocking(self) -> bool:
        watch = self.gateway.watch if self.gateway is not None else None
        try:
            return watch is not None and await watch.blocking()
        except Exception:
            return False

    async def _step_holds(self, run_id: str, step_id: str) -> list[str] | None:
        """Wstrzymane wywołania agentów kroku. ``None``: w trybie blokady nie dało się ich sprawdzić."""
        watch = self.gateway.watch if self.gateway is not None else None
        if watch is None:
            return []
        try:
            return await watch.step_holds(run_id, step_id)
        except Exception:
            log.warning("Bariera kroku %s zawiodła", step_id, exc_info=True)
            return None if await self._blocking() else []

    async def _ask_taint(
        self, run_id: str, rec_id: str, step: Step, holds: list[str], extra: dict[str, Any]
    ) -> bool:
        """Pyta człowieka o wstrzymane wywołania. Krok czeka na odpowiedź."""
        watch = self.gateway.watch if self.gateway is not None else None
        assert watch is not None
        body = await watch.question(holds)
        async with self.sessionmaker() as s:
            run, _spec, st = await self._load(s, run_id)
            if run.status != "running":
                return False
            rec = await s.get(StepRun, rec_id)
            assert rec is not None
            task = await human.create(
                s,
                owner_id=run.owner_id,
                run_id=run.id,
                step_id=step.id,
                kind="approval",
                title=f"Dane spoza firmy: {step.title}"[:200],
                body=body,
                final=True,
            )
            rec.status = "waiting"
            st["pending"] = {
                "phase": TAINT_PHASE,
                "task": task.id,
                "record": rec_id,
                "holds": holds,
                **extra,
            }
            run.state, run.status = st, "waiting_human"
            await s.commit()
        await watch.asked(holds, task.id)
        return False

    async def _taint_answer(self, run_id: str) -> dict[str, Any] | None:
        """Odpowiedź człowieka na pytanie bariery (zgoda albo odmowa już zapisana) albo ``None``."""
        async with self.sessionmaker() as s:
            run = await self.get(s, run_id)
            pending = dict((run.state or {}).get("pending") or {})
        if pending.get("phase") != TAINT_PHASE or "response" not in pending:
            return None
        watch = self.gateway.watch if self.gateway is not None else None
        assert watch is not None
        response = pending["response"]
        approved = response.get("decision") == "approve"
        await watch.decide(pending["holds"], approved, response.get("by"))
        note = str(response.get("text") or "").strip()
        return {
            **pending,
            "approved": approved,
            "message": f"{TAINT_REFUSED} {note}".strip(),
        }

    # ---------------------------------------------------------------- usuwanie przy obcej treści

    async def _ask_delete(
        self, run_id: str, step: Step, holds: list[str], extra: dict[str, Any]
    ) -> bool:
        """Zadanie właściciela procesu „usuń” albo „anuluj”, bez terminu. Przebieg czeka na odpowiedź."""
        watch = watch_of(self.gateway)
        assert watch is not None
        body = await watch.delete_question(holds)
        async with self.sessionmaker() as s:
            run, _spec, st = await self._load(s, run_id)
            if run.status != "running":
                return False
            process = await s.get(Process, run.process_id) if run.process_id else None
            owner = await s.get(identity.User, process.owner_id) if process else None
            owner_id = owner.id if owner is not None and owner.is_active else run.owner_id
            task = await human.create(
                s,
                owner_id=owner_id,
                run_id=run.id,
                step_id=step.id,
                kind="approval",
                title=f"Usunąć? {run.name}: {step.title}"[:200],
                body=body,
                final=True,
                prefill={"deletion": True},
                assignees={"user_ids": [owner_id], "only": True},
            )
            if (rec_id := extra.get("record")) and (rec := await s.get(StepRun, rec_id)):
                rec.status = "waiting"
            st["pending"] = {"phase": DELETE_PHASE, "task": task.id, "holds": holds, **extra}
            run.state, run.status = st, "waiting_human"
            await s.commit()
        await watch.asked(holds, task.id)
        return False

    async def _delete_answered(self, run_id: str) -> bool:
        """Decyzja o prośbach agentów: usunięcie (z prawami decydującego), notatka przy kroku i dalej."""
        watch = watch_of(self.gateway)
        assert watch is not None
        async with self.sessionmaker() as s:
            run = await self.get(s, run_id)
            pending = dict((run.state or {}).get("pending") or {})
        response = pending["response"]
        approved = response.get("decision") == "approve"
        done = await watch.delete_answer(pending["holds"], approved, response.get("by"))
        async with self.sessionmaker() as s:
            run, _spec, st = await self._load(s, run_id)
            if run.status != "running":
                return False
            notes: dict[str, list[str]] = {}
            for step_id, item, outcome in done:
                notes.setdefault(step_id, []).append(f"{item}: {outcome}")
            for step_id, lines in notes.items():
                note = "Decyzja o usunięciu. " + " ".join(lines)
                rec = await s.scalar(
                    select(StepRun)
                    .where(StepRun.run_id == run.id, StepRun.step_id == step_id)
                    .order_by(StepRun.seq.desc())
                    .limit(1)
                )
                if rec is not None:
                    rec.note = f"{rec.note}\n{note}".strip()
                # kolejne kroki mają wiedzieć, czy rzecz została usunięta
                for item in st.get("results") or []:
                    if item["step"] == step_id:
                        item["text"] = f"{item['text']}\n\n[{note}]"
            st["pending"] = None
            run.state = st
            await s.commit()
        return True

    async def _delete_cancelled(self, run_id: str, rec_id: str, step: Step) -> bool:
        """„Anuluj” w kroku „Wywołaj usługę”: nic nie wychodzi, proces idzie dalej."""
        async with self.sessionmaker() as s:
            run, spec, st = await self._load(s, run_id)
            rec = await s.get(StepRun, rec_id)
            if rec is None or run.status != "running":
                return False
            st.get("data", {}).pop(step.id, None)
            self._end_rec(rec, "done", output=DELETE_CANCELLED, note=DELETE_CANCELLED)
            _put_result(st, step, DELETE_CANCELLED, OWN_DATA)
            self._go(run, st, _next_target(spec, step))
            await s.commit()
        return True

    @staticmethod
    async def _may_delete(s: AsyncSession, user_id: str, svc: Any) -> None:
        """Wywołanie usuwające z prawami decydującego: musi widzieć usługę."""
        user = await s.get(identity.User, user_id)
        if user is None or not user.is_active:
            raise DomainError("engine.private", "Osoba, która zdecydowała, nie ma już konta.")
        if svc.owner_id == user_id or svc.visibility == "public":
            return
        principal = await identity.principal_for(s, user)
        if not access.can_view(principal, svc.owner_id, svc.visibility, svc.id):
            raise DomainError(
                "engine.private",
                "Osoba, która zdecydowała, nie ma dostępu do tej usługi, więc nic nie zostało usunięte.",
            )

    async def _service_done(
        self,
        run_id: str,
        rec_id: str,
        step: Step,
        args: dict[str, Any],
        result: dict[str, Any],
        origin: Mark,
        warning: str = "",
    ) -> bool:
        body = result.get("body")
        status = result.get("status")
        ok = bool(result.get("ok", True))
        text = body if isinstance(body, str) else json.dumps(body, ensure_ascii=False, default=str)
        text = redact_text(text or "")
        if not ok:
            return await self._fail_step(
                run_id,
                rec_id,
                step,
                f"Usługa odpowiedziała statusem {status}. {text[:500]}".strip(),
            )
        if len(text) > structured.MAX_VALUE_CHARS:
            error = structured.too_big(
                "Wywołanie się udało, ale odpowiedź usługi jest za duża", len(text)
            )
            return await self._fail_step(run_id, rec_id, step, error.message)
        async with self.sessionmaker() as s:
            run, spec, st = await self._load(s, run_id)
            rec = await s.get(StepRun, rec_id)
            if rec is None or run.status != "running":
                return False
            single = isinstance(body, dict) and len(text) > SINGLE_COPY_FROM
            st.setdefault("tools", {})[step.id] = [
                {
                    "operation": step.service_operation,
                    "tool": f"{step.service_id}__{step.service_operation}",
                    "request": args.get("body", args),
                    "status": status,
                    "ok": True,
                    "mock": bool(result.get("mock")),
                    "mock_example": result.get("mock_example"),
                    "response": body,
                    "as_data": single,
                }
            ]
            if isinstance(body, dict) and not single:
                st.setdefault("data", {})[step.id] = body
            else:
                st.get("data", {}).pop(step.id, None)
            output = text or f"Status {status}"
            self._end_rec(rec, "done", output=output, note=warning or None)
            _put_result(st, step, output, origin)
            if not (full := _state_error(st)):
                self._go(run, st, _next_target(spec, step))
                await s.commit()
                return True
        return await self._fail_step(run_id, rec_id, step, full)

    async def _at_script(self, run_id: str, step: Step) -> bool:
        """Skrypt Starlark bez agenta: wartości ze źródeł kroku do ``main(data)``, słownik z wyniku do danych
        przebiegu. ``text`` w słowniku (albo wynik tekstowy) to treść, którą widzi człowiek i kolejne kroki."""
        async with self.sessionmaker() as s:
            run, _spec, st = await self._load(s, run_id)
            rec = await self._record(s, run, step)
            await s.commit()
            rec_id = rec.id
        try:
            data = self.script_data(step.script_inputs, st)
            async with released():
                result = await script.run_script(step.script, data)
        except DomainError as exc:
            return await self._fail_step(run_id, rec_id, step, exc.message)
        text = self.script_text(result)
        size = max(len(text), structured.size_of(result))
        if size > structured.MAX_VALUE_CHARS:
            error = structured.too_big("Wynik skryptu jest za duży", size)
            return await self._fail_step(run_id, rec_id, step, error.message)
        async with self.sessionmaker() as s:
            run, spec, st = await self._load(s, run_id)
            done = await s.get(StepRun, rec_id)
            if done is None or run.status != "running":
                return False
            if isinstance(result, dict):
                st.setdefault("data", {})[step.id] = result
            self._end_rec(done, "done", output=text)
            _put_result(st, step, text)
            if not (full := _state_error(st)):
                self._go(run, st, _next_target(spec, step))
                await s.commit()
                return True
        return await self._fail_step(run_id, rec_id, step, full)

    @staticmethod
    def script_data(inputs: dict[str, str], st: dict[str, Any]) -> dict[str, Any]:
        """Wartości ``data`` skryptu z jego źródeł (to samo liczy Doktor na dawnych przebiegach)."""
        return {name: Engine._resolve(expr, st) for name, expr in inputs.items()}

    @staticmethod
    def script_text(result: Any) -> str:
        if isinstance(result, dict) and isinstance(result.get("text"), str):
            result = result["text"]
        text = result if isinstance(result, str) else json.dumps(result, ensure_ascii=False)
        return redact_text(text)

    def _call_args(
        self, step: Step, st: dict[str, Any], op: services.OperationDef
    ) -> dict[str, Any]:
        """Argumenty operacji ze źródeł kroku: parametry po nazwie, ``body`` w całości albo pole po polu
        (``body.a.b``). Wartości dostają typ ze schematu operacji (tekst z formularza → liczba, tak/nie → bool)."""
        props = op.input_schema().get("properties") or {}
        args: dict[str, Any] = {}
        for key, expr in step.call_params.items():
            if not expr.strip():
                continue
            value = self._resolve(expr, st)
            if value in (None, ""):
                continue
            head, _, tail = key.partition(".")
            raw = props.get(head)
            schema: dict[str, Any] = raw if isinstance(raw, dict) else {}
            if tail:
                node = args.setdefault(head, {})
                if not isinstance(node, dict):
                    continue
                parts = tail.split(".")
                for part in parts[:-1]:
                    schema = (schema.get("properties") or {}).get(part) or {}
                    node = node.setdefault(part, {})
                schema = (schema.get("properties") or {}).get(parts[-1]) or {}
                node[parts[-1]] = _arg_typed(value, schema)
            else:
                args[head] = _arg_typed(value, schema)
        return args

    def _call_environment(self, step: Step, st: dict[str, Any]) -> str:
        """Środowisko wywołania usługi. Ustawione źródło bez wartości to błąd, a nie środowisko domyślne: domyślne
        może być produkcją."""
        if not step.service_environment:
            return ""
        value = self._resolve(step.service_environment, st)
        if not isinstance(value, str) or not value.strip():
            raise DomainError(
                "engine.environment",
                "Krok nie dostał nazwy środowiska, więc nic nie zostało wysłane.",
            )
        return services.environment_name(value)

    @staticmethod
    def _resolve(expr: str, st: dict[str, Any], row: dict[str, Any] | None = None) -> Any:
        """Źródło wartości kroku obiektowego: ``input:``, ``step:``, ``field:``, ``row:``, ``const:`` (inny tekst = stała)."""
        kind, _, rest = expr.partition(":")
        if kind == "const":
            return rest
        if kind == "input":
            fixes = st.get("fixes") or {}
            if rest in fixes:  # poprawka człowieka po błędzie ma pierwszeństwo
                return fixes[rest]
            params = st.get("params") or {}
            if rest in params:
                return params[rest]
            return (
                dig(params, rest)
                if "." in rest and rest.split(".")[0] in params
                else dig(st.get("event") or {}, rest)
            )
        if kind == "tpl":  # tekst z wstawkami ``{źródło}``, np. ``{input:a.b}-{row:#}``
            return re.sub(
                r"\{([^{}]+)\}",
                lambda m: _value_text(Engine._resolve(m.group(1), st, row)),
                rest,
            )
        if kind == "system":
            err = st.get("error") or {}
            return {
                "error_message": err.get("message", ""),
                "error_step": err.get("title", ""),
                "run_id": st.get("run_id", ""),
                "process_id": st.get("process_id", ""),
            }.get(rest, "")
        if kind == "data":
            step_id, _, path = rest.partition(".")
            return structured.data_value(st, step_id, path)
        if kind == "tool":
            step_id, _, tail = rest.partition(".")
            operation, _, path = tail.partition(".")
            return structured.tool_value(st, step_id, operation, path)
        if kind == "row":
            row = row or {}
            return row[rest] if rest in row else dig(row, rest)
        if kind == "step":
            text = next((r["text"] for r in st["results"] if r["step"] == rest), "")
            return protocol.strip_table(text)
        if kind == "field":
            step_id, _, key = rest.partition(".")
            return ((st.get("values") or {}).get(step_id) or {}).get(key)
        return expr

    @staticmethod
    def _rows(expr: str, st: dict[str, Any]) -> list[dict[str, Any]]:
        kind, _, rest = expr.partition(":")
        if kind == "step":
            text = next((r["text"] for r in st["results"] if r["step"] == rest), "")
            rows = protocol.parse_table(text)
            if rows is None:
                why = protocol.table_over_limit(text)
                raise DomainError(
                    "engine.object",
                    f"Krok „{rest}” nie zwrócił poprawnej tabeli." + (f" {why}" if why else ""),
                )
            return [dict(r) for r in rows]
        if kind in ("input", "data", "tool"):
            found = (
                (st.get("fixes") or {}).get(rest, dig(st.get("event") or {}, rest))
                if kind == "input"
                else Engine._resolve(expr, st)
            )
            if not isinstance(found, list):
                raise DomainError("engine.object", f"Źródło „{expr}” nie zwróciło listy.")
            return [dict(r) for r in found if isinstance(r, dict)]
        step_id, _, key = rest.partition(".")
        stored = ((st.get("values") or {}).get(step_id) or {}).get(key)
        return [dict(r) for r in stored] if isinstance(stored, list) else []

    @staticmethod
    def _object_value(field: dict[str, Any], raw: Any) -> Any:
        """Wartość źródła w kształcie typu pola obiektu (tekst „tak/nie”, lista po przecinku)."""
        if isinstance(raw, str):
            raw = raw.strip()
        if raw in (None, ""):
            return None
        if isinstance(raw, dict | list) and field["type"] in ("text", "textarea"):
            # bez ucinania: pole ponad limit obiektu daje czytelny błąd zapisu
            return redact_text(json.dumps(raw, ensure_ascii=False))
        if (
            field["type"] in ("text", "textarea", "choice")
            and isinstance(raw, int | float)
            and not isinstance(raw, bool)
        ):
            return f"{raw:g}" if isinstance(raw, float) else str(raw)
        if field["type"] == "boolean":
            return raw if isinstance(raw, bool) else str(raw).lower() in ("tak", "true", "yes", "1")
        if field["type"] == "multi" and isinstance(raw, str):
            return [p.strip() for p in raw.split(",") if p.strip()]
        return raw

    async def _save_records(
        self, s: AsyncSession, run: ProcessRun, st: dict[str, Any], step: Step, obj: Any
    ) -> str:
        fields = {f["key"]: f for f in objects.to_dict(obj)["fields"]}
        unknown = sorted(set(step.record_map) - set(fields))
        if unknown:
            raise DomainError(
                "engine.object", f"Obiekt „{obj.name}” nie ma pól: {', '.join(unknown)}."
            )
        rows: list[dict[str, Any] | None] = (
            list(self._rows(step.record_rows, st)) if step.record_rows else [None]
        )
        created = updated = skipped = 0
        matches: list[dict[str, Any]] = []
        by = f"run:{run.id}"
        label = join(*provenance.saved_fields(step, st).values()).label
        last: dict[str, Any] | None = None
        for n, row in enumerate(rows, 1):
            row = {**row, "#": n} if row is not None else None
            if step.record_skip_empty and self._resolve(
                step.record_map.get(step.record_skip_empty, ""), st, row
            ) in (None, ""):
                continue
            data = {
                key: v
                for key, expr in step.record_map.items()
                if (v := self._object_value(fields[key], self._resolve(expr, st, row))) is not None
            }
            try:
                if step.record_mode == "upsert" and step.record_match:
                    result, rule, hits, saved = await self._match_save(
                        s, run, st, step, obj, data, row
                    )
                    matches.append({"row": n, "rule": rule, "found": hits, "result": result})
                    if result == "skipped":
                        skipped += 1
                        continue
                    new = result == "created"
                elif step.record_mode == "upsert":
                    saved, new = await objects.records.upsert_by_keys(
                        s,
                        obj,
                        [k for k in [step.record_key, *step.record_keys] if k],
                        data,
                        created_by=by,
                        run_id=run.id,
                    )
                else:
                    saved, new = await self._create_or_reuse(s, run, st, step, obj, data)
            except objects.locks.RecordLocked:
                raise
            except DomainError as exc:
                where = f" (wiersz {n})" if step.record_rows else ""
                detail = "; ".join(i.message for i in exc.issues[:5]) or exc.message
                raise DomainError(
                    "engine.object", f"Zapis do „{obj.name}”{where}: {detail}"
                ) from None
            if saved is not None:
                await objects.records.mark_origin(s, saved, label)
                await links.link(
                    s, st.get("root") or run.id, obj.id, saved.id, "created" if new else "updated"
                )
                if obj.external:  # wiersz jest już w innym systemie, więc ślad po nim też zostaje
                    await s.commit()
            created, updated = created + new, updated + (not new)
            last = data
        if last is not None:
            # pola zapisanego rekordu (ostatniego przy wielu wierszach) dla dalszych kroków: ``field:krok.pole``
            st.setdefault("values", {})[step.id] = dict(last)
        if not step.record_match or step.record_mode != "upsert":
            return (
                f"Zapisano do obiektu „{obj.name}”: {created + updated} rekordów "
                f"(nowych {created}, zaktualizowanych {updated})."
            )
        # wynik dopasowania: w stanie przebiegu (podgląd kroku), w audycie i w wyniku kroku
        st.setdefault("matches", {})[step.id] = matches[:MAX_MATCH_LOG]
        audit.record(
            s,
            action="object_record.match",
            actor_type=audit.ActorType.SYSTEM,
            actor_id=f"run:{run.id}",
            target_type="object",
            target_id=obj.id,
            run_id=run.id,
            data={"step": step.id, "matches": matches[:MAX_MATCH_LOG]},
        )
        return (
            f"Zapisano do obiektu „{obj.name}”: {created + updated} rekordów "
            f"(nowych {created}, zaktualizowanych {updated}, pominiętych {skipped}). "
            f"Dopasowanie: {_match_summary(matches)}."
        )

    async def _create_or_reuse(
        self,
        s: AsyncSession,
        run: ProcessRun,
        st: dict[str, Any],
        step: Step,
        obj: Any,
        data: dict[str, Any],
    ) -> tuple[Any, bool]:
        """Nowy rekord, a przy powtórzeniu kroku po wznowieniu aktualizacja utworzonego wcześniej."""
        by = f"run:{run.id}"
        seq = int(st.get("at_seq") or 0)
        if record_id := next_reused(st, step.id):
            try:
                saved = await objects.records.update_record(
                    s, obj, record_id, data, actor_id=by, run_id=run.id
                )
            except NotFound:
                pass  # rekord już usunięty (np. cofnięty)
            else:
                remember_saved(st, step.id, seq, saved.id)
                return saved, False
        saved = await objects.records.create_record(s, obj, data, created_by=by, run_id=run.id)
        remember_saved(st, step.id, seq, saved.id)
        return saved, True

    async def _match_save(
        self,
        s: AsyncSession,
        run: ProcessRun,
        st: dict[str, Any],
        step: Step,
        obj: Any,
        data: dict[str, Any],
        row: dict[str, Any] | None,
    ) -> tuple[str, int | None, int, Any]:
        """Reguły dopasowania po kolei. ``(wynik, numer reguły albo None, liczba trafień, rekord)``, wynik:
        ``updated``, ``created`` albo ``skipped``. Reguła z pustą wartością warunku nie szuka (brak trafień)."""
        by = f"run:{run.id}"
        for i, rule in enumerate(step.record_match, 1):
            empty = False

            def bind(c: Condition) -> Condition:
                nonlocal empty
                value = self._resolve(c.value, st, row) if isinstance(c.value, str) else c.value
                if value in (None, ""):
                    empty = True
                return Condition(field=c.field, op=c.op, value=value)

            filters = filter_expr.map_conditions(rule.filters, bind)
            if empty:
                continue
            found, total = await objects.records.query_records(s, obj, filters=filters, limit=1)
            if total == 0:
                continue
            action = rule.on_one if total == 1 else rule.on_many
            if action == "next":
                continue
            if action == "fail":
                what = "rekord" if total == 1 else f"{total} rekordów"
                raise DomainError(
                    "engine.object",
                    f"Reguła {i} znalazła {what}, a ustawiono zatrzymanie z błędem.",
                )
            if action == "skip":
                return "skipped", i, total, None
            saved = await objects.records.update_record(
                s, obj, found[0].id, data, actor_id=by, run_id=run.id
            )
            return "updated", i, total, saved
        if step.record_match_fallback == "fail":
            raise DomainError("engine.object", "Żadna reguła nie znalazła rekordu.")
        if step.record_match_fallback == "skip":
            return "skipped", None, 0, None
        saved, new = await self._create_or_reuse(s, run, st, step, obj, data)
        return "created" if new else "updated", None, 0, saved

    async def _read_records(
        self, s: AsyncSession, run: ProcessRun, st: dict[str, Any], step: Step, obj: Any
    ) -> str:
        def bind(c: Condition) -> Condition:
            value = self._resolve(c.value, st) if isinstance(c.value, str) else c.value
            return Condition(field=c.field, op=c.op, value=value)

        filters = filter_expr.map_conditions(step.record_filters, bind)
        if step.record_order == "random":
            # losowanie spośród pasujących (najwyżej RANDOM_POOL rekordów, żeby nie czytać całej tabeli)
            found, total = await objects.records.query_records(
                s, obj, filters=filters, limit=RANDOM_POOL
            )
            rows = random.sample(found, min(step.record_limit, len(found)))
        else:
            rows, total = await objects.records.query_records(
                s, obj, filters=filters, limit=step.record_limit
            )
        objects.records.audit_read(
            s,
            obj,
            [r.id for r in rows],
            actor_id=run.owner_id,
            run_id=run.id,
            via="step",
            process=run.name,
        )
        keys = {f["key"] for f in objects.to_dict(obj)["fields"]}
        # wynik kroku czytają agenci: pola poufne jako [POUFNE]
        table = [
            {k: _value_text(v) for k, v in objects.records.masked(obj, r.data).items() if k in keys}
            for r in rows
        ]
        # rekordy odczytu do formularza obiektu w zadaniu manualnym (podgląd i poprawa przez człowieka)
        st.setdefault("records", {})[step.id] = [r.id for r in rows]
        # te same wiersze jako dane (``data:<krok>.rekordy``): lista dla pętli i ścieżki do pól
        st.setdefault("data", {})[step.id] = {
            "rekordy": [{**row, "id": r.id} for row, r in zip(table, rows, strict=True)],
            "liczba": len(rows),
        }
        head = f"Obiekt „{obj.name}”: {len(rows)} z {total} rekordów."
        return f"{head}\n{forms.table_text(table)}" if table else f"{head}\nbrak"

    def _loop_items(self, step: Step, st: dict[str, Any]) -> list[Any]:
        """Elementy pętli: lista ze źródła (tabela kroku, pole tabeli, dane, parametr) albo liczby 1..N."""
        if step.loop_mode == "count":
            count = step.loop_count
            if step.loop_count_from:
                raw = self._resolve(step.loop_count_from, st)
                try:
                    count = int(float(str(raw).replace(",", ".").strip()))
                except ValueError:
                    raise DomainError(
                        "engine.loop",
                        f"Źródło liczby przejść nie dało liczby („{_clip_value(raw)}”).",
                    ) from None
            return list(range(1, max(0, min(count, step.loop_max)) + 1))
        kind = step.loop_items.partition(":")[0]
        found: Any
        if kind in ("step", "field"):
            found = self._rows(step.loop_items, st)
        else:
            found = self._resolve(step.loop_items, st)
            if isinstance(found, str) and found.strip().startswith("["):
                with contextlib.suppress(ValueError):
                    found = json.loads(found)
        if found in (None, ""):
            found = []
        if not isinstance(found, list):
            raise DomainError("engine.loop", f"Źródło „{step.loop_items}” nie zwróciło listy.")
        return found[: step.loop_max]

    @staticmethod
    def _loop_data(state: dict[str, Any]) -> dict[str, Any]:
        """Dane bieżącego przejścia pętli dla dalszych kroków: ``element``, ``numer``, ``indeks`` i ``liczba``."""
        items: list[Any] = state["items"]
        index = int(state["index"])
        data = {
            "element": items[index] if index < len(items) else None,
            "numer": index + 1,
            "indeks": index,
            "liczba": len(items),
        }
        if "hits" in state:
            hits, misses = int(state["hits"]), int(state["misses"])
            checked = hits + misses
            data.update(
                {
                    "zgodne": hits,
                    "niezgodne": misses,
                    "procent": round(100 * hits / checked) if checked else 0,
                    "wyniki": list(state["rows"]),
                }
            )
        return data

    def _loop_exit(self, spec: ProcessSpec, loop: Step) -> str | None:
        end = next((x for x in spec.steps if x.kind == "loop_end" and x.loop_of == loop.id), None)
        return _next_target(spec, end) if end is not None else None

    async def _at_loop(self, run_id: str, step: Step) -> bool:
        """Początek pętli: pierwsze wejście liczy elementy, każde kolejne (powrót z końca pętli) bierze następny."""
        failure = ""
        async with self.sessionmaker() as s:
            run, spec, st = await self._load(s, run_id)
            rec = await self._record(s, run, step)
            loops: dict[str, Any] = st.setdefault("loops", {})
            state = loops.get(step.id)
            if state is None:
                try:
                    items = self._loop_items(step, st)
                except DomainError as exc:
                    failure = exc.message
                else:
                    state = {"items": items, "index": 0}
                    loop_end = next(
                        (x for x in spec.steps if x.kind == "loop_end" and x.loop_of == step.id),
                        None,
                    )
                    if loop_end is not None and loop_end.loop_check is not None:
                        state.update({"hits": 0, "misses": 0, "rows": []})
            else:
                state["index"] = int(state["index"]) + 1
            if state is not None:
                n = len(state["items"])
                if int(state["index"]) >= n:  # pusta lista: od razu za pętlę
                    loops.pop(step.id, None)
                    st.setdefault("data", {})[step.id] = {**self._loop_data(state), "element": None}
                    output = "Lista jest pusta, pętla nie wykonała się ani razu."
                    target = self._loop_exit(spec, step)
                    left = next((x for x in spec.steps if x.loop_of == step.id), step)
                else:
                    loops[step.id] = state
                    st.setdefault("data", {})[step.id] = self._loop_data(state)
                    output = f"Przejście {int(state['index']) + 1} z {n}"
                    target = _next_target(spec, step)
                    left = step
                self._end_rec(rec, "done", output=output)
                _put_result(st, step, output)
                self._go(run, st, target, via=left.id)
                await s.commit()
                return True
            await s.commit()
            rec_id = rec.id
        return await self._fail_step(run_id, rec_id, step, failure)

    async def _at_loop_end(self, run_id: str, step: Step) -> bool:
        """Koniec przejścia pętli: powrót na początek albo wyjście za pętlę."""
        async with self.sessionmaker() as s:
            run, spec, st = await self._load(s, run_id)
            rec = await self._record(s, run, step)
            loop = spec.step(step.loop_of)
            state = (st.get("loops") or {}).get(step.loop_of)
            if loop is None or state is None:
                await s.commit()
                rec_id = rec.id
                failure = "Koniec pętli bez jej początku w tym przebiegu."
            else:
                rule = step.loop_check
                note = None
                if rule is not None:
                    state.setdefault("hits", 0)
                    state.setdefault("misses", 0)
                    state.setdefault("rows", [])
                    value = self._resolve(rule.source, st)
                    expected = (
                        _value_text(self._resolve(rule.value_from, st))
                        if rule.value_from
                        else rule.value
                    )
                    ok = structured.rule_matches(value, rule.op, expected)
                    state["hits" if ok else "misses"] = int(state["hits" if ok else "misses"]) + 1
                    element = state["items"][int(state["index"])]
                    row = (
                        {k: _value_text(v) for k, v in element.items()}
                        if isinstance(element, dict)
                        else {"element": _value_text(element)}
                    )
                    state["rows"].append(
                        {
                            "numer": int(state["index"]) + 1,
                            **row,
                            "wartosc": _value_text(value),
                            "oczekiwana": expected,
                            "zgodne": "tak" if ok else "nie",
                        }
                    )
                    note = "zgodne" if ok else "niezgodne"
                n = len(state["items"])
                last = int(state["index"]) + 1 >= n
                data = self._loop_data(state)
                st.setdefault("data", {})[loop.id] = data
                if last:
                    st["loops"].pop(loop.id, None)
                    target = _next_target(spec, step)
                    output = f"Pętla zakończona po {n} przejściach."
                else:
                    st["loops"][loop.id] = state
                    target = loop.id
                    output = f"Koniec przejścia {data['numer']} z {n}"
                if rule is not None:
                    output += f" Zgodne: {data['zgodne']}, niezgodne: {data['niezgodne']}."
                self._end_rec(rec, "done", output=output, note=note)
                _put_result(st, step, output)
                self._go(run, st, target)
                await s.commit()
                return True
        return await self._fail_step(run_id, rec_id, step, failure)

    @staticmethod
    def _loop_suffix(st: dict[str, Any]) -> str:
        """„ (2/5)” dla zadania człowieka w pętli (najbardziej wewnętrzna pętla), inaczej pusty tekst."""
        loops = st.get("loops") or {}
        if not loops:
            return ""
        state = list(loops.values())[-1]
        return f" ({int(state['index']) + 1}/{len(state['items'])})"

    async def _at_wait(self, run_id: str, step: Step) -> bool:
        async with self.sessionmaker() as s:
            run, spec, st = await self._load(s, run_id)
            pending = st.get("pending") or {}
            if pending.get("phase") == "wait":  # obudzony przez ``tick``
                rec = await s.get(StepRun, pending["record"])
                if rec is not None:
                    self._end_rec(rec, "done")
                n = int(st["rounds"].get(step.id, 0))
                rework = spec.outgoing(step.id, "rework")
                if rework and n < step.max_rounds:
                    st["rounds"][step.id] = n + 1
                    target: str | None = rework[0].target
                else:
                    target = _next_target(spec, step)
                run.wake_at = None
                self._go(run, st, target)
                await s.commit()
                return True
            rec = await self._record(s, run, step)
            rec.status = "waiting"
            st["pending"] = {"phase": "wait", "record": rec.id}
            run.state, run.status = st, "waiting_time"
            run.wake_at = world.now() + timedelta(minutes=step.wait_minutes)
            await s.commit()
        return False

    async def _at_manual(self, run_id: str, step: Step) -> bool:
        async with self.sessionmaker() as s:
            run, spec, st = await self._load(s, run_id)
            pending = st.get("pending") or {}
            if pending.get("phase") == "manual" and "response" in pending:
                resp = pending["response"]
                if resp.get("answers"):
                    output = await self._answers_text(s, step, resp["answers"])
                elif step.ack:
                    output = "Potwierdzono: zrobione."
                else:
                    output = summarize(step.form, resp.get("values", {}))
                records: dict[str, Any] = {}
                marks = provenance.answered(
                    step, st, resp.get("values") or {}, await self._offered(s, pending)
                )
                if "objects" in resp:
                    if not await self._hold_turn(s, run_id):
                        return False
                    try:
                        for f in _object_elements(step):
                            with objects.locks.writing(self._writer(run, st)):
                                records[f.key], text, read = await self._apply_object(
                                    s, run, st, f, resp
                                )
                            marks[f.key] = read.seen_by_human()
                            output = f"{output}\n\n{text}".strip()
                    except DomainError as exc:
                        await s.rollback()
                        detail = "; ".join(i.message for i in exc.issues[:5])
                        async with self.sessionmaker() as s2:
                            run2, _sp, st2 = await self._load(s2, run_id)
                            st2["pending"] = None
                            run2.state = st2
                            await s2.commit()
                        return await self._fail_step(
                            run_id,
                            pending["record"],
                            step,
                            f"Nie zapisano poprawek w obiekcie: {exc.message} {detail}".strip(),
                        )
                if resp.get("text"):
                    output += f"\n\nKomentarz: {resp['text']}"
                rec = await s.get(StepRun, pending["record"])
                if rec is not None:
                    self._end_rec(rec, "done", output=output)
                _put_result(st, step, output, fields=marks)
                st.setdefault("values", {})[step.id] = {**resp.get("values", {}), **records}
                self._go(run, st, _next_target(spec, step))
                await s.commit()
                return True
            rec = await self._record(s, run, step)
            try:
                if step.ack:
                    prefill: dict[str, Any] = {}
                else:
                    prefill, _undecided = await self._populate(s, run.id, st, step)
                    for f in _object_elements(step):
                        prefill[f.key] = await self._object_payload(s, st, f)
                targets = await _task_assignees(s, step, st, split=True)
            except _TableError as exc:
                await s.commit()
                return await self._fail_step(run_id, rec.id, step, str(exc))
            except DomainError as exc:
                await s.commit()
                return await self._fail_step(run_id, rec.id, step, exc.message)
            if not await self._still_open(s, run, rec):
                return False
            assistant = (
                None if step.ack else await self._task_assistant(s, run, spec, st, step, rec.id)
            )
            tasks = [
                await human.create(
                    s,
                    assistant=assistant,
                    owner_id=run.owner_id,
                    run_id=run.id,
                    step_id=step.id,
                    kind="ack" if step.ack else "manual",
                    title=f"{_task_text(step.title, st)}{self._loop_suffix(st)}",
                    body=_task_text(step.instructions, st),
                    form=None if step.ack else step.form,
                    prefill=prefill,
                    assignees=who,
                    notify=step.notify,
                )
                for who in targets
            ]
            rec.status = "waiting"
            st["pending"] = {"phase": "manual", "task": tasks[0].id, "record": rec.id}
            if len(tasks) > 1:
                st["pending"]["tasks"] = [t.id for t in tasks]
            run.state, run.status = st, "waiting_human"
            await s.commit()
        return False

    @staticmethod
    async def _offered(s: AsyncSession, pending: dict[str, Any]) -> dict[str, Any] | None:
        """Wartości, które formularz podpowiedział człowiekowi (do odróżnienia wpisanych od przyjętych)."""
        task = await s.get(human.HumanTask, pending["task"]) if pending.get("task") else None
        return task.prefill if task is not None else None

    @staticmethod
    async def _answers_text(s: AsyncSession, step: Step, answers: list[dict[str, Any]]) -> str:
        """Wynik kroku z osobnymi zadaniami: kto odpowiedział (albo czyje zadanie anulowano) i co wpisał."""
        ids = [a["by"] for a in answers if a.get("by")]
        rows = await s.execute(
            select(identity.User.id, identity.User.display_name).where(identity.User.id.in_(ids))
        )
        names = {uid: name for uid, name in rows.all()}
        lines = []
        for a in answers:
            who = names.get(a.get("by") or "", "?")
            if a.get("status") != "done":
                lines.append(f"- {who}: anulowane")
                continue
            parts = ["zrobione" if step.ack else "wypełnione"]
            if not step.ack and a.get("values"):
                parts.append(summarize(step.form, a["values"]).replace("\n", "; "))
            if a.get("text"):
                parts.append(f"komentarz: {a['text']}")
            lines.append(f"- {who}: {', '.join(parts)}")
        return f"Odpowiedzi ({len(answers)}):\n" + "\n".join(lines)

    @staticmethod
    async def _task_assistant(
        s: AsyncSession,
        run: ProcessRun,
        spec: ProcessSpec,
        st: dict[str, Any],
        step: Step,
        step_run_id: str,
    ) -> dict[str, Any] | None:
        """To, co proces już wie, dla agenta pomagającego przy zadaniu manualnym. Zadanie w torze agenta dostaje go
        od razu jako asystenta, przy pozostałych człowiek wybiera agenta sam."""
        if run.world_id:  # w próbie bez agenta
            return None
        done = [f"## {r['title']}\n{r['text']}" for r in st["results"]]
        context = "\n\n".join(x for x in [run.input or "", *done] if x)
        found: dict[str, Any] = {"taint": provenance.context(st).to_dict()}
        if len(context) > ASSISTANT_CONTEXT:  # całość agent doczyta przez ``task_read``
            parts = {"dane": ("Dane wejściowe procesu", run.input or "")}
            parts |= {f"wynik:{r['step']}": (r["title"], r["text"]) for r in st["results"]}
            parts = {k: v for k, v in parts.items() if v[1]}
            await excerpts.save(s, run.id, step_run_id, parts)
            found["excerpts"] = step_run_id
            listing = ", ".join(f'part="{k}" ({len(v[1])} znaków)' for k, v in parts.items())
            context = (
                f"{context[:ASSISTANT_CONTEXT]}\n…(skrócone: pokazano pierwsze {ASSISTANT_CONTEXT} z "
                f"{len(context)} znaków. Pełne treści czytaj narzędziem `task_read`: {listing})"
            )
        found["context"] = context
        pool = spec.pool(step.pool)
        if pool is None or pool.system or not pool.agent_id:
            return found
        try:
            agent = await agents.get(s, pool.agent_id)
        except DomainError:  # agent usunięty: zadanie zostaje bez asystenta
            return found
        avatar = agent.spec.get("avatar") or {}
        color = avatar.get("color") or "blue"
        return {**found, "agent_id": agent.id, "name": agent.name, "color": color}

    async def _object_records(
        self, s: AsyncSession, st: dict[str, Any], f: FormField, obj: Any
    ) -> tuple[list[Any], int]:
        """Rekordy elementu „Obiekt” dla tej instancji (z kroku odczytu albo według warunków) i liczba
        wszystkich, żeby człowiek i dalsze kroki wiedzieli, że widzą tylko część."""
        if f.records_from:
            ids = (st.get("records") or {}).get(f.records_from) or []
            found = []
            for record_id in ids[:OBJECT_ELEMENT_IDS]:
                with contextlib.suppress(DomainError):  # rekord usunięty w międzyczasie
                    found.append(await objects.records.get_record(s, obj, record_id))
            return found, len(found) + max(0, len(ids) - OBJECT_ELEMENT_IDS)

        def bind(c: Condition) -> Condition:
            value = self._resolve(c.value, st) if isinstance(c.value, str) else c.value
            if value in (None, ""):  # pusty warunek pokazałby cudze rekordy
                raise DomainError(
                    "engine.object_element",
                    f"Element „{f.label}”: brak wartości warunku dla pola „{c.field}”.",
                )
            return Condition(field=c.field, op=c.op, value=value)

        filters = filter_expr.map_conditions(f.filters, bind)
        rows, total = await objects.records.query_records(
            s, obj, filters=filters, limit=OBJECT_ELEMENT_MATCHES
        )
        if not rows:
            raise DomainError(
                "engine.object_element",
                f"Element „{f.label}”: w obiekcie „{obj.name}” nie ma rekordów spełniających warunki.",
            )
        return list(rows), total

    async def _object_payload(
        self, s: AsyncSession, st: dict[str, Any], f: FormField
    ) -> dict[str, Any]:
        """Pola, układ i rekordy obiektu dla człowieka (te same pola co formularz rekordu)."""
        obj = await objects.get_live(s, f.object_id)
        rows, total = await self._object_records(s, st, f, obj)
        definition = objects.to_dict(obj)
        return {
            "object_id": obj.id,
            "object": obj.name,
            "fields": [x for x in definition["fields"] if not x.get("hidden")],
            "sections": definition.get("sections") or [],
            "save": f.save,
            "editable": f.editable,
            "records": [{"id": r.id, "data": r.data} for r in rows],
            "total": total,
        }

    async def _apply_object(
        self,
        s: AsyncSession,
        run: ProcessRun,
        st: dict[str, Any],
        f: FormField,
        resp: dict[str, Any],
    ) -> tuple[list[dict[str, Any]], str, Mark]:
        """Poprawki człowieka: zapis w rekordach (gdy ``save``), audyt kto i co zmienił. Zwraca tabelę, opis
        i pochodzenie danych z tych rekordów."""
        obj = await objects.get_live(s, f.object_id)
        await self.check_usable(s, run, obj, "Obiekt")
        # element tylko do odczytu nie przyjmuje zmian od klienta
        edits: dict[str, Any] = (resp.get("objects") or {}).get(f.key) or {} if f.editable else {}
        actor = str(resp.get("by") or run.owner_id)
        rows, total = await self._object_records(s, st, f, obj)
        keys = [x["key"] for x in objects.to_dict(obj)["fields"] if not x.get("hidden")]
        table: list[dict[str, Any]] = []
        lines: list[str] = []
        for rec in rows:
            change = edits.get(rec.id) if isinstance(edits.get(rec.id), dict) else {}
            diff = {
                k: [rec.data.get(k), v]
                for k, v in (change or {}).items()
                if k in keys and v != rec.data.get(k)
            }
            data = {**rec.data, **{k: new for k, (_old, new) in diff.items()}}
            if diff and f.save:
                saved = await objects.records.update_record(
                    s, obj, rec.id, data, actor_id=actor, run_id=run.id
                )
                data = saved.data
            if diff and run.world_id is None:  # poprawka z próby nie trafia do historii rekordu
                audit.record(
                    s,
                    action="object_record.correct",
                    actor_type=audit.ActorType.USER,
                    actor_id=actor,
                    run_id=run.id,
                    target_type="object_record",
                    target_id=rec.id,
                    data={
                        "object_id": obj.id,
                        "saved": f.save,
                        "changes": redact({k: {"old": o, "new": n} for k, (o, n) in diff.items()}),
                    },
                )
            if diff:
                lines.append(
                    "; ".join(
                        f"{k}: {_value_text(o)} → {_value_text(n)}" for k, (o, n) in diff.items()
                    )
                )
            table.append({k: _value_text(v) for k, v in data.items() if k in keys})
        count = f"{len(table)} rekordów"
        if total > len(table):
            count = f"tylko {len(table)} z {total} rekordów, pozostałych tu nie ma"
        if not f.editable:
            head = f"Dane obiektu „{obj.name}” ({count}), tylko do wglądu"
        else:
            where = "zapisane w obiekcie" if f.save else "tylko w przebiegu"
            head = f"Sprawdzone dane obiektu „{obj.name}” ({count}), poprawki {where}: " + (
                " | ".join(lines) if lines else "brak"
            )
        read = await objects.records.origin(s, [r.id for r in rows])
        return table, f"{head}\n{forms.table_text(table)}" if table else head, read

    async def _populate(
        self, s: AsyncSession, run_id: str, st: dict[str, Any], step: Step
    ) -> tuple[dict[str, Any], list[str]]:
        """Wartości pól formularza podglądu z wyników poprzednich kroków; AI tylko tam, gdzie pole tego chce.
        Zwraca ``(wartości, klucze wymagające decyzji człowieka)`` — gdy nie ma pewności, pole zostaje puste."""
        records = {
            r.step_id: r
            for r in await s.scalars(
                select(StepRun).where(StepRun.run_id == run_id).order_by(StepRun.seq)
            )
        }
        results = {r["step"]: r["text"] for r in st["results"]}
        sections = [(r["title"], r["text"]) for r in st["results"]]
        whole = "\n\n".join(f"## {title}\n{text}" for title, text in sections)
        context, partial = whole, len(whole) > structured.AI_CONTEXT_CHARS
        if partial:  # krótka informacja może powstać ze skrótów, wartość pola już nie
            context = structured.fair_clip(sections, structured.AI_CONTEXT_CHARS)
        titles = {r["step"]: r["title"] for r in st["results"]}
        run = await s.get(ProcessRun, run_id)
        err = st.get("error") or {}
        system_values = {
            "error_message": str(err.get("message", "")),
            "error_step": str(err.get("title", "")),
            "process_name": run.name if run else "",
            "run_link": f"/runs/{run_id}",
            "started_at": run.created_at.isoformat() if run else "",
        }
        values: dict[str, Any] = {}
        for f in [x for x in step.form.all_fields() if x.is_input or (x.type == "info" and x.ai)]:
            raw = ""
            if (
                f.type == "info"
            ):  # tekst informacyjny „wygenerowany przez AI”: prompt to wymaganie dla AI
                await s.commit()  # przed AI: bez otwartego zapisu (blokada bazy)
                async with released():
                    answer = await self.runs.complete(
                        "Na podstawie wyników poprzednich kroków napisz krótką treść informacyjną dla człowieka "
                        "(Markdown, bez wstępu). Gdy nie masz podstaw, odpowiedz dokładnie: BRAK."
                        f"\nTytuł: {f.label}\nWymaganie: {f.prompt}\n\nWyniki kroków:\n{context}",
                        timeout=60.0,
                        purpose="process",
                        context_ref=run_id,
                        owner_id=run.owner_id if run else None,
                    )
                values[f.key] = "" if answer.strip().upper().startswith("BRAK") else answer.strip()
                if partial and values[f.key]:
                    values[f.key] += "\n\n" + PARTIAL_NOTE
                continue
            if f.source == "const" and f.type == "table":
                values[f.key] = [dict(row) for row in f.rows]  # tabela stała: wiersze z definicji
                continue
            handled, raw_value = self._structured_raw(f, st)
            if (
                handled
            ):  # dane strukturalne: zdarzenie, blok ``abpm-data`` kroku albo odpowiedź narzędzia
                values[f.key] = _typed(f, raw_value)
                continue
            if f.source == "const":
                raw = f.value
            elif f.source == "system":
                raw = system_values.get(f.part, "")
            elif f.source == "step" and f.part == "field":
                stored = (st.get("values") or {}).get(f.step, {}).get(f.field)
                if f.type == "table":
                    values[f.key] = stored if isinstance(stored, list) else []
                    continue
                raw = _value_text(stored)
            elif f.source == "step" and f.type == "table":
                rows = protocol.parse_table(results.get(f.step, ""))
                if rows is None and (why := protocol.table_over_limit(results.get(f.step, ""))):
                    raise _TableError(f"Pole „{f.label}”: {why}")
                if rows is None and f.required:
                    raise _TableError(f"Agent nie zwrócił poprawnej tabeli dla pola „{f.label}”.")
                values[f.key] = rows or []
                continue
            elif f.source == "step" and not f.ai:
                text = results.get(f.step, "")
                if f.part == "summary":
                    raw = protocol.strip_table(text)
                elif f.part == "link":
                    m = _URL.search(text)
                    raw = m.group(0) if m else ""
                else:
                    rec = records.get(f.step)
                    found = (
                        await artifacts.for_run(s, rec.agent_run_id)
                        if rec and rec.agent_run_id
                        else []
                    )
                    raw = found[0].location if found else ""
            if f.ai and f.source not in ("const", "system"):
                given = context
                if partial:  # AI dostaje wynik wskazanego kroku w całości albo nic, nigdy kawałek
                    own = f"## {titles.get(f.step, '')}\n{results.get(f.step, '')}"
                    if f.step in results and len(own) <= structured.AI_CONTEXT_CHARS:
                        given = own
                    elif step.kind == "publish":  # nikt nie uzupełni pola
                        raise structured.too_big(
                            f"Pole „{f.label}”: wyniki kroków są za duże dla AI",
                            len(whole),
                            structured.AI_CONTEXT_CHARS,
                        )
                    else:  # zostaje puste, człowiek zdecyduje
                        continue
                hint = f"\nWskazówka: {f.prompt}" if f.prompt else ""
                options = (
                    f"\nDozwolone wartości: {', '.join(o.label for o in f.options)}"
                    if f.options
                    else ""
                )
                await s.commit()  # przed AI: bez otwartego zapisu (blokada bazy)
                async with released():
                    answer = await self.runs.complete(
                        "Na podstawie wyników poprzednich kroków podaj wartość pola formularza. Odpowiedz samą "
                        f"wartością; gdy nie masz pewności, odpowiedz dokładnie: BRAK.\nPole: {f.label}{hint}{options}"
                        f"\n\nWyniki kroków:\n{given}",
                        timeout=60.0,
                        purpose="process",
                        context_ref=run_id,
                        owner_id=run.owner_id if run else None,
                    )
                raw = "" if answer.strip().upper().startswith("BRAK") else answer.strip()
            values[f.key] = _coerce(f, raw)
        undecided = [f.key for f in step.form.input_fields() if values.get(f.key) in (None, "", [])]
        return {k: v for k, v in values.items() if v not in (None, "", [])}, undecided

    @staticmethod
    def _structured_raw(f: FormField, st: dict[str, Any]) -> tuple[bool, Any]:
        """Wartość pola ze źródeł strukturalnych: ``source = input`` (zdarzenie), ``part = data`` i ``tool_response``."""
        if f.source == "input":
            params = st.get("params") or {}
            return True, params[f.path] if f.path in params else dig(st.get("event") or {}, f.path)
        if f.source == "step" and f.part == "data":
            return True, structured.data_value(st, f.step, f.path)
        if f.source == "step" and f.part == "tool_response":
            return True, structured.tool_value(st, f.step, f.operation, f.path)
        return False, None

    async def _at_publish(self, run_id: str, step: Step) -> bool:
        """„Publikuj wynik”: zapisuje wynik z formularza kroku do „Wyników zadań” i idzie dalej bez czekania na człowieka."""
        failure = ""
        async with self.sessionmaker() as s:
            run, spec, st = await self._load(s, run_id)
            rec = await self._record(s, run, step)
            first_rec = rec.id
            try:
                values, _undecided = await self._populate(s, run.id, st, step)
                if not await self._still_open(s, run, rec):
                    return False
                subject, status, search = await self._publish_meta(s, st, step)
                if not status:
                    status = _status_from_form(step, values)
                published = None
                if run.world_id is None:  # w bliźniaku wynik nie trafia do „Wyników zadań”
                    published = await human.record_result(
                        s,
                        owner_id=run.owner_id,
                        run_id=run.id,
                        step_id=step.id,
                        process_name=run.name,
                        title=step.title,
                        form=step.form,
                        values=values,
                        step_titles={x.id: x.title for x in spec.steps},
                        prefill=values,
                        subject=subject,
                        status=status,
                        search=search,
                        update=step.result_update,
                        missing=step.result_missing,
                    )
            except (_TableError, DomainError) as exc:
                await s.rollback()
                failure = exc.message if isinstance(exc, DomainError) else str(exc)
            else:
                output = f"Opublikowano wynik: {step.title}" + (f" ({status})" if status else "")
                if published is None:
                    output += "\n\nPróba w bliźniaku: wynik nie został zapisany w „Wynikach zadań”."
                self._end_rec(rec, "done", output=output)
                _put_result(st, step, output)
                self._go(run, st, _next_target(spec, step))
                await s.commit()
                if published is not None:
                    await self._spawn_digest(
                        published.id, run.name, step, values, status, subject, run.owner_id
                    )
                return True
        async with self.sessionmaker() as s:
            run, _spec, _st = await self._load(s, run_id)
            rec = await s.get(StepRun, first_rec) or await self._record(s, run, step)
            await s.commit()
            rec_id = rec.id
        return await self._fail_step(run_id, rec_id, step, failure)

    async def _publish_meta(
        self, s: AsyncSession, st: dict[str, Any], step: Step
    ) -> tuple[dict[str, str] | None, str, list[str]]:
        """Powiązanie wyniku z biznesem: rekord obiektu (``object_id`` + ``record_key`` = ``result_subject``), status
        i teksty do wyszukiwania."""
        subject: dict[str, str] | None = None
        if step.object_id and step.record_key and step.result_subject:
            value = _value_text(self._resolve(step.result_subject, st)).strip()
            if value:
                obj = await objects.get_live(s, step.object_id)
                subject = {
                    "object_id": obj.id,
                    "object": obj.name,
                    "key": step.record_key,
                    "value": value[:200],
                }
        status = (
            _value_text(self._resolve(step.result_status, st)).strip()[:60]
            if step.result_status
            else ""
        )
        search = [
            text
            for expr in step.result_search
            if (text := _value_text(self._resolve(expr, st)).strip())
        ]
        return subject, status, search

    async def _at_review(self, run_id: str, step: Step) -> bool:
        async with self.sessionmaker() as s:
            run, spec, st = await self._load(s, run_id)
            pending = st.get("pending") or {}
            if pending.get("phase") == "review" and "response" in pending:
                resp = pending["response"]
                rec = await s.get(StepRun, pending["record"])
                if resp.get("decision") == "reject":
                    if rec is not None:
                        self._end_rec(rec, "rejected", note=resp.get("text", ""))
                    reason = resp.get("text", "")
                    extra = [
                        f"- {f.label}: {_show_value(resp['values'][f.key])}"
                        for f in step.form.input_fields()
                        if f.key in (resp.get("values") or {})
                    ]
                    info = "\n".join(extra)
                    notes = f"{reason}\n\nInformacje od człowieka:\n{info}" if extra else reason
                    rework = spec.outgoing(step.id, "rework")
                    n = int(st["rounds"].get(step.id, 0))
                    if rework and n < step.max_rounds:
                        st["rounds"][step.id] = n + 1
                        st["notes"][rework[0].target] = notes
                        st["pending"] = None
                        self._go(run, st, rework[0].target)
                        await s.commit()
                        return True
                    st["pending"] = None
                    run.state = st
                    await s.commit()
                    return await self._fail_step(
                        run_id, None, step, f"Człowiek odrzucił dane: {reason}"
                    )
                output = summarize(step.form, resp.get("values", {}))
                if resp.get("text"):
                    output += f"\n\nKomentarz: {resp['text']}"
                if rec is not None:
                    self._end_rec(rec, "done", output=output)
                offered = await self._offered(s, pending)
                marks = provenance.answered(step, st, resp.get("values") or {}, offered)
                _put_result(st, step, output, fields=marks)
                st.setdefault("values", {})[step.id] = resp.get("values", {})
                recorded = None
                if not step.form.empty and run.world_id is None:
                    recorded = await human.record_result(
                        s,
                        owner_id=run.owner_id,
                        run_id=run.id,
                        step_id=step.id,
                        process_name=run.name,
                        title=step.title,
                        form=step.form,
                        values=resp.get("values", {}),
                        step_titles={x.id: x.title for x in spec.steps},
                        prefill=(await human.get(s, pending["task"])).prefill
                        if pending.get("task")
                        else None,
                    )
                self._go(run, st, _next_target(spec, step))
                await s.commit()
                if recorded is not None:
                    await self._spawn_digest(
                        recorded.id, run.name, step, resp.get("values", {}), "", None, run.owner_id
                    )
                return True
            rec = await self._record(s, run, step)
            try:
                prefill, undecided = await self._populate(s, run.id, st, step)
                targets = await _task_assignees(s, step, st, split=False)
            except _TableError as exc:
                await s.commit()
                return await self._fail_step(run_id, rec.id, step, str(exc))
            except DomainError as exc:
                await s.commit()
                return await self._fail_step(run_id, rec.id, step, exc.message)
            if not await self._still_open(s, run, rec):
                return False
            task = await human.create(
                s,
                owner_id=run.owner_id,
                run_id=run.id,
                step_id=step.id,
                kind="review",
                title=step.title,
                body=step.instructions,
                form=step.form,
                prefill=prefill,
                undecided=undecided,
                allow_reject=step.allow_reject,
                assignees=targets[0],
                notify=step.notify,
            )
            rec.status = "waiting"
            st["pending"] = {"phase": "review", "task": task.id, "record": rec.id}
            run.state, run.status = st, "waiting_human"
            await s.commit()
        return False

    async def _notify_parent(self, run_id: str) -> None:
        """Podproces się skończył: obudź krok nadrzędny, który na niego czeka."""
        async with self.sessionmaker() as s:
            child = await s.get(ProcessRun, run_id)
            parent_ref = (child.state or {}).get("parent") if child else None
            if child is None or not parent_ref or child.status in OPEN_STATUSES:
                return
            if parent_ref.get("branch"):
                parent_id = parent_ref["run"]
                if not await self._recheck(parent_id):
                    return
                self.spawn(parent_id)
                return
            parent = await s.get(ProcessRun, parent_ref["run"])
            if parent is None or parent.status != "waiting_time":
                return
            st = copy.deepcopy(parent.state)
            pending = st.get("pending") or {}
            if pending.get("phase") != "sub" or pending.get("child") != child.id:
                return
            pending["response"] = {"status": child.status, "error": child.error}
            st["pending"] = pending
            parent.state, parent.status, parent.wake_at = st, "running", None
            await s.commit()
        self.spawn(parent_ref["run"])

    async def _subprocess_values(
        self,
        s: AsyncSession,
        run: ProcessRun,
        spec: ProcessSpec,
        st: dict[str, Any],
        step: Step,
        context: list[str],
    ) -> dict[str, Any] | None:
        """Wartości parametrów podprocesu: źródła z ``param_map``, a resztę (``ask:`` i przy poleceniu
        ``param_prompt`` brakujące pola) buduje AI według schematu ``inputs`` podprocesu i opisów pól.
        Wynik sprawdza ``_create`` (walidacja parametrów podprocesu)."""
        if not step.param_map and not step.param_prompt.strip():
            return None
        target = await processes.get(s, step.process_id or "")
        child = await processes.published_spec(s, target)
        fields = {f.key: f for f in child.inputs.input_fields()}
        values: dict[str, Any] = {}
        asks: dict[str, str] = {}
        #: pola rekordu podawane osobno (``parametr.pole_obiektu``): parametr → {pole: wartość}
        records: dict[str, dict[str, Any]] = {}
        for key, expr in step.param_map.items():
            base, _, column = key.partition(".")
            if column and base in fields and fields[base].type == "record" and expr.strip():
                if expr.startswith(ASK_PREFIX):
                    asks[key] = expr[len(ASK_PREFIX) :].strip()
                else:
                    records.setdefault(base, {})[column] = self._resolve(expr, st)
                continue
            if key not in fields or not expr.strip():
                continue
            if expr.startswith(ASK_PREFIX):
                asks[key] = expr[len(ASK_PREFIX) :].strip()
            else:
                values[key] = self._resolve(expr, st)
        if step.param_prompt.strip():
            mapped = {*values, *records, *(k.split(".")[0] for k in asks)}
            asks.update({k: "" for k in fields if k not in mapped})
        if not asks:
            return {**values, **records}
        lines = []
        for k, hint in asks.items():
            base, _, column = k.partition(".")
            f = fields[base]
            if f.type == "record":
                obj = await objects.get_live(s, f.object_id)
                columns = ", ".join(
                    _describe_column(c)
                    for c in obj.fields
                    if not c.get("hidden")
                    and c["type"] != "file"
                    and (not column or c["key"] == column)
                )
                about = (
                    f"- {k}: pole obiektu {columns}"
                    if column
                    else f"- {k}: {f.label} (id istniejącego rekordu obiektu „{obj.name}” albo obiekt JSON "
                    f"nowego rekordu z polami: {columns})"
                )
            else:
                about = (
                    f"- {k}: {f.label} (typ {f.type}"
                    f"{', wymagane' if f.required else ''}"
                    f"{', jedna z: ' + ', '.join(o.key for o in f.options) if f.options else ''})"
                    f"{': ' + f.help if f.help else ''}"
                )
            lines.append(about + (f". Wskazówka: {hint}" if hint else ""))
        schema = "\n".join(lines)
        # wykonawca: agent toru poprzedniego kroku (jego rola jako kontekst), bez niego domyślny model
        role = ""
        prev = next(
            (x for r in reversed(st["results"]) if (x := spec.step(r["step"])) is not None), None
        )
        prev_pool = spec.pool(prev.pool) if prev else None
        if prev_pool and prev_pool.agent_id:
            with contextlib.suppress(DomainError):
                agent = await agents.get(s, prev_pool.agent_id)
                role = f"Jesteś agentem „{agent.name}”. "
        prompt = (
            f"{role}Zbuduj wartości parametrów dla procesu „{child.name}”. Odpowiedz samym obiektem JSON "
            "z kluczami jak niżej (bez wstępu). Wartości bierz z danych poniżej, nie zmyślaj, "
            "a gdy wartości nie ma, pomiń klucz.\n\n"
            f"Parametry:\n{schema}\n\n"
            f"Polecenie: {step.param_prompt.strip() or 'uzupełnij parametry według wskazówek'}\n\n"
            f"Dane z przebiegu:\n{_whole_context(context)}"
        )
        await s.commit()  # przed AI: bez otwartego zapisu (blokada bazy)
        async with released():
            answer = await self.runs.complete(
                prompt,
                timeout=90.0,
                purpose="process",
                context_ref=run.id,
                owner_id=run.owner_id,
            )
        built = _json_object(answer)
        if not isinstance(built, dict):
            raise DomainError(
                "engine.subprocess_params",
                "AI nie zbudowała parametrów podprocesu. Popraw polecenie albo podaj źródła parametrów.",
            )
        for k, v in built.items():
            if k not in asks:
                continue
            base, _, column = k.partition(".")
            if column:
                records.setdefault(base, {})[column] = v
            else:
                values[k] = v
        return {**values, **records}

    async def _at_subprocess(self, run_id: str, step: Step) -> bool:
        async with self.sessionmaker() as s:
            run, spec, st = await self._load(s, run_id)
            pending = st.get("pending") or {}
            if pending.get("phase") == "sub":
                child = await s.get(ProcessRun, pending["child"])
                resp = pending.get("response")
                if resp is None and child is not None and child.status not in OPEN_STATUSES:
                    resp = {"status": child.status, "error": child.error}  # powiadomienie przepadło
                deadline = (
                    datetime.fromisoformat(pending["deadline"]) if pending.get("deadline") else None
                )
                if deadline is not None and deadline.tzinfo is None:
                    deadline = deadline.replace(tzinfo=UTC)
                if resp is None and (deadline is None or world.now() < deadline):
                    # obudzony za wcześnie albo bez limitu czasu — czekaj dalej
                    run.status, run.wake_at = "waiting_time", deadline
                    await s.commit()
                    return False
                rec_id = pending["record"]
                if resp is not None and resp["status"] == "succeeded":
                    results = (child.state or {}).get("results", []) if child else []
                    output = next(
                        (r["text"] for r in reversed(results) if r["step"] != "_error"), ""
                    )
                    rec = await s.get(StepRun, rec_id)
                    if rec is not None:
                        self._end_rec(rec, "done", output=output)
                    _put_result(
                        st, step, output, provenance.outcome(child.state if child else None)
                    )
                    self._go(run, st, _next_target(spec, step))
                    await s.commit()
                    return True
                if resp is None:
                    message = "Podproces nie zakończył się w wyznaczonym czasie."
                    stray = pending["child"]
                else:
                    message = (
                        "Podproces zakończył się niepowodzeniem: "
                        f"{resp.get('error') or resp['status']}"
                    )
                    stray = ""
                st["pending"] = None
                run.state = st
                await s.commit()
                if stray:
                    await self.cancel(s, system_actor(run.owner_id), stray)
                return await self._fail_step(run_id, rec_id, step, message)
            rec = await self._record(s, run, step)
            lineage = [*(st.get("lineage") or []), run.process_id]
            if not step.process_id:
                await s.commit()
                return await self._fail_step(run_id, rec.id, step, "Krok nie ma wybranego procesu.")
            if step.process_id in lineage:
                await s.commit()
                return await self._fail_step(
                    run_id,
                    rec.id,
                    step,
                    "Proces nie może uruchamiać samego siebie ani procesu nadrzędnego.",
                )
            lines = [step.instructions.strip()] if step.instructions.strip() else []
            for name, source in step.input_map.items():
                prev = next((r["text"] for r in st["results"] if r["step"] == source), "")
                lines.append(f"{name}: {prev}")
            if not step.input_map and st["results"]:
                lines.append(st["results"][-1]["text"])
            if (
                st.get("event") is not None
            ):  # agenci podprocesu widzą te same dane zdarzenia co rodzic
                body = json.dumps(st["event"], ensure_ascii=False, indent=2)
                lines.append("Dane zdarzenia:\n\n" + body)
            try:
                values = await self._subprocess_values(s, run, spec, st, step, lines)
                if not await self._still_open(s, run, rec):
                    return False
                child = await self._create(
                    s,
                    system_actor(run.owner_id),
                    step.process_id,
                    "\n\n".join(lines),
                    parent={"run": run.id, "step": step.id, "lineage": lineage},
                    values=values,
                    source={
                        "kind": "subprocess",
                        "label": run.name,
                        "origin": provenance.subprocess_params(step, st).to_dict(),
                    },
                )
                child.state = provenance.widen_input(child.state, provenance.context(st))
                if (
                    st.get("event") is not None
                ):  # podproces czyta te same dane zdarzenia (``input:a.b``)
                    child.state = {**child.state, "event": st["event"]}
                if st.get("tx"):
                    child.state = {**child.state, "tx": st["tx"]}
            except DomainError as exc:
                await s.commit()
                return await self._fail_step(run_id, rec.id, step, exc.message)
            deadline = (
                world.now() + timedelta(minutes=step.timeout_minutes)
                if step.timeout_minutes is not None
                else None
            )
            rec.status, rec.note = "waiting", f"Podproces: {child.id}"
            st["pending"] = {
                "phase": "sub",
                "child": child.id,
                "record": rec.id,
                "deadline": deadline.isoformat() if deadline else None,
            }
            run.state, run.status, run.wake_at = st, "waiting_time", deadline
            await s.commit()
        self._launch(child)
        return False

    def _rule_holds(
        self, spec: ProcessSpec, rule: Rule, st: dict[str, Any], seen: dict[str, str]
    ) -> bool:
        """Warunek z danych. ``seen`` zbiera sprawdzone wartości do zapisu w kroku."""
        value = self._resolve(rule.source, st)
        seen[_source_name(spec, rule.source)] = _clip_value(value)
        expected = (
            _value_text(self._resolve(rule.value_from, st)) if rule.value_from else rule.value
        )
        return structured.rule_matches(value, rule.op, expected)

    async def _at_data_gate(self, run_id: str, step: Step) -> bool:
        """Bramka z warunkami z danych: bez agenta, pierwsza pasująca gałąź, inaczej „w pozostałych przypadkach”."""
        async with self.sessionmaker() as s:
            run, spec, st = await self._load(s, run_id)
            if run.status != "running":
                return False
            rec = await self._record(s, run, step)
            edges = spec.outgoing(step.id, "next")
            seen: dict[str, str] = {}
            chosen = None
            try:
                for edge in edges:
                    if edge.when is None:
                        continue
                    if self._rule_holds(spec, edge.when, st, seen):
                        chosen = edge
                        break
            except DomainError as exc:
                rec_id = rec.id
                await s.commit()
                return await self._fail_step(run_id, rec_id, step, exc.message)
            chosen = chosen or next((e for e in edges if not e.when and not e.condition), None)
            output = "\n".join(f"{name}: {value}" for name, value in seen.items())
            if chosen is None:
                rec.output = output
                rec_id = rec.id
                await s.commit()
            else:
                label = (
                    _rule_label(spec, chosen.when) if chosen.when else "w pozostałych przypadkach"
                )
                self._end_rec(rec, "done", output=output, note=label)
                self._go(run, st, chosen.target)
                await s.commit()
                return True
        return await self._fail_step(run_id, rec_id, step, MESSAGES["no_rule"])

    async def _at_gate(self, run_id: str, step: Step) -> bool:
        async with self.sessionmaker() as s:
            run, spec, st = await self._load(s, run_id)
            pool = spec.pool(step.pool)
            agent_id = (pool.agent_id if pool else None) or next(iter(spec.agent_ids()), None)
            owner_id, process_name, results = run.owner_id, spec.name, list(st["results"])
            rec = await self._record(s, run, step)
            rec_id = rec.id
            edges = spec.outgoing(step.id, "next")
            branches = [e for e in edges if e.condition]
            default = next((e for e in edges if not e.condition), None)
            reader = await self._reader(s, agent_id, None)
            prompt = protocol.gate_prompt(
                process=process_name,
                question=step.instructions,
                results=results,
                options=[e.condition for e in branches],
                default=default is not None,
                reader=reader,
            )
            if reader is not None:
                await excerpts.save(s, run_id, rec_id, reader.parts)
            await s.commit()
        if agent_id is None:
            return await self._fail_step(run_id, rec_id, step, MESSAGES["no_agent"])
        done, error = await self._call_agent(run_id, rec_id, agent_id, prompt, owner_id=owner_id)
        if error or done is None:
            return await self._fail_step(run_id, rec_id, step, error)
        pick = protocol.pick_number(done.result_text or "", len(branches), default is not None)
        chosen = default if pick in (None, 0) else branches[pick - 1]
        if chosen is None:
            return await self._fail_step(run_id, rec_id, step, MESSAGES["no_branch"])
        async with self.sessionmaker() as s:
            run, _spec, st = await self._load(s, run_id)
            if run.status != "running":
                return False
            gate_rec = await s.get(StepRun, rec_id)
            label = chosen.condition or "w pozostałych przypadkach"
            if gate_rec is not None:
                self._end_rec(gate_rec, "done", output=(done.result_text or "").strip(), note=label)
            self._go(run, st, chosen.target)
            await s.commit()
        return True

    async def _at_task(self, run_id: str, step: Step) -> bool:
        answer = await self._taint_answer(run_id)
        if answer is not None and not answer["approved"]:
            return await self._fail_step(run_id, answer["record"], step, answer["message"])
        async with self.sessionmaker() as s:
            run, spec, st = await self._load(s, run_id)
            pending = st.get("pending") or {}
            pool = spec.pool(step.pool)
            agent_id = pool.agent_id if pool else None
            owner_id = run.owner_id
            if pending.get("phase") == "approval" and "response" in pending:
                return await self._approval_done(s, run, spec, step, st)
            asked = 0
            session_id: str | None = None
            workdir: str | None = None
            resume = False
            reader: protocol.Excerpts | None = None
            #: świeże wejście bez uwag i wymagań wobec odpowiedzi, które spełnia tylko agent
            simple = False
            if answer is not None:
                rec = await s.get(StepRun, answer["record"])
                prompt = TAINT_APPROVED
                asked = int(answer.get("asked", 0))
                session_id, workdir, resume = answer.get("session"), answer.get("workdir"), True
            elif pending.get("phase") == "question" and "response" in pending:
                rec = await s.get(StepRun, pending["record"])
                answer = pending["response"].get("text", "")
                prompt = f"Odpowiedź człowieka na Twoje pytanie:\n{answer}\n\nDokończ krok."
                asked = int(pending.get("asked", 1))
                session_id, workdir, resume = pending.get("session"), pending.get("workdir"), True
            else:
                rec = None
                notes = str(st["notes"].pop(step.id, ""))
                full = step.id in st.get("full_scope", [])
                simple = not (
                    notes
                    or full
                    or _table_columns(spec, step.id)
                    or _direct_result(spec, st, step.id)
                )
                reader = await self._reader(s, agent_id, None if full else step.scope)
                prompt = protocol.step_prompt(
                    process=spec.name,
                    title=step.title,
                    focus=step.instructions,
                    input_text=run.input,
                    results=[r for r in st["results"] if r["step"] != step.id],
                    previous=_previous(st, step),
                    notes=notes,
                    can_ask=step.ask_human,
                    reviewer=bool(spec.outgoing(step.id, "rework")) and not step.approval,
                    table_columns=_table_columns(spec, step.id),
                    direct=_direct_result(spec, st, step.id),
                    scoped=step.scope is not None and not full,
                    reader=reader,
                )
            cont = st.pop("resume", None)
            if cont is not None:  # wznowienie po restarcie / ręczne „Wznów”
                simple = False
                workdir = cont.get("workdir") or workdir
                if cont.get("resume"):
                    session_id, resume = cont.get("session"), True
                    prompt = RESUME_PROMPT
                    reader = None  # sesja ma już pierwsze polecenie i jego skrócone części
                else:
                    prompt = f"{prompt}\n\n{RESUME_PROMPT}"
            if rec is None:
                rec = await self._record(s, run, step)
            rec.status = "running"
            rec_id = rec.id
            if reader is not None:
                await excerpts.save(s, run.id, rec_id, reader.parts)
            st["pending"] = {"phase": "agent", "record": rec_id, "asked": asked}
            run.state = st
            await s.commit()
        if agent_id is None:
            return await self._fail_step(run_id, rec_id, step, "To zadanie nie ma agenta.")
        if simple and self.step_program is not None:
            async with released():
                solved = await self.step_program(run_id, step.id, agent_id)
            if solved is not None:
                return await self._program_result(run_id, rec_id, step, *solved)
        done, error = await self._call_agent(
            run_id,
            rec_id,
            agent_id,
            prompt,
            owner_id=owner_id,
            session_id=session_id,
            workdir=workdir,
            resume=resume,
        )
        if error or done is None:
            return await self._fail_step(run_id, rec_id, step, error)
        if step.scope is not None:
            missing = protocol.split_marker(done.result_text or "", "BRAK_NARZEDZI")[1]
            if missing is not None and step.scope_fallback and await self._widen(run_id, step.id):
                done, error = await self._call_agent(
                    run_id,
                    rec_id,
                    agent_id,
                    FULL_SCOPE_PROMPT,
                    owner_id=owner_id,
                    session_id=done.session_id,
                    workdir=done.workdir,
                    resume=True,
                )
                if error or done is None:
                    return await self._fail_step(run_id, rec_id, step, error)
                missing = protocol.split_marker(done.result_text or "", "BRAK_NARZEDZI")[1]
            if missing is not None:
                reason = f"Agentowi brakuje narzędzi do tego kroku: {missing or 'nie podał jakich'}"
                return await self._fail_step(run_id, rec_id, step, reason[:2000])
        holds = await self._step_holds(run_id, step.id)
        if holds is None:
            return await self._fail_step(run_id, rec_id, step, TAINT_UNCHECKED)
        if holds:
            kept = {"asked": asked, "session": done.session_id, "workdir": done.workdir}
            return await self._ask_taint(run_id, rec_id, step, holds, kept)
        return await self._task_result(run_id, rec_id, step, done, asked)

    async def _program_result(
        self, run_id: str, rec_id: str, step: Step, data: dict[str, Any], text: str
    ) -> bool:
        """Wynik z programu kompilatora zapisany jak wynik agenta. Pochodzenie: wszystko, co przebieg widział."""
        text = redact_text(text)
        async with self.sessionmaker() as s:
            run, spec, st = await self._load(s, run_id)
            if run.status != "running":
                return False
            rec = await s.get(StepRun, rec_id)
            assert rec is not None
            st.setdefault("data", {})[step.id] = data
            _put_result(st, step, text, provenance.context(st))
            if not (full := _state_error(st)):
                self._end_rec(
                    rec, "done", output=text, note="Wykonane programem kompilatora, bez agenta."
                )
                self._go(run, st, _next_target(spec, step))
                await s.commit()
                return True
        return await self._fail_step(run_id, rec_id, step, full)

    async def _widen(self, run_id: str, step_id: str) -> bool:
        """Zdejmuje zawężenie narzędzi kroku w tym przebiegu; False = już zdjęte albo przebieg nie pracuje."""
        async with self.sessionmaker() as s:
            run = await s.get(ProcessRun, run_id)
            if run is None or run.status != "running":
                return False
            st = copy.deepcopy(run.state)
            wide = st.get("full_scope", [])
            if step_id in wide:
                return False
            st["full_scope"] = [*wide, step_id]
            run.state = st
            await s.commit()
        return True

    async def _task_result(
        self,
        run_id: str,
        rec_id: str,
        step: Step,
        done: AgentRun,
        asked: int,
    ) -> bool:
        text = (done.result_text or "").strip()
        async with self.sessionmaker() as s:
            run, spec, st = await self._load(s, run_id)
            if run.status != "running":
                return False  # przerwany w trakcie pracy agenta
            rec = await s.get(StepRun, rec_id)
            assert rec is not None
            question: str | None = None
            if step.ask_human and asked < protocol.MAX_QUESTIONS:
                text, question = protocol.split_marker(text, "PYTANIE")
            if question:
                task = await human.create(
                    s,
                    owner_id=run.owner_id,
                    run_id=run.id,
                    step_id=step.id,
                    kind="question",
                    title=step.title,
                    body=question,
                )
                rec.status, rec.output = "waiting", text
                st["pending"] = {
                    "phase": "question",
                    "task": task.id,
                    "record": rec.id,
                    "asked": asked + 1,
                    "session": done.session_id,
                    "workdir": done.workdir,
                }
                run.state, run.status = st, "waiting_human"
                await s.commit()
                return False
            reviewer = bool(spec.outgoing(step.id, "rework")) and not step.approval
            verdict: str | None = None
            if reviewer:
                text, verdict = protocol.split_marker(text, "WERDYKT")
            data = structured.parse_data(text)
            if data is not None:
                st.setdefault("data", {})[step.id] = data
            text = structured.strip_data(text)
            tools = await structured.collect_tools(s, done.id)
            if tools:
                st.setdefault("tools", {})[step.id] = tools
            _put_result(st, step, text, agent_provenance.of_run(done))
            if full := _state_error(st):
                await s.rollback()
                return await self._fail_step(run_id, rec_id, step, full)
            if reviewer and protocol.rejected(verdict):
                return await self._reject(s, run, spec, step, st, rec, text, verdict or "")
            if step.approval:
                return await self._ask_approval(s, run, step, st, rec, text)
            note = verdict or ""
            if step.scope is not None and step.id in st.get("full_scope", []):
                note = f"{note}\nZakres narzędzi kroku nie wystarczył, agent pracował z pełnym zakresem.".strip()
            self._end_rec(rec, "done", output=text, note=note)
            for hook in self.task_hooks:
                hook(s, run, step.id, st, done.id, done.tokens)
            self._go(run, st, _next_target(spec, step))
            await s.commit()
            return True

    async def _ask_approval(
        self,
        s: AsyncSession,
        run: ProcessRun,
        step: Step,
        st: dict[str, Any],
        rec: StepRun,
        output: str,
        *,
        final: bool = False,
        body: str | None = None,
    ) -> bool:
        task = await human.create(
            s,
            owner_id=run.owner_id,
            run_id=run.id,
            step_id=step.id,
            kind="approval",
            title=step.title,
            body=body if body is not None else output,
            final=final,
        )
        rec.status, rec.output = "waiting", output
        st["pending"] = {
            "phase": "approval",
            "task": task.id,
            "record": rec.id,
            "final": final,
            "output": output,
        }
        run.state, run.status = st, "waiting_human"
        await s.commit()
        return False

    async def _approval_done(
        self, s: AsyncSession, run: ProcessRun, spec: ProcessSpec, step: Step, st: dict[str, Any]
    ) -> bool:
        pending = st["pending"]
        resp = pending["response"]
        rec = await s.get(StepRun, pending["record"])
        assert rec is not None
        output = pending.get("output", "")
        if resp.get("decision") == "approve":
            self._end_rec(rec, "done", output=output, note=resp.get("text") or "Zaakceptowane")
            provenance.confirm(st, step)
            self._go(run, st, _next_target(spec, step))
            await s.commit()
            return True
        if pending.get("final"):
            self._end_rec(rec, "rejected", output=output, note=resp.get("text") or "")
            await self._finish(s, run, "failed", MESSAGES["stopped"])
            await s.commit()
            return False
        return await self._reject(s, run, spec, step, st, rec, output, resp.get("text", ""))

    async def _reject(
        self,
        s: AsyncSession,
        run: ProcessRun,
        spec: ProcessSpec,
        step: Step,
        st: dict[str, Any],
        rec: StepRun,
        output: str,
        notes: str,
    ) -> bool:
        """Odrzucony wynik: poprawka (droga „gdy odrzucone” albo to samo zadanie) lub — po limicie — decyzja człowieka."""
        n = int(st["rounds"].get(step.id, 0)) + 1
        st["rounds"][step.id] = n
        self._end_rec(rec, "rejected", output=output, note=notes)
        if n > step.max_rounds:
            rec2 = await self._record(s, run, step)
            body = (
                f"Limit poprawek ({step.max_rounds}) został wyczerpany. Zaakceptuj ostatni wynik "
                f"albo zatrzymaj proces.\n\nOstatnie uwagi:\n{notes or '—'}\n\nOstatni wynik:\n{output}"
            )
            return await self._ask_approval(s, run, step, st, rec2, output, final=True, body=body)
        rework = spec.outgoing(step.id, "rework")
        target = rework[0].target if rework else step.id
        st["notes"][target] = notes
        self._go(run, st, target)
        await s.commit()
        return True


def to_dict(run: ProcessRun, current_title: str | None = None) -> dict[str, Any]:
    return {
        "id": run.id,
        "process_id": run.process_id,
        "process_version": run.process_version,
        "parent_run_id": run.parent_run_id,
        "branch_name": run.branch_name,
        #: przebieg stoi przed linią punktu kontrolnego i czeka na pozostałe gałęzie
        "waiting_checkpoint": ((run.state or {}).get("pending") or {}).get("phase")
        == checkpoints.WAITING,
        #: przebieg czeka na rekord zablokowany przez inny przebieg
        "waiting_lock": ((run.state or {}).get("lock_wait") or {}).get("holder"),
        #: krok czeka na skutek w poczekalni (A41)
        "waiting_effect": ((run.state or {}).get("pending") or {}).get("phase") == HOLD_PHASE,
        "name": run.name,
        "status": run.status,
        "current_step": run.current_step,
        "current_title": current_title,
        "input": run.input,
        "summary": run.summary,
        "source": (run.state or {}).get("source") or {"kind": "manual", "label": ""},
        "error": run.error,
        #: sprawa asystenta napraw czekająca na decyzję człowieka (``{"case": id}``)
        "repair": (run.state or {}).get("repair"),
        "wake_at": run.wake_at.isoformat() if run.wake_at else None,
        "created_at": run.created_at.isoformat(),
        "finished_at": run.finished_at.isoformat() if run.finished_at else None,
    }


def _current_title(run: ProcessRun) -> str | None:
    step = ProcessSpec.model_validate(run.spec).step(run.current_step or "")
    return step.title if step else None


async def list_runs(
    s: AsyncSession,
    process_id: str | None = None,
    *,
    statuses: list[str] | None = None,
    query: str = "",
    limit: int = 50,
    offset: int = 0,
    repair: bool = False,
    since: datetime | None = None,
    viewer: Principal | None = None,
) -> tuple[list[dict[str, Any]], int]:
    """Strona przebiegów (najnowsze pierwsze) i liczba wszystkich pasujących — przebiegów mogą być tysiące.
    ``viewer`` zawęża listę do przebiegów, które ta osoba może oglądać (``visibility``)."""
    scope = visibility.visible_clause(viewer) if viewer is not None else None
    found: list[ColumnElement[bool]] = []
    by_ids = False
    terms = query.lower().split()[:8]
    use_index = bool(terms) and await step_search.indexed(s)
    for n, term in enumerate(terms):
        clause, listed = await step_search.term_clause(s, term, n, use_index=use_index)
        found.append(clause)
        by_ids = by_ids or listed
    where: list[ColumnElement[bool]] = [
        ProcessRun.parent_run_id.is_(None),
        ProcessRun.world_id.is_(None),
    ]
    # PostgreSQL przy szukaniu dostaje zwykłe warunki: ``coalesce`` psuje mu szacunki i wybiera pętle w pętli
    narrowed = scope is not None and not (terms and s.get_bind().dialect.name == "postgresql")
    if narrowed or by_ids:
        # przy zawężeniu do osoby albo do trafień szukania baza ma iść po indeksach właściciela, procesu albo
        # identyfikatora, nie po całej liście od najnowszych (kilka przebiegów wśród dziesiątek tysięcy), więc
        # te dwa warunki bez indeksu
        where = [
            func.coalesce(ProcessRun.parent_run_id, "") == "",
            func.coalesce(ProcessRun.world_id, "") == "",
        ]
    if scope is not None:
        where.append(scope)
    if since:
        where.append(ProcessRun.created_at >= since)
    if process_id:
        where.append(ProcessRun.process_id.in_(listing.picked(process_id)))
    states: list[ColumnElement[bool]] = [ProcessRun.status.in_(statuses)] if statuses else []
    if repair:  # czekają na decyzję asystenta napraw (tabela modułu A26, bez importu modułu)
        waiting: Select[Any] = (
            select(literal_column("run_id"))
            .select_from(table("repair_cases"))
            .where(column("status").in_(("analysing", "awaiting")), column("kind") == "step")
        )
        states.append(ProcessRun.id.in_(waiting))
    if states:
        where.append(or_(*states))
    where.extend(found)
    total = await s.scalar(select(func.count()).select_from(ProcessRun).where(*where))
    newest: Any = ProcessRun.created_at
    if by_ids and (total or 0) <= step_search.COMMON:
        # mało trafień: sortowanie ich po wyszukaniu, bo indeks po dacie przejrzałby całą listę
        newest = func.coalesce(ProcessRun.created_at, ProcessRun.created_at)
    stmt = (
        select(*_LIST_COLUMNS)
        .where(*where)
        .order_by(newest.desc())
        .limit(max(1, min(limit, 200)))
        .offset(max(0, offset))
    )
    rows = [_list_row(r) for r in (await s.execute(stmt)).mappings()]
    return [to_dict(r, _current_title(r)) for r in rows], total or 0


#: ile znaków danych wejściowych pokazuje lista (całość w szczegółach przebiegu)
LIST_INPUT = 2000
#: stan przebiegu bywa duży (wyniki kroków), więc lista czyta z niego tylko to, co pokazuje
_LIST_COLUMNS = (
    ProcessRun.id,
    ProcessRun.process_id,
    ProcessRun.process_version,
    ProcessRun.parent_run_id,
    ProcessRun.branch_name,
    ProcessRun.name,
    ProcessRun.status,
    ProcessRun.current_step,
    func.substr(ProcessRun.input, 1, LIST_INPUT + 1).label("input"),
    ProcessRun.summary,
    ProcessRun.error,
    ProcessRun.spec,
    ProcessRun.wake_at,
    ProcessRun.created_at,
    ProcessRun.finished_at,
    ProcessRun.state["lock_wait"]["holder"].label("holder"),
    ProcessRun.state["pending"]["phase"].label("phase"),
    ProcessRun.state["source"].label("source"),
    ProcessRun.state["repair"].label("repair"),
)


def _list_row(row: Any) -> Any:
    data = dict(row)
    if len(data["input"]) > LIST_INPUT:
        data["input"] = data["input"][:LIST_INPUT] + "…"
    data["state"] = {
        "lock_wait": {"holder": data.pop("holder")},
        "pending": {"phase": data.pop("phase")},
        "source": data.pop("source"),
        "repair": data.pop("repair"),
    }
    return SimpleNamespace(**data)


async def _branch_path(s: AsyncSession, spec: ProcessSpec, branch: ProcessRun) -> dict[str, Any]:
    """Dane przejścia gałęzi: wyniki, z którymi weszła na „Rozdziel”, to, co niesie na „Połącz”, i jej kroki."""
    fork = analyze_forks(spec).get(branch.branch_of or "")
    index = branch.branch_index or 0
    body = fork.branches[index].steps if fork and index < len(fork.branches) else set()
    results = [r for r in branch.state.get("results", []) if r["step"] != "_error" and r["text"]]
    records = await s.scalars(
        select(StepRun)
        .where(StepRun.run_id == branch.id, StepRun.voided.is_(False))
        .order_by(StepRun.seq)
    )
    return {
        "input_data": [
            {"title": r["title"], "text": _safe(r["text"])}
            for r in results
            if r["step"] not in body
        ],
        "output_data": [
            {"title": r["title"], "text": _safe(r["text"])} for r in results if r["step"] in body
        ],
        "steps": [
            {
                "id": r.id,
                "title": r.title,
                "status": r.status,
                "started_at": r.started_at.isoformat(),
                "finished_at": r.finished_at.isoformat() if r.finished_at else None,
            }
            for r in records
        ],
    }


async def detail(s: AsyncSession, run: ProcessRun) -> dict[str, Any]:
    """Przebieg dla człowieka: co zrobiono w kolejnych krokach (agent, wynik, linki), na co czeka, wynik końcowy."""
    spec = ProcessSpec.model_validate(run.spec)
    pool_agent = {p.id: p.agent_id for p in spec.pools}
    known = {
        a.id: a
        for a in await s.scalars(
            select(agents.Agent).where(agents.Agent.id.in_(spec.agent_ids() or [""]))
        )
    }
    steps: list[dict[str, Any]] = []
    records = list(
        await s.scalars(select(StepRun).where(StepRun.run_id == run.id).order_by(StepRun.seq))
    )
    agent_run_ids = [r.agent_run_id for r in records if r.agent_run_id]
    agent_metrics = await metrics.load(s, agent_run_ids)
    produced = await artifacts.for_runs(s, agent_run_ids)
    for rec in records:
        step = spec.step(rec.step_id)
        agent = known.get(pool_agent.get(step.pool, "") or "") if step else None
        if rec.kind == checkpoints.KIND and (point := spec.checkpoint(rec.step_id)):
            pool = next((p for p in spec.pools if p.agent_id), None)
            agent = known.get(point.agent_id or (pool.agent_id if pool else None) or "")
        found = produced.get(rec.agent_run_id or "", [])
        steps.append(
            {
                "id": rec.id,
                "step_id": rec.step_id,
                "title": rec.title,
                "kind": rec.kind,
                "status": rec.status,
                "output": rec.output,
                "note": rec.note,
                "voided": rec.voided,
                "agent_run_id": rec.agent_run_id,
                "metrics": agent_metrics.get(rec.agent_run_id or "")
                or {
                    "duration_ms": int((rec.finished_at - rec.started_at).total_seconds() * 1000)
                    if rec.finished_at
                    else None
                },
                "agent": {
                    "id": agent.id,
                    "name": agent.name,
                    "avatar": agents.AgentSpec.model_validate(agent.spec).avatar.model_dump(),
                }
                if agent
                else None,
                "artifacts": [artifacts.to_dict(a) for a in found],
                "started_at": rec.started_at.isoformat(),
                "finished_at": rec.finished_at.isoformat() if rec.finished_at else None,
            }
        )
    results = [r for r in run.state.get("results", []) if r["step"] != "_error" and r["text"]]
    tree = await branch_tree(s, run.id)
    return {
        **to_dict(run, _current_title(run)),
        #: gałęzie (i gałęzie gałęzi): każda jest osobnym przebiegiem, który można otworzyć
        "branches": [
            {
                **to_dict(b, _current_title(b)),
                "parent_run_id": b.parent_run_id,
                "fork_step": b.branch_of,
                "fork_title": step.title if (step := spec.step(b.branch_of or "")) else "",
                **await _branch_path(s, spec, b),
            }
            for b in tree
        ],
        "rolled_back": await rolled_back(s, [run.id, *(b.id for b in tree)]),
        "lost_race": await lost_race(s, run),
        "steps": steps,
        "metrics": metrics.total([st["metrics"] for st in steps]),
        "tasks": [
            human.to_dict(t)
            for t in await human.list_tasks(s, run_id=run.id)
            if t.kind not in human.REPAIR_KINDS  # zadania naprawy mają własny widok
        ],
        "result": results[-1]["text"] if results else "",
        "handled_error": run.state.get("error"),
    }


_TIMELINE_TEXT = 600


def _safe(text: str | None) -> str:
    """Tekst do osi czasu: bez sekretów (klucze, nagłówki, tokeny po treści) i skrócony."""
    return TOKEN_LITERAL.sub(MASK, redact_text(text or ""))[:_TIMELINE_TEXT]


def _edge_between(
    spec: ProcessSpec, prev: StepRun, nxt: StepRun, error_hint: bool
) -> dict[str, str] | None:
    """Krawędź, którą przebieg przeszedł z jednego kroku do następnego (przewód „gdy błąd”, „gdy odrzucone” albo dalej)."""
    edges = [e for e in spec.edges if e.source == prev.step_id and e.target == nxt.step_id]
    if not edges:
        return None
    wanted = "error" if error_hint else "rework" if prev.status == "rejected" else "next"
    edge = next((e for e in edges if e.kind == wanted), edges[0])
    return {"id": edge.id, "kind": edge.kind, "source": edge.source, "target": edge.target}


def _events(
    spec: ProcessSpec,
    run: ProcessRun,
    records: list[StepRun],
    branch: str | None,
    agents: dict[str, tuple[str | None, str]],
) -> list[dict[str, Any]]:
    """Zdarzenia jednego przebiegu (``records``: jego kroki po kolei, bez unieważnionych przy wznowieniu)."""
    seen: dict[str, int] = {}
    events: list[dict[str, Any]] = []
    for i, rec in enumerate(records):
        seen[rec.step_id] = seen.get(rec.step_id, 0) + 1
        nxt = next((r for r in records[i + 1 :] if r.kind != checkpoints.KIND), None)
        if rec.kind == checkpoints.KIND:
            nxt = None
        edge = _edge_between(spec, rec, nxt, rec.status == "failed") if nxt else None
        step = spec.step(rec.step_id)
        duration = (
            int((rec.finished_at - rec.started_at).total_seconds() * 1000)
            if rec.finished_at
            else None
        )
        model, runtime = agents.get(rec.agent_run_id or "", (None, None))
        events.append(
            {
                "seq": rec.seq,
                "step_id": rec.step_id,
                "title": rec.title,
                "kind": rec.kind,
                "pool": step.pool if step else None,
                "status": rec.status,
                "round": seen[rec.step_id],
                "started_at": rec.started_at.isoformat(),
                "finished_at": rec.finished_at.isoformat() if rec.finished_at else None,
                "duration_ms": duration,
                "output": _safe(rec.output),
                "note": _safe(rec.note),
                "edge": edge,
                "run_id": run.id,
                #: nazwa gałęzi, ``None`` = sam przebieg
                "branch": branch,
                #: model i wykonawca, którzy zrobili krok agenta (nie obecne ustawienie agenta)
                "model": model,
                "runtime": runtime,
                #: punkt kontrolny, po którym zmieniły się dane
                **(
                    {"corrected": True}
                    if rec.kind == checkpoints.KIND and checkpoints.changed(rec.note)
                    else {}
                ),
            }
        )
    return events


async def timeline(s: AsyncSession, run: ProcessRun) -> dict[str, Any]:
    """Uporządkowane zdarzenia przebiegu do odtworzenia: krok, runda, czasy, wynik (bez sekretów) i przejście."""
    spec = ProcessSpec.model_validate(run.spec)
    rows = [run, *await branch_tree(s, run.id)]
    # kroki wszystkich gałęzi jednym zapytaniem: pętla z bramką potrafi mieć setki gałęzi
    records: dict[str, list[StepRun]] = {row.id: [] for row in rows}
    for rec in await s.scalars(
        select(StepRun)
        .where(StepRun.run_id.in_(list(records)), StepRun.voided.is_(False))
        .order_by(StepRun.seq)
    ):
        records[rec.run_id].append(rec)
    used = [r.agent_run_id for recs in records.values() for r in recs if r.agent_run_id]
    found = await s.execute(
        select(AgentRun.id, AgentRun.model, AgentRun.runtime).where(AgentRun.id.in_(used))
    )
    agents = {i: (model, runtime) for i, model, runtime in found}
    events: list[dict[str, Any]] = []
    for row in rows:
        branch = row.branch_name if row.id != run.id else None
        events += _events(spec, row, records[row.id], branch, agents)
    events.sort(key=lambda e: e["started_at"])
    return {
        "run_id": run.id,
        "status": run.status,
        "started_at": run.created_at.isoformat(),
        "finished_at": run.finished_at.isoformat() if run.finished_at else None,
        "spec": run.spec,
        "events": events,
        #: punkty kontrolne, przed którymi gałęzie czekają na pozostałe
        "waiting_at": sorted(
            {
                due[0]
                for row in rows
                if (due := (row.state or {}).get(checkpoints.DUE))
                and ((row.state or {}).get("pending") or {}).get("phase") == checkpoints.WAITING
            }
        ),
    }
