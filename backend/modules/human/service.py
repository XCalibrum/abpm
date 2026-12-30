# SPDX-License-Identifier: LicenseRef-ABPM
"""Zadania człowieka: tworzenie (idempotentne), odpowiedź z walidacją, anulowanie.

Moduł tylko zapisuje rozstrzygnięcie — wznowienie procesu robi silnik (A15) przez nasłuchiwanie
``TaskListener`` wpiętego w ``app/wiring.py``.
"""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any, Literal

from sqlalchemy import (
    ColumnElement,
    Select,
    SQLColumnExpression,
    String,
    and_,
    case,
    func,
    literal,
    not_,
    or_,
    select,
    true,
    tuple_,
)
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import listing, world
from app.core.db import utcnow
from app.core.errors import DomainError, Forbidden, Issue, NotFound
from app.core.redaction import redact
from modules import audit
from modules.forms import Form, validate_values
from modules.human import claims
from modules.human.draft import proposals
from modules.human.models import KINDS, REPAIR_KINDS, HumanTask, ResultShelf, TaskResult
from modules.identity import Permission, Principal, access
from modules.identity import folders as identity_folders

log = logging.getLogger("abpm.human")

Decision = Literal["approve", "reject"]
TaskListener = Callable[[HumanTask], Awaitable[None]]
#: sprawdzenia przed zapisem odpowiedzi (np. asystent napraw: czy wybrany tryb jest możliwy), rodzaj → funkcja
Validator = Callable[[AsyncSession, HumanTask, Principal, dict[str, Any]], Awaitable[None]]
VALIDATORS: dict[str, Validator] = {}
#: nazwy procesów dla listy zadań (identyfikatory przebiegów → nazwa), dostarcza je silnik (A15)
RunNames = Callable[[AsyncSession, list[str]], Awaitable[dict[str, str]]]
RUN_NAMES: list[RunNames] = []
#: kroki stojące w pętli (identyfikator przebiegu → identyfikatory kroków), dostarcza je silnik (A15)
RunLoopSteps = Callable[[AsyncSession, list[str]], Awaitable[dict[str, set[str]]]]
RUN_LOOP_STEPS: list[RunLoopSteps] = []
#: zapytanie o identyfikatory przebiegów, do których oglądający ma dostęp przez proces (silnik A15). To zapytanie,
#: a nie lista, żeby widoczność zadań liczyła baza, przed stronicowaniem
RunAccess = Callable[[Principal], Select[str]]
RUN_ACCESS: list[RunAccess] = []
#: nazwa procesu zadania jako podzapytanie skorelowane z ``HumanTask.run_id`` (silnik A15): szukanie i filtr listy
RunNameColumn = Callable[[], ColumnElement[str]]
RUN_NAME_COLUMN: list[RunNameColumn] = []
#: obserwatorzy nowego zadania (moduł ``autonomy``). Nic nie zwracają, nie mogą czekać ani zmieniać zadania
CreatedHook = Callable[[AsyncSession, HumanTask], None]
CREATED: list[CreatedHook] = []
MAX_TEXT = 20_000


#: klucz w ``prefill`` zadania manualnego z formularzem obiektu (pola i rekordy do sprawdzenia)
async def create(
    s: AsyncSession,
    *,
    owner_id: str,
    run_id: str,
    step_id: str,
    kind: str,
    title: str,
    body: str = "",
    form: Form | None = None,
    final: bool = False,
    prefill: dict[str, Any] | None = None,
    undecided: list[str] | None = None,
    allow_reject: bool = True,
    assistant: dict[str, Any] | None = None,
    assignees: dict[str, Any] | None = None,
    notify: bool = False,
) -> HumanTask:
    """Nowe zadanie. Jeśli ten krok ma już otwarte zadanie tego rodzaju dla tych samych wskazanych osób,
    zwraca je (idempotencja, także przy osobnym zadaniu dla każdej osoby)."""
    if kind not in KINDS:
        raise ValueError(kind)
    existing = await s.scalars(
        select(HumanTask).where(
            HumanTask.run_id == run_id,
            HumanTask.step_id == step_id,
            HumanTask.kind == kind,
            HumanTask.status == "open",
        )
    )
    for task in existing:
        if (task.assignees or {}) == (assignees or {}):
            return task
    task = HumanTask(
        owner_id=owner_id,
        run_id=run_id,
        step_id=step_id,
        kind=kind,
        title=title[:200],
        body=body,
        form=form.model_dump() if form else {},
        final=final,
        prefill=prefill or {},
        undecided=undecided or [],
        allow_reject=allow_reject,
        assistant=assistant or {},
        assignees=assignees or {},
        notify=notify and world.current() is None,  # próba w bliźniaku nikogo nie powiadamia
    )
    s.add(task)
    await s.flush()
    for note in CREATED:
        try:
            note(s, task)
        except Exception:
            log.exception("Obserwator nowego zadania zawiódł")
    return task


#: kto widzi i rozstrzyga zadanie asystenta napraw
_REPAIR_PERMISSION = {"repair": Permission.PROCESS_RUN, "repair_process": Permission.PROCESS_MANAGE}


def is_assignee(task: HumanTask, viewer: Principal) -> bool:
    """Osoba wskazana w zadaniu (bezpośrednio albo przez grupę)."""
    given = task.assignees or {}
    return viewer.user_id in (given.get("user_ids") or []) or bool(
        viewer.group_ids.intersection(given.get("group_ids") or [])
    )


def _assigned(viewer: Principal) -> ColumnElement[bool]:
    """``is_assignee`` w SQL. Identyfikatory to UUID-y, więc wystarcza szukać ich w tekście JSON (SQLite i
    PostgreSQL)."""
    given = func.cast(HumanTask.assignees, String)
    return or_(
        *(
            given.contains(f'"{who}"', autoescape=True)
            for who in (viewer.user_id, *sorted(viewer.group_ids))
        )
    )


def _listed(key: str) -> ColumnElement[int]:
    """Ile osób (``user_ids``) albo grup (``group_ids``) wskazuje zadanie."""
    return func.coalesce(func.json_array_length(HumanTask.assignees[key]), 0)


def visible_where(viewer: Principal | None) -> list[ColumnElement[bool]]:
    """Warunki SQL zadań, które widzi oglądający.

    Zadania naprawy tylko osoby z właściwym uprawnieniem. Pozostałe: administrator, wskazani w zadaniu (osoby i
    grupy) oraz, o ile krok nie ogranicza zadania do wskazanych, osoby z dostępem do procesu (``RUN_ACCESS``)."""
    if viewer is None:
        return []
    here = world.current_id()
    if here is not None:  # w bliźniaku osoba, która prowadzi próbę, odpowiada za wszystkich
        return [HumanTask.world_id == here]
    repair = [kind for kind in REPAIR_KINDS if viewer.can(_REPAIR_PERMISSION[kind])]
    plain: ColumnElement[bool] = HumanTask.kind.not_in(REPAIR_KINDS)
    if not access.is_admin(viewer):
        only = HumanTask.assignees["only"].as_boolean()
        process = (
            or_(*(HumanTask.run_id.in_(scope(viewer).correlate(None)) for scope in RUN_ACCESS))
            if RUN_ACCESS
            else true()
        )
        plain = and_(plain, or_(_assigned(viewer), and_(only.is_not(True), process)))
    # zadań z próby nie widzi nikt, także administrator
    return [HumanTask.world_id.is_(None), or_(HumanTask.kind.in_(repair), plain)]


def decide_where(viewer: Principal) -> list[ColumnElement[bool]]:
    """``can_decide`` w SQL (dla zadań już zawężonych przez ``visible_where``)."""
    if world.current_id() is not None or access.is_admin(viewer):
        return []
    nobody = and_(_listed("user_ids") == 0, _listed("group_ids") == 0)
    return [or_(HumanTask.kind.in_(REPAIR_KINDS), _assigned(viewer), nobody)]


def _not_someone_elses(viewer: Principal) -> ColumnElement[bool]:
    """Bez zadań przydzielonych osobno jednej innej osobie (krok z zadaniem dla każdego)."""
    return not_(
        and_(
            HumanTask.assignees["only"].as_boolean().is_(True),
            _listed("user_ids") == 1,
            _listed("group_ids") == 0,
            not_(_assigned(viewer)),
        )
    )


async def visible_set(
    s: AsyncSession, tasks: list[HumanTask], viewer: Principal | None
) -> set[str]:
    """Identyfikatory zadań z podanej listy, które widzi oglądający."""
    if viewer is None:
        return {t.id for t in tasks}
    if not tasks:
        return set()
    stmt = select(HumanTask.id).where(
        HumanTask.id.in_([t.id for t in tasks]), *visible_where(viewer)
    )
    return set(await s.scalars(stmt))


async def get(s: AsyncSession, task_id: str, viewer: Principal | None = None) -> HumanTask:
    task = await s.get(HumanTask, task_id)
    if task is None or task.id not in await visible_set(s, [task], viewer):
        raise NotFound("zadanie", task_id)
    return task


def can_decide(task: HumanTask, actor: Principal) -> bool:
    """Rozstrzyga administrator i wskazani w zadaniu. Gdy krok nikogo nie wskazał, każdy, kto widzi zadanie.
    Pozostali z dostępem do procesu widzą zadanie, ale go nie zatwierdzają."""
    here = world.current_id()
    if here is not None or task.world_id is not None:
        return task.world_id == here
    if task.kind in REPAIR_KINDS or access.is_admin(actor) or is_assignee(task, actor):
        return True
    given = task.assignees or {}
    return not (given.get("user_ids") or given.get("group_ids"))


async def get_to_decide(s: AsyncSession, task_id: str, actor: Principal) -> HumanTask:
    """Zadanie do pracy (szkic, propozycje, odpowiedź): widoczne i rozstrzygane przez tę osobę."""
    task = await get(s, task_id, actor)
    if not can_decide(task, actor):
        raise Forbidden("To zadanie rozstrzygają osoby wskazane w kroku procesu.")
    return task


async def file_reader(s: AsyncSession, viewer: Principal, file_id: str) -> bool:
    """Plik z formularza zadania (np. pole „Plik” rekordu do sprawdzenia) pobiera ten, kto widzi zadanie."""
    pattern = f"%{file_id}%"
    data = [
        func.cast(col, String).like(pattern)
        for col in (HumanTask.prefill, HumanTask.draft, HumanTask.response)
    ]
    found = select(HumanTask.id).where(or_(*data), *visible_where(viewer)).limit(1)
    return await s.scalar(found) is not None


def _name_column() -> ColumnElement[str]:
    if not RUN_NAME_COLUMN:
        return literal("")
    return func.coalesce(RUN_NAME_COLUMN[0](), "")


def _contains(column: SQLColumnExpression[str], needle: str) -> ColumnElement[bool]:
    """Szukanie bez względu na wielkość liter. SQLite zmienia wielkość tylko liter ASCII, więc „ł” i „Ł”
    sprawdzamy też wprost."""
    variants = {needle, needle.lower(), needle.upper(), needle.capitalize(), needle.title()}
    return or_(
        func.lower(column).contains(needle.lower(), autoescape=True),
        *(column.contains(v, autoescape=True) for v in sorted(variants)),
    )


@dataclass(frozen=True)
class TaskFilter:
    """Które zadania pokazać. Wszystko liczy baza, więc strony i liczniki nie gubią zadań."""

    viewer: Principal | None = None
    open_only: bool = True
    #: zadania jednego przebiegu (bez ograniczenia do bieżącego świata)
    run_id: str | None = None
    #: szukanie w tytule i nazwie procesu
    q: str = ""
    #: nazwy procesów (pusta nazwa: zadania bez nazwy), ``None``: wszystkie
    process: list[str] | None = None
    #: tylko te, które oglądający rozstrzyga sam (aplikacje na telefon i komputer)
    own: bool = False

    def where(self) -> list[ColumnElement[bool]]:
        out = visible_where(self.viewer)
        if self.open_only:
            out.append(HumanTask.status == "open")
        if self.run_id:
            out.append(HumanTask.run_id == self.run_id)
        else:  # zadania z prób nie zajmują miejsca na zwykłej liście
            out.append(HumanTask.world_id == world.current_id())
        if needle := self.q.strip():
            out.append(or_(_contains(HumanTask.title, needle), _contains(_name_column(), needle)))
        if self.process is not None:
            out.append(_name_column().in_(self.process))
        if self.own and self.viewer is not None:
            out += [*decide_where(self.viewer), _not_someone_elses(self.viewer)]
        return out


async def list_tasks(
    s: AsyncSession,
    *,
    open_only: bool = True,
    run_id: str | None = None,
    viewer: Principal | None = None,
    oldest_first: bool = False,
    q: str = "",
    process: list[str] | None = None,
    own: bool = False,
    limit: int | None = None,
    offset: int = 0,
) -> list[HumanTask]:
    """Strona zadań (``limit=None``: wszystkie, np. przy sprzątaniu przebiegu)."""
    where = TaskFilter(viewer, open_only, run_id, q, process, own).where()
    order = (HumanTask.created_at, HumanTask.id)
    stmt = (
        select(HumanTask)
        .where(*where)
        .order_by(*(c.asc() if oldest_first else c.desc() for c in order))
        .offset(offset)
    )
    if limit is not None:
        stmt = stmt.limit(limit)
    return list(await s.scalars(stmt))


async def count_tasks(s: AsyncSession, f: TaskFilter) -> int:
    return await s.scalar(select(func.count()).select_from(HumanTask).where(*f.where())) or 0


async def task_ids(s: AsyncSession, f: TaskFilter) -> list[str]:
    return list(await s.scalars(select(HumanTask.id).where(*f.where())))


async def position(
    s: AsyncSession, f: TaskFilter, task_id: str, *, oldest_first: bool = False
) -> int | None:
    """Które z kolei (od zera) jest zadanie na liście po filtrach. ``None``: nie ma go na niej."""
    where = f.where()
    found = (
        await s.execute(
            select(HumanTask.created_at, HumanTask.id).where(HumanTask.id == task_id, *where)
        )
    ).first()
    if found is None:
        return None
    key = tuple_(HumanTask.created_at, HumanTask.id)
    mark = tuple_(literal(found[0], HumanTask.created_at.type), literal(found[1]))
    before = key < mark if oldest_first else key > mark
    return await s.scalar(select(func.count()).select_from(HumanTask).where(before, *where)) or 0


async def process_counts(s: AsyncSession, f: TaskFilter) -> list[tuple[str, int]]:
    """Nazwy procesów z liczbą zadań, od największej (podsumowanie i filtr listy)."""
    rows = select(_name_column().label("name")).select_from(HumanTask).where(*f.where()).subquery()
    stmt = select(rows.c.name, func.count()).group_by(rows.c.name)
    found = [(str(name), count) for name, count in await s.execute(stmt)]
    return sorted(found, key=lambda x: (-x[1], x[0].casefold()))


async def same_run(
    s: AsyncSession, tasks: list[HumanTask], viewer: Principal
) -> dict[str, dict[str, Any]]:
    """Dla zadań ze strony: ile innych czeka w tym samym przebiegu i jedno z nich (żeby do niego przejść)."""
    if not tasks:
        return {}
    where = TaskFilter(viewer).where()
    stmt = (
        select(HumanTask.run_id, func.count(), func.min(HumanTask.id), func.max(HumanTask.id))
        .where(HumanTask.run_id.in_({t.run_id for t in tasks}), *where)
        .group_by(HumanTask.run_id)
    )
    runs = {run_id: (count, low, high) for run_id, count, low, high in await s.execute(stmt)}
    out: dict[str, dict[str, Any]] = {}
    for t in tasks:
        count, low, high = runs.get(t.run_id, (0, "", ""))
        if count > 1:
            out[t.id] = {"count": count - 1, "id": high if low == t.id else low}
    return out


async def run_names(s: AsyncSession, run_ids: list[str]) -> dict[str, str]:
    names: dict[str, str] = {}
    for provider in RUN_NAMES:
        names.update(await provider(s, run_ids))
    return names


async def in_loop(s: AsyncSession, tasks: list[HumanTask]) -> set[str]:
    """Zadania manualne, których krok stoi w pętli procesu (tylko przy nich lista proponuje prowadzenie)."""
    manual = [t for t in tasks if t.kind == "manual"]
    if not manual:
        return set()
    steps: dict[str, set[str]] = {}
    for provider in RUN_LOOP_STEPS:
        steps.update(await provider(s, [t.run_id for t in manual]))
    return {t.id for t in manual if t.step_id in steps.get(t.run_id, ())}


def _invalid(message: str, path: str = "") -> DomainError:
    return DomainError(
        "human.invalid",
        message,
        issues=[Issue("human.invalid", message, path)],
        status_code=422,
    )


def _resolve_tables(form: Form, given: dict[str, Any], prefill: dict[str, Any]) -> None:
    """Tabela: klient przysyła numery wierszy, a wiersze zawsze pochodzą z danych zadania (nie od klienta)."""
    for f in form.input_fields():
        if f.type != "table":
            continue
        rows = prefill.get(f.key)
        rows = rows if isinstance(rows, list) else []
        if f.select == "none":
            picked = list(rows)
        else:
            raw = given.get(f.key)
            idx = raw if isinstance(raw, list) else []
            if any(
                not isinstance(i, int) or isinstance(i, bool) or not 0 <= i < len(rows) for i in idx
            ):
                msg = f"{f.label}: wskazano nieistniejący wiersz tabeli."
                raise DomainError(
                    "human.invalid",
                    msg,
                    issues=[Issue("human.invalid", msg, f"values.{f.key}", {"field": f.key})],
                    status_code=422,
                )
            picked = [rows[i] for i in dict.fromkeys(idx)]
        given[f.key] = picked
        if not rows:
            f.required = False  # nie ma z czego wybierać


def _review_values(
    task: HumanTask, form: Form, values: dict[str, Any]
) -> tuple[dict[str, Any], list[Issue]]:
    """Wartości zaakceptowanego podglądu: pola tylko do odczytu (i już wypełnione) nie przyjmują zmian od klienta."""
    given = dict(values)
    fixed: dict[str, Any] = {}
    for f in form.input_fields():
        if f.type == "table":
            continue
        locked = (form.read_only or not f.editable) and f.key not in task.undecided
        if locked:
            given[f.key] = task.prefill.get(f.key)
            if given[f.key] not in (None, "", []):
                fixed[f.key] = given[f.key]
        elif f.key not in given and f.key in task.prefill:  # nietknięta, wypełniona wartość
            given[f.key] = task.prefill[f.key]
    _resolve_tables(form, given, task.prefill)
    clean, issues = validate_values(form, given)
    # człowiek nie może ich zmienić, więc długość ani wzorzec nie blokują akceptacji i nic ich nie skraca
    issues = [i for i in issues if i.path.removeprefix("values.") not in fixed]
    return {**clean, **fixed}, issues


def needs_input(task: HumanTask) -> bool:
    """Czy zadanie wymaga od człowieka czegoś więcej niż decyzji (tekstu, wartości pola, wyboru wiersza).
    ``False``: tę samą decyzję można podjąć bez dotykania formularza (odpowiedź zbiorcza, ``attention``)."""
    if task.kind in ("approval", "ack"):
        return False
    if task.kind != "review":
        return True
    form = Form.model_validate(task.form)
    if task.undecided and not form.read_only:
        return True
    for f in form.all_fields():
        if f.type == "object" or (
            f.type == "table" and f.select != "none" and task.prefill.get(f.key)
        ):
            return True
    return bool(_review_values(task, form, {})[1])


def untouched_values(task: HumanTask) -> dict[str, Any]:
    """Wartości, które zapisałby podgląd przyjęty bez żadnej zmiany w formularzu."""
    return _review_values(task, Form.model_validate(task.form), {})[0]


async def complete(
    s: AsyncSession,
    actor: Principal,
    task_id: str,
    *,
    decision: Decision | None = None,
    text: str = "",
    values: dict[str, Any] | None = None,
) -> HumanTask:
    """Zapisuje odpowiedź (bez commita — robi to wołający, potem wywołuje nasłuchiwaczy)."""
    task = await get_to_decide(s, task_id, actor)
    if task.status != "open":
        raise claims.closed_error()
    if claims.holder(task) not in (None, actor.user_id):
        raise await claims.taken_error(s, task)
    text = text.strip()
    if len(text) > MAX_TEXT:
        raise _invalid(f"Tekst może mieć najwyżej {MAX_TEXT} znaków.", "text")
    response: dict[str, Any] = {}
    if task.kind == "question":
        if not text:
            raise _invalid("Napisz odpowiedź na pytanie agenta.", "text")
        response = {"text": text}
    elif task.kind == "ack":
        if decision == "reject":
            raise _invalid("Zadanie do odhaczenia można tylko potwierdzić.", "decision")
        response = {"decision": "approve", "done": True, "text": text, "by": actor.user_id}
    elif task.kind == "checkpoint":
        response = _checkpoint_response(task, decision, text, values or {})
        response["by"] = actor.user_id
    elif task.kind == "approval":
        if decision not in ("approve", "reject"):
            raise _invalid("Zaakceptuj wynik albo odrzuć go z uwagami.", "decision")
        if decision == "reject" and not text and not task.final:
            raise _invalid("Napisz, co poprawić — agent dostanie Twoje uwagi.", "text")
        response = {"decision": decision, "text": text, "by": actor.user_id}
        # zgoda na usunięcie wymaga praw decydującego (sprawdza je moduł immunity)
        check = VALIDATORS.get("deletion")
        if (task.prefill or {}).get("deletion") and decision == "approve" and check is not None:
            await check(s, task, actor, response)
    elif task.kind in REPAIR_KINDS:
        response = _repair_response(task, decision, text, values or {})
        response["by"] = actor.user_id
        if response["decision"] == "approve" and task.kind == "repair_process":
            if not actor.can(Permission.PROCESS_PUBLISH):
                raise DomainError(
                    "human.publish_forbidden",
                    "Zastosowanie poprawki publikuje proces, a Twoje konto nie ma do tego uprawnienia.",
                    status_code=403,
                )
        validator = VALIDATORS.get(task.kind)
        if validator is not None and response["decision"] == "approve":
            await validator(s, task, actor, response)
    elif task.kind == "review":
        form = Form.model_validate(task.form)
        if not task.allow_reject:
            if decision == "reject":
                raise _invalid("Tego podglądu nie można odrzucić.", "decision")
            decision = "approve"
        if decision not in ("approve", "reject"):
            raise _invalid("Zaakceptuj dane albo odrzuć je z uwagami.", "decision")
        if decision == "reject":
            if not text:
                raise _invalid("Napisz, dlaczego odrzucasz dane.", "text")
            # wartości pól edytowalnych to informacje od człowieka dla agenta (poprawka)
            given_values = values or {}
            extra = {
                f.key: given_values[f.key]
                for f in form.input_fields()
                if f.editable
                and not form.read_only
                and given_values.get(f.key) not in (None, "", [])
            }
            response = {"decision": "reject", "text": text, "values": extra}
        else:
            clean, issues = _review_values(task, form, values or {})
            if issues:
                raise DomainError(
                    "human.invalid", issues[0].message, issues=issues, status_code=422
                )
            response = {"decision": "approve", "values": clean, "text": text}
    else:
        form = Form.model_validate(task.form)
        given_manual = dict(values or {})
        # elementy „Obiekt”: poprawki rekordów {id_rekordu: {pole: wartość}}, sprawdza je silnik przy zapisie
        object_keys = [f.key for f in form.all_fields() if f.type == "object"]
        object_edits = {key: given_manual.pop(key, None) or {} for key in object_keys}
        for key, value in task.prefill.items():  # nietknięte, wypełnione wartości zostają
            if key not in object_keys:
                given_manual.setdefault(key, value)
        _resolve_tables(form, given_manual, task.prefill)
        clean, issues = validate_values(form, given_manual)
        if issues:
            raise DomainError("human.invalid", issues[0].message, issues=issues, status_code=422)
        response = {"values": clean, "text": text}
        if object_keys:
            if any(not isinstance(v, dict) for v in object_edits.values()):
                raise _invalid("Poprawki danych obiektu mają niepoprawny format.", "values")
            response["objects"] = object_edits
            response["by"] = actor.user_id
    await claims.close_if_free(s, actor, task)
    task.response = response
    task.status = "done"
    task.completed_at = world.now()
    audit.record(
        s,
        action="task.complete",
        actor_type=audit.ActorType.USER,
        actor_id=actor.user_id,
        target_type="task",
        target_id=task.id,
        run_id=task.run_id,
        data={"kind": task.kind, "step": task.step_id, "response": redact(response)},
    )
    return task


def _repair_response(
    task: HumanTask, decision: Decision | None, text: str, values: dict[str, Any]
) -> dict[str, Any]:
    """Zadania asystenta napraw. Wznowienie: zatwierdzone wartości (z formularza zadania) albo odrzucenie.
    Zmiana procesu: ``values.mode`` = ``run`` (wykonaj proces) albo ``continue`` (kontynuuj przebieg)."""
    if decision not in ("approve", "reject"):
        raise _invalid("Zatwierdź propozycję albo odrzuć ją.", "decision")
    if decision == "reject":
        return {"decision": "reject", "text": text}
    if task.kind == "repair_process":
        mode = str(values.get("mode") or "")
        if mode not in ("run", "continue", "apply", "agent"):
            raise _invalid(
                "Wybierz, czy wykonać proces od nowa, kontynuować przebieg, czy tylko zastosować poprawkę.",
                "values",
            )
        return {"decision": "approve", "mode": mode, "text": text}
    form = Form.model_validate(task.form)
    given = {k: v for k, v in values.items() if not k.startswith("$")}
    for key, value in task.prefill.items():  # nietknięte, wypełnione przez AI wartości zostają
        if not key.startswith("$"):
            given.setdefault(key, value)
    clean, issues = validate_values(form, given)
    if issues:
        raise DomainError("human.invalid", issues[0].message, issues=issues, status_code=422)
    return {"decision": "approve", "values": clean, "text": text}


def checkpoint_corrections(task: HumanTask) -> list[dict[str, Any]]:
    """Poprawki zaproponowane w punkcie kontrolnym (``[]`` dla innych zadań)."""
    if task.kind != "checkpoint":
        return []
    found = ((task.prefill or {}).get("$checkpoint") or {}).get("corrections")
    return [c for c in found or [] if isinstance(c, dict)]


def _checkpoint_response(
    task: HumanTask, decision: Decision | None, text: str, values: dict[str, Any]
) -> dict[str, Any]:
    """``approve``: dalej, z poprawkami z ``values.accept`` (brak klucza = wszystkie, pusta lista = bez zmian).
    ``reject``: odrzucenie całego procesu, z powodem."""
    if decision not in ("approve", "reject"):
        raise _invalid("Zatwierdź poprawki, idź dalej bez zmian albo odrzuć proces.", "decision")
    if decision == "reject":
        if not text:
            raise _invalid("Napisz, dlaczego odrzucasz proces.", "text")
        return {"decision": "reject", "text": text}
    known = [str(c.get("id")) for c in checkpoint_corrections(task)]
    accept = values.get("accept", known)
    if not isinstance(accept, list) or any(str(x) not in known for x in accept):
        raise _invalid("Wskazano poprawkę, której nie ma w zadaniu.", "values")
    return {"decision": "approve", "accept": [str(x) for x in accept], "text": text}


async def cancel_for_run(s: AsyncSession, run_id: str) -> None:
    """Przebieg zakończony przed odpowiedzią — zadania przestają czekać."""
    for task in await list_tasks(s, run_id=run_id):
        task.status = "cancelled"
        task.completed_at = world.now()


def to_dict(task: HumanTask) -> dict[str, Any]:
    return {
        "id": task.id,
        "run_id": task.run_id,
        "step_id": task.step_id,
        "kind": task.kind,
        "title": task.title,
        "body": task.body,
        "form": task.form if task.kind in ("manual", "review", "repair") else None,
        "prefill": task.prefill
        if task.kind in ("manual", "review", "checkpoint", *REPAIR_KINDS)
        else None,
        "undecided": task.undecided if task.kind in ("manual", "review", "repair") else None,
        "final": task.final,
        "assignees": task.assignees or None,
        #: decyzja „usuń” albo „anuluj” przebiegu z obcą treścią (A46)
        "deletion": bool((task.prefill or {}).get("deletion")),
        "allow_reject": task.allow_reject,
        "notify": task.notify,
        "assistant": (
            {k: task.assistant.get(k) for k in ("agent_id", "name", "color")}
            if task.assistant.get("agent_id")
            else None
        ),
        "draft": {k: v for k, v in (task.draft or {}).items() if k != "proposals"},
        "proposals": proposals(task),
        "status": task.status,
        "response": task.response,
        "created_at": task.created_at.isoformat(),
        "completed_at": task.completed_at.isoformat() if task.completed_at else None,
    }


# --- wyniki zadań ------------------------------------------------------------------------------


def _sources(form: Form, step_titles: dict[str, str]) -> list[dict[str, Any]]:
    """Skąd pochodzi każde pole wyniku (dla panelu „Skąd te dane”); pola informacyjne pomijamy."""
    out: list[dict[str, Any]] = []
    for f in form.input_fields():
        origin = f.step if f.source == "step" else ""
        out.append(
            {
                "key": f.key,
                "label": f.label,
                "source": f.source,
                "part": f.part if f.source in ("step", "system") else "",
                "step_id": origin,
                "step_title": step_titles.get(origin, "") if origin else "",
            }
        )
    return out


def _result_values(form: Form, values: dict[str, Any], prefill: dict[str, Any]) -> dict[str, Any]:
    """Tabela w wyniku ma kształt ``{rows, selected}`` (wszystkie wiersze z zadania i numery wybranych)."""
    out = dict(values)
    for f in form.input_fields():
        if f.type != "table":
            continue
        rows = prefill.get(f.key)
        rows = rows if isinstance(rows, list) else []
        chosen = values.get(f.key)
        chosen = chosen if isinstance(chosen, list) else []
        selected = [] if f.select == "none" else [i for i, row in enumerate(rows) if row in chosen]
        out[f.key] = {"rows": rows, "selected": selected}
    return out


async def record_result(
    s: AsyncSession,
    *,
    owner_id: str,
    run_id: str,
    step_id: str,
    process_name: str,
    title: str,
    form: Form,
    values: dict[str, Any],
    step_titles: dict[str, str],
    prefill: dict[str, Any] | None = None,
    subject: dict[str, str] | None = None,
    status: str = "",
    search: list[str] | None = None,
    update: bool = False,
    missing: Literal["create", "error"] = "create",
) -> TaskResult:
    """Zapisuje wynik kroku z formularzem. Domyślnie każde wejście w krok to nowy wynik. ``update``: aktualizuje
    ostatni wynik tego kroku (ten sam proces i właściciel) powiązany z tym samym rekordem (``subject``). Gdy go nie ma,
    ``missing`` decyduje: ``create`` tworzy nowy, ``error`` zgłasza błąd."""
    world.forbid("human.results", "Bliźniak nie zapisuje wyników zadań.")
    if update:
        found = None
        if subject and subject.get("value"):
            found = await s.scalar(
                select(TaskResult)
                .where(
                    TaskResult.owner_id == owner_id,
                    TaskResult.step_id == step_id,
                    TaskResult.process_name == process_name[:120],
                    TaskResult.subject_object_id == subject.get("object_id"),
                    TaskResult.subject_key == subject.get("key"),
                    TaskResult.subject_value == subject.get("value"),
                )
                .order_by(TaskResult.created_at.desc())
                .limit(1)
            )
        if found is not None:
            found.run_id = run_id
            found.title = title[:200]
            found.form = form.model_dump()
            found.values = redact(_result_values(form, values, prefill or {}))
            found.sources = _sources(form, step_titles)
            found.subject_object = (subject or {}).get("object")
            found.status = status[:60]
            found.search_text = " ".join(
                [(subject or {}).get("value", ""), *(search or [])]
            ).lower()[:2000]
            found.read_at = None  # zmieniony wynik wraca jako nieprzeczytany
            await s.flush()
            return found
        if missing == "error":
            what = (
                f"„{subject.get('object', '')}” {subject.get('key', '')} = {subject.get('value', '')}"
                if subject and subject.get("value")
                else "rekordu bez wartości klucza"
            )
            raise DomainError(
                "human.result_missing",
                f"Nie znaleziono wcześniejszego wyniku „{title}” dla {what}. "
                "Włącz „Utwórz nowy”, jeśli brak wyniku ma tworzyć nowy.",
            )
    result = TaskResult(
        owner_id=owner_id,
        run_id=run_id,
        step_id=step_id,
        process_name=process_name[:120],
        title=title[:200],
        form=form.model_dump(),
        values=redact(_result_values(form, values, prefill or {})),
        sources=_sources(form, step_titles),
        subject_object_id=(subject or {}).get("object_id"),
        subject_object=(subject or {}).get("object"),
        subject_key=(subject or {}).get("key"),
        subject_value=(subject or {}).get("value"),
        status=status[:60],
        search_text=" ".join([(subject or {}).get("value", ""), *(search or [])]).lower()[:2000],
    )
    s.add(result)
    await s.flush()
    return result


def _visible(actor: Principal) -> Any:
    return None if actor.can("*") else TaskResult.owner_id == actor.user_id


async def list_results(
    s: AsyncSession,
    actor: Principal,
    *,
    unread: bool = False,
    q: str = "",
    run_id: str | None = None,
    process: str = "",
    status: str = "",
    subject: str = "",
    folder: str = "",
    limit: int = 20,
    offset: int = 0,
) -> tuple[list[TaskResult], int]:
    stmt = select(TaskResult)
    if (clause := _visible(actor)) is not None:
        stmt = stmt.where(clause)
    if unread:
        stmt = stmt.where(TaskResult.read_at.is_(None))
    if run_id:
        stmt = stmt.where(TaskResult.run_id == run_id)
    if q.strip():
        like = f"%{q.strip().lower()}%"
        stmt = stmt.where(
            func.lower(TaskResult.title).like(like)
            | func.lower(TaskResult.custom_name).like(like)
            | func.lower(TaskResult.custom_note).like(like)
            | func.lower(TaskResult.headline).like(like)
            | func.lower(TaskResult.summary).like(like)
            | func.lower(TaskResult.process_name).like(like)
            | TaskResult.search_text.like(like)
        )
    if process.strip():
        stmt = stmt.where(TaskResult.folder_id.is_(None), _shelf() == process.strip())
    if folder:
        stmt = stmt.where(TaskResult.folder_id == folder)
    if wanted := [x.strip() for x in listing.picked(status) if x.strip()]:
        stmt = stmt.where(TaskResult.status.in_(wanted))
    if subject.strip():
        stmt = stmt.where(func.lower(TaskResult.subject_value) == subject.strip().lower())
    total = await s.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = await s.scalars(
        stmt.order_by(TaskResult.created_at.desc())
        .limit(max(1, min(limit, 100)))
        .offset(max(0, offset))
    )
    return list(rows), int(total)


async def set_digest(
    s: AsyncSession,
    result_id: str,
    *,
    headline: str,
    summary: str,
    highlights: list[dict[str, str]],
) -> None:
    """Zapisuje opis wyniku przygotowany przez AI (tytuł rozpoznawczy, krótki opis, najważniejsze informacje)."""
    result = await s.get(TaskResult, result_id)
    if result is None:
        return
    result.headline = " ".join(headline.split())[:200]
    result.summary = " ".join(summary.split())[:600]
    result.highlights = [
        {"label": str(h["label"]).strip()[:40], "value": str(h["value"]).strip()[:80]}
        for h in highlights[:5]
        if str(h.get("label", "")).strip() and str(h.get("value", "")).strip()
    ]


async def get_result(s: AsyncSession, actor: Principal, result_id: str) -> TaskResult:
    """Cudzy wynik wygląda jak nieistniejący (404), chyba że pytasz jako administrator."""
    result = await s.get(TaskResult, result_id)
    if result is None or (not actor.can("*") and result.owner_id != actor.user_id):
        raise NotFound("wynik zadania", result_id)
    return result


async def rename_result(
    s: AsyncSession, actor: Principal, result_id: str, *, name: str, note: str
) -> TaskResult:
    """Własna nazwa i opis wyniku (puste wracają do opisu od AI). Zmienia właściciel albo administrator."""
    result = await get_result(s, actor, result_id)
    result.custom_name = " ".join(name.split())[:200]
    result.custom_note = note.strip()[:2000]
    return result


async def mark_read(s: AsyncSession, actor: Principal, result_id: str) -> TaskResult:
    result = await get_result(s, actor, result_id)
    if result.read_at is None and result.owner_id == actor.user_id:
        result.read_at = utcnow()
    return result


async def result_processes(s: AsyncSession, actor: Principal) -> list[str]:
    """Nazwy procesów, które zostawiły wyniki (do filtra)."""
    stmt = select(TaskResult.process_name).distinct().order_by(TaskResult.process_name)
    if (clause := _visible(actor)) is not None:
        stmt = stmt.where(clause)
    return [name for name in await s.scalars(stmt) if name]


def _shelf() -> Any:
    """Folder procesu, w którym wynik leży (po przeniesieniu inny niż proces pochodzenia)."""
    return func.coalesce(TaskResult.shelf, TaskResult.process_name)


async def _labels(s: AsyncSession, actor: Principal) -> dict[str, str]:
    rows = await s.scalars(select(ResultShelf).where(ResultShelf.owner_id == actor.user_id))
    return {r.process_name: r.label for r in rows}


async def result_folders(s: AsyncSession, actor: Principal) -> list[dict[str, Any]]:
    """Foldery wyników: proces (z własną nazwą), liczba wyników, nieprzeczytane i data ostatniego (najnowsze
    na górze). Wyniki przeniesione do własnych folderów liczy ``own_folder_counts``."""
    unread = func.sum(
        case((TaskResult.read_at.is_(None) & (TaskResult.owner_id == actor.user_id), 1), else_=0)
    )
    last = func.max(TaskResult.created_at)
    shelf = _shelf()
    stmt = (
        select(shelf, func.count(), unread, last)
        .where(TaskResult.folder_id.is_(None))
        .group_by(shelf)
        .order_by(last.desc())
    )
    if (clause := _visible(actor)) is not None:
        stmt = stmt.where(clause)
    labels = await _labels(s, actor)
    return [
        {
            "name": name or "",
            "label": labels.get(name or "", ""),
            "count": int(n),
            "unread": int(u or 0),
            "last": at.isoformat() if at else None,
        }
        for name, n, u, at in (await s.execute(stmt)).all()
    ]


async def own_folder_counts(s: AsyncSession, actor: Principal) -> dict[str, int]:
    """Liczba wyników w każdym własnym folderze."""
    stmt = (
        select(TaskResult.folder_id, func.count())
        .where(TaskResult.folder_id.is_not(None))
        .group_by(TaskResult.folder_id)
    )
    if (clause := _visible(actor)) is not None:
        stmt = stmt.where(clause)
    return {str(folder): int(n) for folder, n in (await s.execute(stmt)).all()}


async def rename_shelf(s: AsyncSession, actor: Principal, process: str, label: str) -> None:
    """Własna nazwa folderu procesu. Pusta przywraca nazwę procesu."""
    process, label = process[:120], " ".join(label.split())[:120]
    row = await s.get(ResultShelf, (actor.user_id, process))
    if not label or label == process:
        if row is not None:
            await s.delete(row)
    elif row is None:
        s.add(ResultShelf(owner_id=actor.user_id, process_name=process, label=label))
    else:
        row.label = label
    await s.flush()


async def move_result(
    s: AsyncSession,
    actor: Principal,
    result_id: str,
    *,
    folder_id: str | None = None,
    process: str | None = None,
) -> TaskResult:
    """Przenosi wynik do własnego folderu albo do folderu procesu. Bez obu wraca do folderu swojego procesu.
    Proces, z którego wynik pochodzi (``process_name``), się nie zmienia."""
    result = await get_result(s, actor, result_id)
    if folder_id:
        folder = await identity_folders.get(s, actor, folder_id)
        if folder.scope != "results" or folder.owner_id != result.owner_id:
            raise NotFound("folder", folder_id)
        result.folder_id = folder.id
    else:
        result.folder_id = None
        target = (process or "").strip()[:120]
        result.shelf = target if target and target != result.process_name else None
    await s.flush()
    return result


async def result_statuses(s: AsyncSession, actor: Principal) -> list[str]:
    stmt = select(TaskResult.status).distinct().order_by(TaskResult.status)
    if (clause := _visible(actor)) is not None:
        stmt = stmt.where(clause)
    return [status for status in await s.scalars(stmt) if status]


async def unread_count(s: AsyncSession, actor: Principal) -> int:
    stmt = select(func.count()).select_from(TaskResult).where(TaskResult.read_at.is_(None))
    stmt = stmt.where(TaskResult.owner_id == actor.user_id)
    return int(await s.scalar(stmt) or 0)


def result_to_dict(result: TaskResult, *, full: bool = False) -> dict[str, Any]:
    out: dict[str, Any] = {
        "id": result.id,
        "run_id": result.run_id,
        "step_id": result.step_id,
        "process_name": result.process_name,
        "title": result.title,
        "headline": result.headline,
        "custom_name": result.custom_name,
        "custom_note": result.custom_note,
        "summary": result.summary,
        "highlights": result.highlights,
        "created_at": result.created_at.isoformat(),
        "read": result.read_at is not None,
        "status": result.status,
        "folder_id": result.folder_id,
        "shelf": result.shelf,
        "subject": (
            {
                "object": result.subject_object,
                "key": result.subject_key,
                "value": result.subject_value,
            }
            if result.subject_value
            else None
        ),
    }
    if full:
        out |= {"form": result.form, "values": result.values, "sources": result.sources}
    return out
