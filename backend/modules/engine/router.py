# SPDX-License-Identifier: LicenseRef-ABPM
"""API przebiegów procesów: start, lista, szczegóły, przerwanie."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import DomainError, NotFound
from app.deps import db_session, get_container
from app.wiring import Container
from modules import files, objects, processes
from modules.engine import links, protocol, samples, service, timeline_delta, visibility
from modules.engine.models import ProcessRun
from modules.forms import FieldType, Form, FormField
from modules.identity import Permission, Principal
from modules.identity.deps import current_user, require
from modules.processes import ProcessSpec

router = APIRouter(prefix="/process-runs", tags=["engine"])
forms_router = APIRouter(prefix="/forms", tags=["engine"])
run_perm = require(Permission.PROCESS_RUN)


class RecordRef(BaseModel):
    object_id: str = Field(min_length=1, max_length=36)
    record_id: str = Field(min_length=1, max_length=36)


class StartIn(BaseModel):
    process_id: str = Field(min_length=1, max_length=36)
    input: str = Field(default="", max_length=service.MAX_STORED_INPUT)
    summary: str = Field(default="", max_length=service.MAX_SUMMARY)
    #: wartości parametrów wejściowych procesu (``spec.inputs``)
    values: dict[str, Any] = Field(default_factory=dict)
    #: skąd start z UI: z listy przebiegów (``manual``) albo z rozmowy (``chat``)
    source: Literal["manual", "chat"] = "manual"
    #: rekordy obiektów dołączone do danych wejściowych (treść rekordu trafia do agentów)
    records: list[RecordRef] = Field(default_factory=list, max_length=20)
    #: id plików z magazynu (np. załączniki rozmowy), które agenci dostaną w ``attachments/``
    files: list[str] = Field(default_factory=list, max_length=20)
    #: krok, przed którym przebieg ma się zatrzymać
    stop_at: str | None = Field(default=None, max_length=40)


#: najwięcej rekordów w jednym uruchomieniu zbiorczym (ten sam limit ma UI)
MAX_BULK = 100


class BulkIn(BaseModel):
    process_id: str = Field(min_length=1, max_length=36)
    object_id: str = Field(min_length=1, max_length=36)
    record_ids: list[str] = Field(min_length=1, max_length=MAX_BULK)


class SuggestFormIn(BaseModel):
    #: bieżąca (także niezapisana) definicja procesu i krok podglądu, dla którego powstaje widok
    process: ProcessSpec
    step_id: str = Field(min_length=1, max_length=40)


@router.get("/by-record")
async def runs_by_record(
    object_id: str,
    record_id: str,
    limit: int = links.PAGE_SIZE,
    offset: int = 0,
    process_id: str | None = None,
    p: Principal = Depends(require(Permission.RECORD_VIEW)),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Strona procesów uruchomionych z kontekstem rekordu (stan przebiegu, bez migawki), opcjonalnie jednego procesu."""
    await objects.access.load(s, p, object_id)
    return await links.page_for_record(
        s, object_id, record_id, limit=limit, offset=offset, process_id=process_id, viewer=p
    )


@router.get("/by-record/summary")
async def runs_by_record_summary(
    object_id: str,
    record_id: str,
    p: Principal = Depends(require(Permission.RECORD_VIEW)),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Procesy rekordu zebrane per proces: liczba przebiegów, rozkład stanów, ostatni przebieg."""
    await objects.access.load(s, p, object_id)
    return {"items": await links.summary_for_record(s, object_id, record_id, viewer=p)}


@router.get("/by-record/{link_id}/snapshot")
async def run_record_snapshot(
    link_id: str,
    object_id: str,
    record_id: str,
    p: Principal = Depends(require(Permission.RECORD_VIEW)),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Stan rekordu z chwili powiązania z przebiegiem, ładowany dopiero na żądanie."""
    await objects.access.load(s, p, object_id)
    return {"snapshot": await links.snapshot_of(s, link_id, object_id, record_id, viewer=p)}


@router.get("/step-samples")
async def step_samples(
    process_id: str,
    step_id: str,
    _: Principal = Depends(require(Permission.PROCESS_MANAGE)),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Przykładowe dane kroku (ostatni przebieg albo MOCK narzędzi agenta) do drzewa pól w edytorze formularza."""
    process = await processes.get(s, process_id)
    spec = ProcessSpec.model_validate(process.spec)
    return await samples.step_samples(s, spec, process_id, step_id)


@router.post("/suggest-form")
async def suggest_form(
    body: SuggestFormIn,
    p: Principal = Depends(require(Permission.PROCESS_MANAGE)),
    c: Container = Depends(get_container),
) -> dict[str, Any]:
    """AI proponuje formularz widoku wyniku dla kroku podglądu (człowiek poprawia go w kreatorze)."""
    spec = body.process
    step = next((x for x in spec.steps if x.id == body.step_id), None)
    if step is None or step.kind != "review":
        raise NotFound("krok podglądu", body.step_id)
    prompt = protocol.suggest_form_prompt(
        process=spec.name,
        steps=[
            {"id": x.id, "kind": x.kind, "title": x.title, "instructions": x.instructions}
            for x in spec.steps
            if x.id != step.id and x.kind != "end"
        ],
        target=step.id,
    )
    answer = await c.runs.complete(prompt, timeout=90.0, kind="designer", owner_id=p.user_id)
    data = protocol.parse_form_json(answer)
    if data is None:
        raise DomainError(
            "engine.suggest_failed",
            "AI nie zwróciła formularza. Spróbuj ponownie albo zbuduj widok ręcznie.",
            status_code=422,
        )
    try:
        form = Form.model_validate(data)
    except ValueError as exc:
        raise DomainError(
            "engine.suggest_invalid",
            "AI zaproponowała formularz, którego nie da się użyć. Spróbuj ponownie.",
            technical=str(exc)[:300],
            status_code=422,
        ) from None
    known = {x.id for x in spec.steps}
    for f in form.all_fields():
        if f.source == "step" and f.step not in known:
            f.source, f.step = "manual", ""  # wiązanie z nieistniejącym krokiem wyczyść
    return {"form": form.model_dump()}


class SuggestFieldIn(BaseModel):
    #: rodzaj pola, który człowiek dodał do formularza, i jego opis słowami
    type: FieldType
    description: str = Field(min_length=3, max_length=1000)
    label: str = Field(default="", max_length=160)


class AssistTextIn(BaseModel):
    #: polecenie z małego okna asystenta, obecny tekst pola i jego format
    instruction: str = Field(min_length=2, max_length=1000)
    text: str = Field(default="", max_length=20_000)
    format: Literal["plain", "markdown"] = "plain"
    #: tło dla AI (np. ustawienia sub-agenta), nie jest częścią edytowanego tekstu
    context: str = Field(default="", max_length=12_000)


@forms_router.post("/assist-text")
async def assist_text(
    body: AssistTextIn,
    p: Principal = Depends(current_user),
    c: Container = Depends(get_container),
) -> dict[str, Any]:
    """Asystent AI pola tekstowego: nowy tekst według polecenia (nic nie jest zapisywane, pole podmienia UI)."""
    return {
        "text": await c.runs.assist_text(
            body.instruction, body.text, body.format, p.user_id, context=body.context
        )
    }


@forms_router.post("/suggest-field")
async def suggest_field(
    body: SuggestFieldIn,
    p: Principal = Depends(require(Permission.PROCESS_MANAGE)),
    c: Container = Depends(get_container),
) -> dict[str, Any]:
    """AI przygotowuje pole formularza z opisu słowami. Tylko propozycja: nic nie jest zapisywane, człowiek zatwierdza."""
    answer = await c.runs.complete(
        protocol.suggest_field_prompt(
            kind=body.type, description=body.description, label=body.label
        ),
        timeout=90.0,
        kind="designer",
        owner_id=p.user_id,
    )
    data = protocol.parse_form_json(answer)
    if data is None:
        raise DomainError(
            "engine.suggest_failed",
            "AI nie zwróciła pola. Zmień opis i spróbuj ponownie albo ustaw pole ręcznie.",
            status_code=422,
        )
    data["type"] = body.type
    try:
        field = FormField.model_validate({**data, "ai": False})
    except ValueError as exc:
        raise DomainError(
            "engine.suggest_invalid",
            "AI zaproponowała pole, którego nie da się użyć. Zmień opis i spróbuj ponownie.",
            technical=str(exc)[:300],
            status_code=422,
        ) from None
    return {"field": field.model_dump()}


@router.post("", status_code=201)
async def start_run(
    body: StartIn,
    p: Principal = Depends(run_perm),
    s: AsyncSession = Depends(db_session),
    c: Container = Depends(get_container),
) -> dict[str, Any]:
    if body.records:
        # treść rekordu widzi tylko ten, kto widzi dane obiektów
        p.require(Permission.RECORD_VIEW)
    attached: list[dict[str, Any]] = []
    for file_id in dict.fromkeys(body.files):
        stored = await files.get(s, file_id)
        if not await files.can_read(s, p, stored):
            raise NotFound("plik", file_id)
        attached.append(files.ref(stored))
    run = await c.engine.start(
        s,
        p,
        body.process_id,
        body.input,
        body.summary,
        body.values,
        {"kind": body.source, "label": ""},
        records=[(r.object_id, r.record_id) for r in body.records],
        stop_at=body.stop_at,
        files=attached,
    )
    return await service.detail(s, run)


@router.post("/bulk", status_code=201)
async def start_bulk(
    body: BulkIn,
    p: Principal = Depends(run_perm),
    s: AsyncSession = Depends(db_session),
    c: Container = Depends(get_container),
) -> dict[str, Any]:
    """Jeden przebieg na każdy rekord. Nadmiar czeka w kolejce na miejsce w puli, a błąd jednego
    rekordu nie zatrzymuje pozostałych."""
    p.require(Permission.RECORD_VIEW)
    accepting = await processes.accepting_record(s, p, body.object_id)
    target = next((a for a in accepting if a["id"] == body.process_id), None)
    if target is None or not target["direct"]:
        raise DomainError(
            "engine.bulk_not_possible",
            "Tego procesu nie da się uruchomić zbiorczo. Wybierz proces, który poza rekordem "
            "nie wymaga innych danych.",
            status_code=409,
        )
    started: list[dict[str, str]] = []
    failed: list[dict[str, str]] = []
    for record_id in dict.fromkeys(body.record_ids):
        try:
            # po cofnięciu poprzedniego startu obiekt trzeba wczytać na nowo
            await objects.access.load(s, p, body.object_id)
            obj = await objects.get_live(s, body.object_id)
            await objects.records.get_record(s, obj, record_id)
            run = await c.engine.start(
                s,
                p,
                body.process_id,
                values={target["input_key"]: record_id},
                source={"kind": "manual", "label": ""},
            )
            started.append({"record_id": record_id, "run_id": run.id})
        except DomainError as exc:
            await s.rollback()
            failed.append({"record_id": record_id, "message": exc.message})
    return {"started": started, "failed": failed}


async def _run(
    s: AsyncSession, c: Container, p: Principal, run_id: str, *, edit: bool = False
) -> ProcessRun:
    """Przebieg, do którego osoba ma dostęp (cudzy = 404, ``visibility``)."""
    return await visibility.ensure(s, p, await c.engine.get(s, run_id), edit=edit)


@router.get("")
async def list_runs(
    process_id: str | None = None,
    status: str = "",
    repair: bool = False,
    q: str = "",
    limit: int = 50,
    offset: int = 0,
    since: str = "",
    me: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Strona przebiegów; ``status`` = lista oddzielona przecinkami, ``q`` = fragment nazwy,
    ``since`` = początek okresu (ISO 8601)."""
    statuses = [x for x in status.split(",") if x]
    try:
        start = datetime.fromisoformat(since) if since else None
    except ValueError:
        raise DomainError("runs.bad_date", "Data musi być w formacie ISO 8601.") from None
    items, total = await service.list_runs(
        s,
        process_id,
        statuses=statuses,
        query=q,
        limit=limit,
        offset=offset,
        repair=repair,
        since=start,
        viewer=me,
    )
    return {"items": items, "total": total}


class DeleteIn(BaseModel):
    ids: list[str] = Field(min_length=1, max_length=200)


@router.post("/delete")
async def delete_runs(
    body: DeleteIn,
    p: Principal = Depends(run_perm),
    s: AsyncSession = Depends(db_session),
    c: Container = Depends(get_container),
) -> dict[str, Any]:
    """Zbiorowe usunięcie zakończonych przebiegów (409, jeśli którykolwiek jeszcze trwa)."""
    for run_id in dict.fromkeys(body.ids):
        await _run(s, c, p, run_id, edit=True)
    return {"deleted": await c.engine.delete_runs(s, p, body.ids)}


@router.delete("/{run_id}", status_code=204)
async def delete_run(
    run_id: str,
    p: Principal = Depends(run_perm),
    s: AsyncSession = Depends(db_session),
    c: Container = Depends(get_container),
) -> None:
    await _run(s, c, p, run_id, edit=True)
    await c.engine.delete_runs(s, p, [run_id])


@router.get("/{run_id}")
async def get_run(
    run_id: str,
    me: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
    c: Container = Depends(get_container),
) -> dict[str, Any]:
    return await service.detail(s, await _run(s, c, me, run_id))


@router.get("/{run_id}/timeline")
async def get_timeline(
    run_id: str,
    since: str = "",
    me: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
    c: Container = Depends(get_container),
) -> dict[str, Any]:
    """Zdarzenia przebiegu w kolejności wykonania (oś czasu): czasy, runda, wynik i przejście. ``since`` =
    ``cursor`` z poprzedniej odpowiedzi: wracają wtedy same zmiany (``delta``)."""
    line = await service.timeline(s, await _run(s, c, me, run_id))
    return timeline_delta.apply(line, since)


class ResumeIn(BaseModel):
    #: poprawione dane wejściowe (ścieżka źródła ``input:`` → wartość), zastępują parametry i zdarzenie
    fixes: dict[str, Any] = Field(default_factory=dict, max_length=50)
    note: str = Field(default="", max_length=2000)
    #: wznów od wybranego kroku i zatrzymaj przed wskazanym
    from_step: str | None = Field(default=None, max_length=40)
    stop_at: str | None = Field(default=None, max_length=40)


@router.post("/{run_id}/resume")
async def resume_run(
    run_id: str,
    body: ResumeIn | None = None,
    p: Principal = Depends(run_perm),
    s: AsyncSession = Depends(db_session),
    c: Container = Depends(get_container),
) -> dict[str, Any]:
    """Wznawia przerwany albo nieudany przebieg od bieżącego kroku (opcjonalnie z poprawionymi danymi)."""
    body = body or ResumeIn()
    await _run(s, c, p, run_id, edit=True)
    run = await c.engine.resume_run(
        s,
        p,
        run_id,
        fixes=body.fixes,
        note=body.note,
        from_step=body.from_step,
        stop_at=body.stop_at,
    )
    return await service.detail(s, run)


class ContinueIn(BaseModel):
    stop_at: str | None = Field(default=None, max_length=40)


@router.post("/{run_id}/continue")
async def continue_run(
    run_id: str,
    body: ContinueIn | None = None,
    p: Principal = Depends(run_perm),
    s: AsyncSession = Depends(db_session),
    c: Container = Depends(get_container),
) -> dict[str, Any]:
    """Dalej z punktu zatrzymania (opcjonalnie z nowym krokiem zatrzymania)."""
    await _run(s, c, p, run_id, edit=True)
    run = await c.engine.continue_run(s, p, run_id, (body or ContinueIn()).stop_at)
    return await service.detail(s, run)


class DiscardIn(BaseModel):
    reason: str = Field(default="", max_length=500)


@router.post("/{run_id}/discard")
async def discard_run(
    run_id: str,
    body: DiscardIn | None = None,
    p: Principal = Depends(run_perm),
    s: AsyncSession = Depends(db_session),
    c: Container = Depends(get_container),
) -> dict[str, Any]:
    """Odrzuca przebieg zakończony błędem (kończy się jako anulowany, z powodem)."""
    await _run(s, c, p, run_id, edit=True)
    run = await c.engine.discard_run(s, p, run_id, (body or DiscardIn()).reason)
    return await service.detail(s, run)


@router.post("/{run_id}/retry", status_code=201)
async def retry_run(
    run_id: str,
    p: Principal = Depends(run_perm),
    s: AsyncSession = Depends(db_session),
    c: Container = Depends(get_container),
) -> dict[str, Any]:
    """Uruchamia ten sam proces jeszcze raz z tymi samymi danymi zdarzenia (np. po błędzie wysyłki)."""
    await _run(s, c, p, run_id, edit=True)
    run = await c.engine.retry_run(s, p, run_id)
    return await service.detail(s, run)


@router.post("/{run_id}/cancel")
async def cancel_run(
    run_id: str,
    p: Principal = Depends(run_perm),
    s: AsyncSession = Depends(db_session),
    c: Container = Depends(get_container),
) -> dict[str, Any]:
    await _run(s, c, p, run_id, edit=True)
    run = await c.engine.cancel(s, p, run_id)
    return await service.detail(s, run)
