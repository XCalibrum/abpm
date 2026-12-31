# SPDX-License-Identifier: LicenseRef-ABPM
"""Katalog procesów: szkic i publikacja, uwagi do grafu, wersje, porównanie, duplikowanie."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from sqlalchemy import and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import filter_expr, listing
from app.core.errors import Conflict, DomainError, Issue, NotFound
from app.core.revision import guarded, revision
from modules import agents, audit, objects, services
from modules.identity import Principal, access, folders, library
from modules.processes.diff import diff_specs
from modules.processes.models import Process, ProcessVersion
from modules.processes.spec import ProcessSpec
from modules.processes.validation import validate

COPY_SUFFIX = " (kopia)"


async def _agents(s: AsyncSession, spec: ProcessSpec) -> dict[str, agents.Agent]:
    ids = spec.agent_ids()
    if not ids:
        return {}
    return {a.id: a for a in await s.scalars(select(agents.Agent).where(agents.Agent.id.in_(ids)))}


async def _callees(s: AsyncSession, process_ids: list[str]) -> dict[str, list[str]]:
    """Dla procesów: identyfikatory podprocesów wołanych z ich definicji."""
    out: dict[str, list[str]] = {}
    for p in await s.scalars(select(Process).where(Process.id.in_(process_ids))):
        out[p.id] = [
            st["process_id"]
            for st in (p.spec or {}).get("steps", [])
            if st.get("kind") == "subprocess" and st.get("process_id")
        ]
    return out


async def _subprocess_issues(
    s: AsyncSession, spec: ProcessSpec, process_id: str | None
) -> list[Issue]:
    """Podproces: musi istnieć, nie może wołać samego siebie ani tworzyć cyklu procesów."""
    found: list[Issue] = []
    calls = {i: st for i, st in enumerate(spec.steps) if st.kind == "subprocess" and st.process_id}
    if not calls:
        return found
    graph: dict[str, list[str]] = {}
    frontier = {st.process_id for st in calls.values() if st.process_id}
    visited: set[str] = set()
    while frontier:
        visited |= frontier
        found_now = await _callees(s, list(frontier))
        graph.update(found_now)
        frontier = {c for cs in found_now.values() for c in cs} - visited

    def reaches(start: str, goal: str, seen: set[str]) -> bool:
        if start == goal:
            return True
        if start in seen:
            return False
        seen.add(start)
        return any(reaches(n, goal, seen) for n in graph.get(start, []))

    for i, st in calls.items():
        pid = st.process_id or ""
        path, params = f"steps.{i}.process_id", {"step": st.id}
        if process_id and pid == process_id:
            found.append(
                Issue(
                    "processes.subprocess_self",
                    "Proces nie może uruchamiać samego siebie.",
                    path,
                    params,
                )
            )
        elif pid not in graph:
            found.append(
                Issue(
                    "processes.subprocess_gone",
                    "Wybrany proces nie istnieje — wskaż inny.",
                    path,
                    params,
                )
            )
        elif (target := await s.get(Process, pid)) is not None and target.published_version is None:
            found.append(
                Issue(
                    "processes.subprocess_unpublished",
                    f"Podproces „{target.name}” nie jest opublikowany — opublikuj go najpierw.",
                    path,
                    params,
                )
            )
        elif process_id and reaches(pid, process_id, set()):
            found.append(
                Issue(
                    "processes.subprocess_cycle",
                    "Ten podproces uruchamia (pośrednio) proces nadrzędny — powstałaby pętla.",
                    path,
                    params,
                )
            )
    return found


async def issues(
    s: AsyncSession,
    spec: ProcessSpec,
    process_id: str | None = None,
    *,
    known: dict[str, agents.Agent] | None = None,
) -> list[Issue]:
    """Wszystko, co blokuje uruchomienie: graf + agenci, których już nie ma + poprawne podprocesy.
    ``known``: agenci już wczytani (lista), może być ich więcej niż w tej definicji."""
    if known is None:
        known = await _agents(s, spec)
    missing = [
        Issue(
            "processes.agent_missing",
            f"Agent z toru „{p.name or p.id}” nie istnieje — wybierz innego.",
            f"pools.{i}.agent_id",
            {"pool": p.id},
        )
        for i, p in enumerate(spec.pools)
        if p.agent_id and p.agent_id not in known
    ]
    missing += [
        Issue(
            "processes.agent_missing",
            f"Agent punktu kontrolnego „{c.title}” nie istnieje. Wybierz innego.",
            f"checkpoints.{i}.agent_id",
            {"checkpoint": c.id},
        )
        for i, c in enumerate(spec.checkpoints)
        if c.agent_id and c.agent_id not in known
    ]
    return (
        missing
        + validate(spec)
        + await _subprocess_issues(s, spec, process_id)
        + await _error_process_issues(s, spec, process_id)
        + await _subprocess_param_issues(s, spec)
        + await _match_field_issues(s, spec)
        + await _record_input_issues(s, spec)
        + await _service_call_issues(s, spec)
    )


async def _service_call_issues(s: AsyncSession, spec: ProcessSpec) -> list[Issue]:
    """Krok „Wywołaj usługę” zgadza się z definicją usługi: usługa i operacja istnieją, operacja jest włączona,
    argumenty mapują się na jej parametry i ciało, a każdy wymagany argument ma źródło."""
    found: list[Issue] = []
    for i, st in enumerate(spec.steps):
        if st.kind != "service_call" or not st.service_id or not st.service_operation:
            continue  # braki w kroku zgłasza walidacja grafu
        path, params, name = f"steps.{i}.call_params", {"step": st.id}, st.title

        def issue(code: str, message: str, where: str = path) -> None:
            found.append(Issue(f"processes.{code}", message, where, params))  # noqa: B023

        try:
            svc = await services.get(s, st.service_id)
        except DomainError:
            issue("service_gone", f"Usługa kroku „{name}” już nie istnieje. Wybierz inną.")
            continue
        op = services.operations_of(svc).get(st.service_operation)
        if op is None:
            issue(
                "service_operation_gone",
                f"Usługa „{svc.name}” nie ma już operacji „{st.service_operation}” (krok „{name}”).",
            )
            continue
        if not op.enabled:
            issue(
                "service_operation_off",
                f"Operacja „{op.title or st.service_operation}” jest wyłączona (krok „{name}”).",
            )
        schema = op.input_schema()
        props: dict[str, Any] = schema.get("properties") or {}
        mapped = {k for k, v in st.call_params.items() if v.strip()}
        for key in sorted(st.call_params):
            head = key.split(".")[0]
            if head not in props or (head != "body" and "." in key):
                issue(
                    "service_params_changed",
                    f"Operacja „{op.title or st.service_operation}” nie ma argumentu „{key}” (krok „{name}”). Popraw argumenty.",
                )
        body_given = {k for k in mapped if k == "body" or k.startswith("body.")}
        missing: list[str] = []
        for key in schema.get("required") or []:
            if key == "body":
                if not body_given:
                    missing.append("body")
            elif key not in mapped:
                missing.append(key)
        raw_body = props.get("body")
        body_schema: dict[str, Any] = raw_body if isinstance(raw_body, dict) else {}
        if body_given and "body" not in mapped:
            given = {k.split(".")[1] for k in body_given if "." in k}
            missing += [f"body.{k}" for k in body_schema.get("required") or [] if k not in given]
        if missing:
            labels = {p.name: p.label for p in op.params}
            issue(
                "service_params_missing",
                f"Podaj wartości wymaganych argumentów w kroku „{name}”: "
                + ", ".join(labels.get(k, k) for k in missing)
                + ".",
            )
    return found


async def _record_input_issues(s: AsyncSession, spec: ProcessSpec) -> list[Issue]:
    """Parametry „Rekord obiektu” (w tym start „Z obiektu”) wskazują obiekt, który istnieje i jest opublikowany."""
    found: list[Issue] = []
    for f in spec.inputs.input_fields():
        if f.type != "record" or not f.object_id:
            continue
        try:
            await objects.get_live(s, f.object_id)
        except DomainError:
            found.append(
                Issue(
                    "processes.record_object_missing",
                    f"Obiekt parametru „{f.label}” nie istnieje albo nie jest opublikowany.",
                    "inputs",
                    {"field": f.key},
                )
            )
    return found


async def _match_field_issues(s: AsyncSession, spec: ProcessSpec) -> list[Issue]:
    """Reguły dopasowania rekordu szukają tylko po polach obiektu, które istnieją i są unikalne albo filtrowalne."""
    found: list[Issue] = []
    for i, st in enumerate(spec.steps):
        if st.kind != "object_save" or st.record_mode != "upsert" or not st.record_match:
            continue
        if not st.object_id:
            continue  # brak obiektu zgłasza walidacja grafu
        try:
            obj = await objects.get_live(s, st.object_id)
        except DomainError:
            continue  # obiekt usunięty albo szkic: zgłasza to zapis kroku
        fields = {f["key"]: f for f in objects.to_dict(obj)["fields"]}
        for n, rule in enumerate(st.record_match):
            for c in filter_expr.conditions(rule.filters):
                f = fields.get(c.field)
                if c.field and (f is None or not (f.get("unique") or f.get("filterable"))):
                    found.append(
                        Issue(
                            "processes.object_match_field",
                            f"Reguła {n + 1} w kroku „{st.title}” szuka po polu „{c.field}”, "
                            "którego obiekt nie ma albo które nie jest unikalne ani filtrowalne.",
                            f"steps.{i}.record_match.{n}",
                            {"step": st.id},
                        )
                    )
    return found


async def _subprocess_param_issues(s: AsyncSession, spec: ProcessSpec) -> list[Issue]:
    """Parametry podprocesu: wymagane mają źródło albo jest polecenie dla AI, mapowanie zgadza się z ``inputs``."""
    found: list[Issue] = []
    for i, st in enumerate(spec.steps):
        if st.kind != "subprocess" or not st.process_id:
            continue
        target = await s.get(Process, st.process_id)
        if target is None or target.published_version is None:
            continue  # brak albo szkic zgłasza ``_subprocess_issues``
        child = await published_spec(s, target)
        fields = {f.key: f for f in child.inputs.input_fields()}
        path, params = f"steps.{i}.param_map", {"step": st.id}
        mapped = {k for k, v in st.param_map.items() if v.strip()}
        stale = sorted(
            k
            for k in st.param_map
            if k not in fields
            and not (k.split(".")[0] in fields and fields[k.split(".")[0]].type == "record")
        )
        if stale:
            found.append(
                Issue(
                    "processes.subprocess_params_changed",
                    f"Podproces „{target.name}” nie ma już parametrów: {', '.join(stale)}. "
                    "Popraw parametry w kroku.",
                    path,
                    params,
                )
            )
        if st.param_prompt.strip():
            continue
        missing: list[str] = []
        for key, field in fields.items():
            if key in mapped:
                continue
            given = {k.split(".", 1)[1] for k in mapped if k.startswith(f"{key}.")}
            if field.type == "record" and given:
                # rekord podany polami: potrzebne są wszystkie wymagane pola obiektu
                missing += [
                    f"{field.label}: {x}" for x in await _required_fields(s, field.object_id, given)
                ]
            elif field.required:
                missing.append(field.label)
        if missing:
            found.append(
                Issue(
                    "processes.subprocess_params_missing",
                    f"Podaj wartości wymaganych parametrów podprocesu „{target.name}”: "
                    f"{', '.join(missing)}, albo napisz polecenie dla AI.",
                    path,
                    params,
                )
            )
    return found


async def _required_fields(s: AsyncSession, object_id: str, given: set[str]) -> list[str]:
    """Etykiety wymaganych pól obiektu, których nie ma wśród ``given``."""
    try:
        obj = await objects.get_live(s, object_id)
    except DomainError:
        return []  # brak obiektu zgłasza ``_record_input_issues`` w podprocesie
    return [
        f["label"]
        for f in obj.fields
        if f.get("required") and not f.get("hidden") and f["key"] not in given
    ]


async def _error_process_issues(
    s: AsyncSession, spec: ProcessSpec, process_id: str | None
) -> list[Issue]:
    """Własny proces obsługi błędów: istniejący, opublikowany i inny niż ten proces."""
    pid = spec.error_process_id
    if spec.error_handling != "process" or not pid:
        return []
    path = "error_process_id"
    if process_id and pid == process_id:
        return [
            Issue(
                "processes.error_process_self",
                "Proces nie może obsługiwać własnych błędów. Wybierz inny proces.",
                path,
                {},
            )
        ]
    target = await s.get(Process, pid)
    if target is None:
        return [
            Issue(
                "processes.error_process_gone",
                "Proces obsługi błędów nie istnieje. Wskaż inny.",
                path,
                {},
            )
        ]
    if target.published_version is None:
        return [
            Issue(
                "processes.error_process_unpublished",
                f"Proces obsługi błędów „{target.name}” nie jest opublikowany. Opublikuj go najpierw.",
                path,
                {},
            )
        ]
    return []


async def _check_name(s: AsyncSession, name: str, except_id: str | None = None) -> None:
    stmt = select(Process.id).where(func.lower(Process.name) == name.lower())
    if except_id:
        stmt = stmt.where(Process.id != except_id)
    if await s.scalar(stmt):
        raise Conflict("processes.exists", "Proces o tej nazwie już istnieje.")


def _audit(s: AsyncSession, actor: Principal, action: str, p: Process, **data: Any) -> None:
    audit.record(
        s,
        action=action,
        actor_type=audit.ActorType.USER,
        actor_id=actor.user_id,
        target_type="process",
        target_id=p.id,
        data={"name": p.name, **data},
    )


async def _check_access(
    s: AsyncSession, actor: Principal, spec: ProcessSpec, before: ProcessSpec | None = None
) -> None:
    """Agenci pooli, usługi kroków i wołane procesy działają z narzędziami i poświadczeniami właściciela: przy
    zapisie wolno wskazać tylko to, co się widzi. Wskazania zapisane wcześniej zostają."""
    old = before or ProcessSpec(name=spec.name)
    await access.ensure_usable(s, actor, agents.Agent, spec.agent_ids(), "pools", old.agent_ids())
    await access.ensure_usable(
        s, actor, services.Service, _service_ids(spec), "steps", _service_ids(old)
    )
    await access.ensure_usable(s, actor, Process, _process_ids(spec), "steps", _process_ids(old))
    await objects.access.ensure_usable_refs(
        s, actor, spec.model_dump(), "steps", before.model_dump() if before else None
    )


def _service_ids(spec: ProcessSpec) -> list[str]:
    return [st.service_id for st in spec.steps if st.kind == "service_call" and st.service_id]


def _process_ids(spec: ProcessSpec) -> list[str]:
    ids = [st.process_id for st in spec.steps if st.kind == "subprocess" and st.process_id]
    return [*ids, spec.error_process_id] if spec.error_process_id else ids


def _turns_shell_on(spec: ProcessSpec, before: dict[str, Any] | None, allowed: bool) -> None:
    """Powłokę przy danych spoza firmy (A46) włącza tylko człowiek w edytorze procesu."""
    if spec.foreign_shell and not (before or {}).get("foreign_shell") and not allowed:
        raise DomainError(
            "processes.foreign_shell",
            "Powłokę przy danych spoza firmy włącza tylko człowiek w edytorze procesu.",
            status_code=403,
        )


def _audit_shell(
    s: AsyncSession, actor: Principal, process: Process, before: dict[str, Any] | None
) -> None:
    now = bool((process.spec or {}).get("foreign_shell"))
    if now != bool((before or {}).get("foreign_shell")):
        _audit(s, actor, "process.foreign_shell", process, enabled=now)


async def create(
    s: AsyncSession, actor: Principal, spec: ProcessSpec, *, allow_shell: bool = False
) -> Process:
    """Nowy proces to szkic bez wersji: dopiero „Opublikuj” tworzy wersję, według której działają przebiegi."""
    _turns_shell_on(spec, None, allow_shell)
    await _check_name(s, spec.name)
    await _check_access(s, actor, spec)
    process = Process(name=spec.name, spec=spec.model_dump(), owner_id=actor.user_id, version=0)
    s.add(process)
    await s.flush()
    _audit(s, actor, "process.create", process)
    _audit_shell(s, actor, process, None)
    return process


def _stored_spec(process: Process) -> ProcessSpec | None:
    try:
        return ProcessSpec.model_validate(process.spec)
    except ValueError:
        return None  # zapis sprzed zmiany schematu: kontrolujemy wtedy wszystkie wskazania


async def get(s: AsyncSession, process_id: str) -> Process:
    process = await s.get(Process, process_id)
    if process is None:
        raise NotFound("proces", process_id)
    return process


async def update(
    s: AsyncSession,
    actor: Principal,
    process_id: str,
    spec: ProcessSpec,
    base: str | None = None,
    *,
    allow_shell: bool = False,
) -> Process:
    """Zapis zmienia tylko szkic. Opublikowana wersja (i działające przebiegi) zostaje bez zmian.

    ``base`` to ``revision`` szkicu, na którym pracował zapisujący (``app.core.revision``)."""
    async with guarded(
        s,
        Process,
        process_id,
        base,
        lambda p: p.spec,
        kind="processes",
        what="proces",
        subject="Proces zmienił się",
    ):
        process = await get(s, process_id)
        await _check_name(s, spec.name, process.id)
        data = spec.model_dump()
        if data != process.spec:
            before = process.spec
            _turns_shell_on(spec, before, allow_shell)
            await _check_access(s, actor, spec, _stored_spec(process))
            process.name, process.spec = spec.name, data
            _audit(s, actor, "process.update", process)
            _audit_shell(s, actor, process, before)
    return process


async def duplicate(s: AsyncSession, actor: Principal, process_id: str) -> Process:
    source = await get(s, process_id)
    spec = ProcessSpec.model_validate(source.spec)
    base = spec.name[: 120 - len(COPY_SUFFIX) - 3] + COPY_SUFFIX
    name, n = base, 2
    while await s.scalar(select(Process.id).where(func.lower(Process.name) == name.lower())):
        name, n = f"{base} {n}", n + 1
    # kopia zaczyna bez wyjątku dla powłoki: nowy właściciel włącza go sam
    return await create(s, actor, spec.model_copy(update={"name": name, "foreign_shell": False}))


async def delete(s: AsyncSession, actor: Principal, process_id: str) -> None:
    process = await get(s, process_id)
    await s.delete(process)
    _audit(s, actor, "process.delete", process)


#: rodzaje kroków, na których pracuje człowiek (zadanie agenta liczy się, gdy wymaga akceptacji wyniku)
HUMAN_STEP_KINDS = frozenset({"manual", "review"})


def trigger_kind_of(spec: dict[str, Any]) -> str:
    """Rodzaj elementu startowego z zapisanego JSON (dawny „schedule” to dziś start ręczny)."""
    kind = str((spec.get("trigger") or {}).get("kind") or "manual")
    return "manual" if kind == "schedule" else kind


def has_human_tasks(spec: dict[str, Any]) -> bool:
    """Czy w procesie ktoś dostaje zadanie: krok manualny, podgląd, akceptacja wyniku agenta albo poprawki z
    punktu kontrolnego."""
    return bool(spec.get("checkpoints")) or any(
        st.get("kind") in HUMAN_STEP_KINDS or (st.get("kind") == "task" and st.get("approval"))
        for st in spec.get("steps") or []
    )


@dataclass(frozen=True)
class ProcessFilters:
    """Filtry listy procesów, liczone z bieżącej definicji (szkicu), tej samej, którą pokazuje kafelek."""

    trigger: str = ""
    human_tasks: bool | None = None
    published: bool | None = None
    agent_id: str = ""

    @property
    def needs_spec(self) -> bool:
        return bool(self.trigger or self.agent_id) or self.human_tasks is not None

    @property
    def active(self) -> bool:
        return self.needs_spec or self.published is not None

    def matches(self, process: Any) -> bool:
        """``process``: encja albo wiersz z ``published_version`` i (gdy ``needs_spec``) ``spec``."""
        spec = process.spec if self.needs_spec else {}
        if self.trigger and trigger_kind_of(spec) not in listing.picked(self.trigger):
            return False
        if self.human_tasks is not None and has_human_tasks(spec) != self.human_tasks:
            return False
        if self.published is not None and (process.published_version is not None) != self.published:
            return False
        agents = listing.picked(self.agent_id)
        return not agents or any(
            p.get("agent_id") in agents
            for p in [*(spec.get("pools") or []), *(spec.get("checkpoints") or [])]
        )


async def list_processes(
    s: AsyncSession, actor: Principal | None = None, **filters: Any
) -> list[Process]:
    """Lista procesów; z ``actor`` — tylko widoczne dla niego (z filtrami scope/folder_id/tag/q)."""
    stmt = select(Process).order_by(func.lower(Process.name))
    if actor is not None:
        stmt = library.apply_filters(stmt, Process, actor, **filters)
    return list(await s.scalars(stmt))


async def startable_ids(s: AsyncSession, ids: list[str]) -> set[str]:
    """Spośród ``ids``: procesy, które człowiek może uruchomić z listy. Opublikowane, start inny niż „inny proces”
    i zdarzenie, a opublikowana definicja (ta, która wystartuje) nie ma uwag."""
    published: dict[str, ProcessSpec] = {}
    for start in range(0, len(ids), 900):
        rows = await s.execute(
            select(ProcessVersion.process_id, ProcessVersion.spec)
            .join(
                Process,
                and_(
                    Process.id == ProcessVersion.process_id,
                    Process.published_version == ProcessVersion.version,
                ),
            )
            .where(Process.id.in_(ids[start : start + 900]))
        )
        for process_id, raw in rows.all():
            if trigger_kind_of(raw or {}) not in ("process", "event"):
                published[process_id] = ProcessSpec.model_validate(raw)
    wanted = list(dict.fromkeys(i for spec in published.values() for i in spec.agent_ids()))
    known = {a.id: a for a in await listing.load_in_order(s, agents.Agent, wanted)}
    return {
        process_id
        for process_id, spec in published.items()
        if not await issues(s, spec, process_id, known=known)
    }


async def page_processes(
    s: AsyncSession,
    actor: Principal,
    *,
    scope: str = "all",
    folder_id: str | None = None,
    tag: str | None = None,
    ids: list[str] | None = None,
    exclude: list[str] | None = None,
    filters: ProcessFilters | None = None,
    first_trigger: str = "",
    startable: bool = False,
    in_folder: str | None = None,
    q: str = "",
    letter: str = "",
    sort: listing.SortKey = "name",
    direction: listing.SortDir | None = None,
    limit: int | None = None,
    offset: int = 0,
) -> listing.Listed[Process]:
    """Strona listy procesów. Uprawnienia, zakres, folder i tag zawęża SQL (przed stroną), a definicje (``spec``)
    czytane są tylko dla pozycji ze strony (i dla wierszy objętych filtrem po definicji)."""
    filters = filters or ProcessFilters()
    columns: list[Any] = [
        Process.id,
        Process.name,
        Process.folder_id,
        Process.created_at,
        Process.updated_at,
        Process.published_version,
    ]
    if filters.needs_spec or first_trigger:
        columns.append(Process.spec)
    stmt = library.apply_filters(
        select(*columns).order_by(func.lower(Process.name)),
        Process,
        actor,
        scope=scope,
        folder_id=folder_id,
        tag=tag,
        ids=ids,
    )
    if exclude:
        stmt = stmt.where(Process.id.not_in(exclude))
    rows: list[Any] = list((await s.execute(stmt)).all())
    if startable:
        ready = await startable_ids(s, [r.id for r in rows])
        rows = [r for r in rows if r.id in ready]
    found = listing.arrange(
        rows,
        known_folders=(
            [f.id for f in await folders.list_for(s, actor, "processes")] if in_folder else ()
        ),
        in_folder=in_folder,
        q=q,
        match=filters.matches if filters.active else None,
        first=(lambda r: trigger_kind_of(r.spec) == first_trigger) if first_trigger else None,
        letter=letter,
        sort=sort,
        direction=direction,
        limit=limit,
        offset=offset,
    )
    return listing.Listed(
        await listing.load_in_order(s, Process, [r.id for r in found.items]),
        found.total,
        found.letters,
        found.folder_counts,
        found.all_total,
    )


async def get_for(
    s: AsyncSession, actor: Principal, process_id: str, *, edit: bool = False
) -> Process:
    """Proces z kontrolą dostępu: cudzy prywatny = 404, cudzy publiczny do edycji = 403."""
    process = await get(s, process_id)
    (access.ensure_edit if edit else access.ensure_view)(actor, process, "proces")
    return process


async def publish_issues(s: AsyncSession, process: Process) -> list[Issue]:
    """Publiczny proces działa tylko z publicznymi agentami i podprocesami — inaczej inni nie mogliby go uruchomić."""
    spec = ProcessSpec.model_validate(process.spec)
    found: list[Issue] = []
    for agent in (await _agents(s, spec)).values():
        if agent.visibility != "public":
            found.append(
                Issue(
                    "processes.publish_agent",
                    f"Agent „{agent.name}” jest prywatny — opublikuj go albo wybierz innego.",
                    "pools",
                    {"agent": agent.id},
                )
            )
    sub_ids = [st.process_id for st in spec.steps if st.kind == "subprocess" and st.process_id]
    for pid in dict.fromkeys(sub_ids):
        sub = await s.get(Process, pid)
        if sub is not None and sub.visibility != "public":
            found.append(
                Issue(
                    "processes.publish_subprocess",
                    f"Podproces „{sub.name}” jest prywatny — opublikuj go najpierw.",
                    "steps",
                    {"process": sub.id},
                )
            )
    return found


async def versions(s: AsyncSession, process_id: str) -> list[ProcessVersion]:
    await get(s, process_id)
    rows = await s.scalars(
        select(ProcessVersion)
        .where(ProcessVersion.process_id == process_id)
        .order_by(ProcessVersion.version.desc())
    )
    return list(rows)


async def get_version(s: AsyncSession, process_id: str, version: int) -> ProcessSpec:
    return ProcessSpec.model_validate((await _version_row(s, process_id, version)).spec)


async def _version_row(s: AsyncSession, process_id: str, version: int) -> ProcessVersion:
    row = await s.scalar(
        select(ProcessVersion).where(
            ProcessVersion.process_id == process_id, ProcessVersion.version == version
        )
    )
    if row is None:
        raise NotFound("wersja procesu", f"{process_id}@{version}")
    return row


async def version_detail(s: AsyncSession, process_id: str, version: int) -> dict[str, Any]:
    row = await _version_row(s, process_id, version)
    return {**_version_out(row), "spec": row.spec}


def _version_out(v: ProcessVersion) -> dict[str, Any]:
    return {
        "version": v.version,
        "note": v.note,
        "created_at": v.created_at.isoformat(),
        "created_by": v.created_by,
    }


async def _published_row(s: AsyncSession, process: Process) -> ProcessVersion | None:
    if process.published_version is None:
        return None
    return await s.scalar(
        select(ProcessVersion).where(
            ProcessVersion.process_id == process.id,
            ProcessVersion.version == process.published_version,
        )
    )


async def published_spec(s: AsyncSession, process: Process) -> ProcessSpec:
    """Definicja, według której działa proces (przebiegi, wyzwalacze, podprocesy). Jedyny punkt tej zasady.
    Proces bez publikacji nie startuje (409)."""
    row = await _published_row(s, process)
    if row is None:
        raise DomainError(
            "processes.not_published",
            "Ten proces nie jest opublikowany. Otwórz go w edytorze i użyj „Opublikuj”.",
            status_code=409,
        )
    return ProcessSpec.model_validate(row.spec)


async def published_specs(s: AsyncSession) -> list[tuple[Process, dict[str, Any]]]:
    """Wszystkie opublikowane procesy z ich opublikowaną definicją (JSON), jednym zapytaniem. Dla wyzwalaczy
    i formularzy publicznych, które nie mogą widzieć szkicu."""
    rows = await s.execute(
        select(Process, ProcessVersion.spec)
        .join(
            ProcessVersion,
            (ProcessVersion.process_id == Process.id)
            & (ProcessVersion.version == Process.published_version),
        )
        .order_by(Process.name)
    )
    return [(p, dict(spec or {})) for p, spec in rows.all()]


def _has_constant(spec: ProcessSpec, key: str) -> bool:
    value = spec.trigger.params.get(key)
    return spec.trigger.kind != "event" and value not in (None, "", [])


async def accepting_record(
    s: AsyncSession, actor: Principal, object_id: str
) -> list[dict[str, Any]]:
    """Procesy do uruchomienia na rekordzie obiektu: widoczne, opublikowane, bez uwag, startowane przez człowieka
    albo zdarzenie, z parametrem wejściowym „rekord” tego obiektu. ``direct``: poza rekordem nic nie trzeba podać."""
    visible = {p.id for p in await list_processes(s, actor)}
    out: list[dict[str, Any]] = []
    for process, raw in await published_specs(s):
        if process.id not in visible:
            continue
        spec = ProcessSpec.model_validate(raw)
        if spec.trigger.kind not in ("manual", "form", "event", "object"):
            continue
        fields = spec.inputs.input_fields()
        target = next((f for f in fields if f.type == "record" and f.object_id == object_id), None)
        if target is None or await issues(s, spec, process.id):
            continue
        out.append(
            {
                "id": process.id,
                "name": spec.name,
                "description": spec.description,
                "input_key": target.key,
                "direct": not any(
                    f.required
                    and f.key != target.key
                    and f.type != "boolean"
                    # stała wartość z bloczka startowego wystarcza, nikt nie musi jej wpisywać
                    and not _has_constant(spec, f.key)
                    for f in fields
                ),
            }
        )
    return out


async def has_unpublished_changes(s: AsyncSession, process: Process) -> bool:
    row = await _published_row(s, process)
    return row is None or row.spec != process.spec


async def publish(
    s: AsyncSession, actor: Principal, process_id: str, note: str = "", *, allow_shell: bool = False
) -> Process:
    """Szkic staje się nową wersją opublikowaną. Odmowa 422, gdy proces ma uwagi grafu (``ready=false``)."""
    process = await get(s, process_id)
    spec = ProcessSpec.model_validate(process.spec)
    found = await issues(s, spec, process.id)
    if found:
        raise DomainError(
            "processes.not_ready",
            "Proces ma uwagi do poprawy, więc nie można go opublikować.",
            issues=found,
            status_code=422,
        )
    published = await _published_row(s, process)
    _turns_shell_on(spec, published.spec if published else None, allow_shell)
    if not await has_unpublished_changes(s, process):
        raise Conflict(
            "processes.nothing_to_publish", "Szkic nie różni się od opublikowanej wersji."
        )
    process.version += 1
    process.published_version = process.version
    s.add(
        ProcessVersion(
            process_id=process.id,
            version=process.version,
            spec=process.spec,
            created_by=actor.user_id,
            note=note.strip()[:500],
        )
    )
    _audit(s, actor, "process.publish", process, version=process.version)
    return process


async def restore(s: AsyncSession, actor: Principal, process_id: str, version: int) -> Process:
    """Kopiuje definicję wersji do szkicu. Niczego nie publikuje."""
    process = await get(s, process_id)
    spec = await get_version(s, process_id, version)
    await _check_name(s, spec.name, process.id)
    before = process.spec
    process.name, process.spec = spec.name, spec.model_dump()
    _audit(s, actor, "process.restore", process, from_version=version)
    _audit_shell(s, actor, process, before)
    return process


async def discard_draft(s: AsyncSession, actor: Principal, process_id: str) -> Process:
    """Szkic wraca do wersji opublikowanej."""
    process = await get(s, process_id)
    row = await _published_row(s, process)
    if row is None:
        raise Conflict(
            "processes.not_published", "Proces nie ma opublikowanej wersji, do której można wrócić."
        )
    await _check_name(s, str(row.spec.get("name", process.name)), process.id)
    before = process.spec
    process.name, process.spec = str(row.spec.get("name", process.name)), dict(row.spec)
    _audit(s, actor, "process.discard_draft", process, version=row.version)
    _audit_shell(s, actor, process, before)
    return process


async def diff(
    s: AsyncSession, process_id: str, from_version: int | None, to_version: int | None
) -> dict[str, Any]:
    """Zmiany między wersjami. ``None`` oznacza szkic (aktualną definicję)."""
    process = await get(s, process_id)

    async def spec_of(version: int | None) -> dict[str, Any]:
        if version is None:
            return dict(process.spec)
        return dict((await _version_row(s, process_id, version)).spec)

    return {
        "from": from_version,
        "to": to_version,
        **diff_specs(await spec_of(from_version), await spec_of(to_version)),
    }


async def using_agent(s: AsyncSession, agent_id: str) -> list[str]:
    """Nazwy procesów, których poole wskazują agenta (np. ostrzeżenie przed usunięciem)."""
    return [
        p.name
        for p in await list_processes(s)
        if agent_id in ProcessSpec.model_validate(p.spec).agent_ids()
    ]


def _pool_out(spec: ProcessSpec, known: dict[str, agents.Agent]) -> list[dict[str, Any]]:
    out = []
    for p in spec.pools:
        agent = known.get(p.agent_id) if p.agent_id else None
        agent_spec = agents.AgentSpec.model_validate(agent.spec) if agent else None
        avatar = agent_spec.avatar.model_dump() if agent_spec else None
        out.append(
            {
                "id": p.id,
                "name": p.name or (agent.name if agent else ""),
                "agent_id": p.agent_id,
                "agent_name": agent.name if agent else None,
                "description": agent_spec.description if agent_spec else "",
                "avatar": avatar,
                "system": p.system,
                "error": p.error,
                "missing": not p.system and agent is None,
            }
        )
    return out


async def _out(
    s: AsyncSession,
    process: Process,
    *,
    full: bool,
    known: dict[str, agents.Agent] | None = None,
    changed: bool | None = None,
) -> dict[str, Any]:
    spec = ProcessSpec.model_validate(process.spec)
    if known is None:
        known = await _agents(s, spec)
    found = await issues(s, spec, process.id, known=known)
    if changed is None:
        changed = await has_unpublished_changes(s, process)
    out: dict[str, Any] = {
        **access.classification(process),
        "id": process.id,
        "name": spec.name,
        "description": spec.description,
        "pools": _pool_out(spec, known),
        "step_count": len([st for st in spec.steps if st.kind != "end"]),
        #: rodzaj startu (``process`` = proces pomocniczy, bez ręcznego uruchamiania)
        "trigger_kind": spec.trigger.kind,
        #: ktoś z ludzi dostaje zadanie (krok manualny, podgląd, akceptacja)
        "human_tasks": has_human_tasks(process.spec),
        "ready": not found,
        "issue_count": len(found),
        "version": process.version,
        "published_version": process.published_version,
        "has_unpublished_changes": changed,
        "updated_at": process.updated_at.isoformat(),
        "revision": revision(process.spec),
    }
    if full:
        out["spec"] = spec.model_dump()
        out["issues"] = [i.to_dict() for i in found]
    return out


async def summary(s: AsyncSession, process: Process) -> dict[str, Any]:
    return await _out(s, process, full=False)


async def summaries(s: AsyncSession, processes: list[Process]) -> list[dict[str, Any]]:
    """Kafelki listy. Agenci i opublikowane wersje całej strony czytane raz, nie osobno dla każdego procesu."""
    wanted = [i for p in processes for i in ProcessSpec.model_validate(p.spec).agent_ids()]
    known = {
        a.id: a for a in await listing.load_in_order(s, agents.Agent, list(dict.fromkeys(wanted)))
    }
    published: dict[str, dict[str, Any]] = {}
    ids = [p.id for p in processes if p.published_version is not None]
    for start in range(0, len(ids), 900):
        rows = await s.execute(
            select(ProcessVersion.process_id, ProcessVersion.spec)
            .join(
                Process,
                and_(
                    Process.id == ProcessVersion.process_id,
                    Process.published_version == ProcessVersion.version,
                ),
            )
            .where(Process.id.in_(ids[start : start + 900]))
        )
        published.update({pid: spec for pid, spec in rows.all()})
    return [
        await _out(
            s,
            p,
            full=False,
            known=known,
            changed=p.id not in published or published[p.id] != p.spec,
        )
        for p in processes
    ]


async def detail(s: AsyncSession, process: Process) -> dict[str, Any]:
    """Definicja + poole z rozwiązanymi agentami + uwagi blokujące uruchomienie."""
    return await _out(s, process, full=True)
