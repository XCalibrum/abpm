# SPDX-License-Identifier: LicenseRef-ABPM
"""Asystent napraw: AI poola systemowego analizuje błąd, serwer sprawdza propozycję, człowiek zatwierdza.

Dwa źródła spraw: start ze zdarzenia, który się nie udał (brak przebiegu), oraz przebieg, który stanął na kroku.
AI nigdy nie wznawia procesu sama: powstaje zadanie „Wznów proces” z zaproponowanymi danymi (albo z pustymi polami,
gdy AI nie zna odpowiedzi), a dopiero zatwierdzenie człowieka startuje albo wznawia przebieg.
"""

from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import Awaitable, Callable
from typing import Any

from sqlalchemy import Select, event, func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.db import utcnow
from app.core.errors import DomainError, NotFound
from app.core.taint import foreign
from modules import anonymizer, audit, engine, human, processes, settings
from modules.engine import Engine, ProcessRun
from modules.forms import Form, FormField, FormSection
from modules.identity import Permission, Principal, access
from modules.repair import analysis, doctor, patch
from modules.repair.models import OPEN_STATUSES, RepairCase
from modules.runtime import AgentRun, LimitExceeded, RunManager
from modules.triggers import event_params

log = logging.getLogger("abpm.repair")

#: ile spraw naraz może czekać na jednego właściciela (potem błędy obsługuje się jak dotąd)
MAX_OPEN_PER_OWNER = 20
#: zdarzeń dołączonych do jednej sprawy (potem zdarzenie kończy się błędem jak dotąd)
MAX_EVENTS = 100
#: uwagi o parametrach startu: z zatwierdzonymi wartościami proces startuje mimo nich
WAIVE = frozenset({"processes.trigger_param_event", "processes.trigger_param"})
START_ERRORS = ("engine.not_ready", "engine.bad_inputs")
#: błędy techniczne serwera, których dane nie naprawią
SKIP_RUN_ERRORS = (
    "Przerwane — serwer XBPM",
    "Przerwane — serwer ABPM",  # przebiegi zapisane przed zmianą nazwy
    "Proces zatrzymał się nieoczekiwanie",
)


def _text(value: Any, limit: int) -> str:
    return anonymizer.anonymize(json.dumps(value, ensure_ascii=False, default=str))[:limit]


class Repair:
    def __init__(
        self, sessionmaker: async_sessionmaker[AsyncSession], engine_: Engine, runs: RunManager
    ) -> None:
        self.sessionmaker = sessionmaker
        self.engine = engine_
        self.runs = runs
        #: ``await event_done(event_id, process_id, run_id, reason, failed)`` (usługi wyzwalające)
        self.event_done: Callable[..., Awaitable[None]] | None = None
        #: testy: wymusza włączenie albo wyłączenie niezależnie od ustawienia
        self.enabled_override: bool | None = None
        #: ``await agent_runner(agent_id, prompt, owner_id, klucz)`` → ``(udało się, tekst)``; testy podmieniają
        self.agent_runner: Callable[[str, str, str, str], Awaitable[tuple[bool, str]]] = (
            self._run_agent
        )
        self._background: set[asyncio.Task[None]] = set()

    # ------------------------------------------------------------------ wejścia (hooki)

    #: dziennik modułu dla części Doktora
    log = log

    async def _enabled(self, s: AsyncSession) -> bool:
        if self.enabled_override is not None:
            return self.enabled_override
        return bool(await settings.get_value(s, settings.REPAIR_ENABLED))

    async def _open_count(self, s: AsyncSession, owner_id: str) -> int:
        return int(
            await s.scalar(
                select(func.count())
                .select_from(RepairCase)
                .where(
                    RepairCase.owner_id == owner_id,
                    RepairCase.status.in_(OPEN_STATUSES),
                    RepairCase.kind != doctor.KIND,
                )
            )
            or 0
        )

    async def on_start_failure(
        self,
        *,
        event_id: str,
        process_id: str,
        process_name: str,
        owner_id: str,
        payload: dict[str, Any],
        text: str,
        values: dict[str, Any],
        source: dict[str, Any],
        error: DomainError,
    ) -> bool:
        """Hak usług wyzwalających: zdarzenie nie wystartowało procesu przez uwagi albo złe parametry."""
        if error.code not in START_ERRORS:
            return False
        async with self.sessionmaker() as s:
            if not await self._enabled(s):
                return False
            issues = [
                {"code": i.code, "message": i.message, "path": i.path} for i in error.issues
            ] or [{"code": error.code, "message": error.message, "path": ""}]
            fingerprint = f"start:{process_id}:" + ",".join(
                sorted(f"{i['code']}@{i['path']}" for i in issues)
            )
            entry = {
                "event_id": event_id,
                "payload": payload,
                "text": text,
                "source": source,
                "values": values,
            }
            existing = await s.scalar(
                select(RepairCase).where(
                    RepairCase.fingerprint == fingerprint, RepairCase.status.in_(OPEN_STATUSES)
                )
            )
            if (
                existing is not None
            ):  # ten sam błąd: bez nowego zapytania do AI i bez nowego zadania
                if len(existing.events) >= MAX_EVENTS or any(
                    e["event_id"] == event_id for e in existing.events
                ):
                    return len(existing.events) < MAX_EVENTS
                existing.events = [*existing.events, entry]
                if existing.resume_task_id:  # licznik w otwartym zadaniu
                    task = await human.get(s, existing.resume_task_id)
                    meta = {**task.prefill.get("$repair", {}), "events": len(existing.events)}
                    task.prefill = {**task.prefill, "$repair": meta}
                await s.commit()
                return True
            if await self._open_count(s, owner_id) >= MAX_OPEN_PER_OWNER:
                return False
            case = RepairCase(
                owner_id=owner_id,
                kind="start",
                process_id=process_id,
                process_name=process_name,
                fingerprint=fingerprint,
                error=error.message[:2000],
                issues=issues,
                events=[entry],
            )
            s.add(case)
            await s.flush()
            audit.record(
                s,
                action="repair.open",
                actor_type=audit.ActorType.SYSTEM,
                target_type="process",
                target_id=process_id,
                data={"case": case.id, "kind": "start", "event": event_id},
            )
            case_id = case.id
            await s.commit()
        self._spawn(case_id)
        return True

    async def on_run_failed(self, s: AsyncSession, run: ProcessRun, message: str) -> bool:
        """Hak silnika: przebieg zakończył się błędem na kroku. Sprawa powstaje w tej samej transakcji."""
        source = ((run.state or {}).get("source") or {}).get("kind")
        if source in ("error", "subprocess") or any(message.startswith(m) for m in SKIP_RUN_ERRORS):
            return False
        if not await self._enabled(s) or run.process_id is None:
            return False
        if int((run.state or {}).get("repair_resumes", 0)) >= engine.MAX_REPAIR_RESUMES:
            return False
        if await self._open_count(s, run.owner_id) >= MAX_OPEN_PER_OWNER:
            return False
        fingerprint = f"step:{run.id}"
        if await s.scalar(
            select(RepairCase.id).where(
                RepairCase.fingerprint == fingerprint, RepairCase.status.in_(OPEN_STATUSES)
            )
        ):
            return True
        spec = processes.ProcessSpec.model_validate(run.spec)
        step = spec.step(run.current_step or "")
        case = RepairCase(
            owner_id=run.owner_id,
            kind="step",
            process_id=run.process_id,
            process_name=run.name,
            run_id=run.id,
            step_id=run.current_step or "",
            step_title=step.title if step else "",
            fingerprint=fingerprint,
            error=message[:2000],
        )
        s.add(case)
        await s.flush()
        run.state = {**(run.state or {}), "repair": {"case": case.id}}
        audit.record(
            s,
            action="repair.open",
            actor_type=audit.ActorType.SYSTEM,
            target_type="process",
            target_id=run.process_id,
            run_id=run.id,
            data={"case": case.id, "kind": "step", "step": run.current_step},
        )
        case_id = case.id
        event.listen(s.sync_session, "after_commit", lambda _s: self._spawn(case_id), once=True)
        return True

    # ------------------------------------------------------------------ analiza

    def _spawn(self, case_id: str) -> None:
        task = asyncio.create_task(self._analyse(case_id))
        self._background.add(task)
        task.add_done_callback(self._background.discard)

    async def wait(self) -> None:
        """Testy: poczekaj na zakończenie analiz w tle."""
        while self._background:
            await asyncio.gather(*list(self._background), return_exceptions=True)

    async def ensure_can_ask(self, owner_id: str) -> None:
        """Zlecenie człowieka w tle: po przekroczeniu limitu tokenów odmowa od razu, z powodem."""
        await self.runs.ensure_can_ask(kind="repair", owner_id=owner_id, purpose="process")

    async def _ask(self, prompt: str, owner_id: str) -> dict[str, Any] | None:
        answer = await self.runs.complete_tracked(prompt, owner_id, "Asystent napraw")
        parsed = analysis.parse_json(answer)
        if parsed is None and answer:
            # jedna ponowna próba z przypomnieniem formatu
            again = await self.runs.complete_tracked(
                prompt + "\n\nPoprzednia odpowiedź nie była poprawnym JSON. Zwróć sam obiekt JSON.",
                owner_id,
                "Asystent napraw",
            )
            parsed = analysis.parse_json(again)
        return parsed

    async def _analyse(self, case_id: str) -> None:
        try:
            async with self.sessionmaker() as s:
                case = await s.get(RepairCase, case_id)
                if case is None or case.status != "analysing":
                    return
                if case.kind == doctor.KIND:
                    await doctor.analyse(self, s, case)
                    case.status = "awaiting"
                    await s.commit()
                    return
                if case.kind == "start":
                    await self._plan_start(s, case)
                else:
                    await self._plan_step(s, case)
                await self._create_process_task(s, case)
                case.status = "awaiting"
                audit.record(
                    s,
                    action="repair.propose",
                    actor_type=audit.ActorType.AGENT,
                    target_type="process",
                    target_id=case.process_id,
                    run_id=case.run_id,
                    data={
                        "case": case.id,
                        "ai": case.proposal.get("ai"),
                        "confidence": case.proposal.get("confidence"),
                    },
                )
                await s.commit()
        except LimitExceeded as exc:
            log.warning("Sprawa naprawy %s bez propozycji AI: %s", case_id, exc.message)
            await self._fail(case_id, exc.message)
        except Exception:
            log.exception("Analiza sprawy naprawy %s zawiodła", case_id)
            await self._fail(case_id)

    async def _fail(self, case_id: str, reason: str = "") -> None:
        """Analiza się nie udała: człowiek i tak dostaje zadanie, tylko z pustymi polami i powodem, jeśli jest znany."""
        summary = f"AI nie przygotowała propozycji. {reason}" if reason else ""
        try:
            async with self.sessionmaker() as s:
                case = await s.get(RepairCase, case_id)
                if case is None or case.status != "analysing":
                    return
                if case.kind == doctor.KIND:  # bez zadania: diagnozę można zlecić ponownie
                    case.status, case.resolved_at = "discarded", utcnow()
                    await s.commit()
                    return
                if case.kind == "start":
                    spec = await self._spec(s, case)
                    fields = [f for f in spec.inputs.input_fields() if f.type != "table"]
                    case.proposal = {
                        **analysis.check_start(None, spec.inputs.input_fields(), {}),
                        "summary": summary,
                    }
                    await self._create_start_task(s, case, spec, fields)
                else:
                    case.proposal = {**analysis.check_step(None, set()), "summary": summary}
                    await self._create_step_task(s, case)
                case.status = "awaiting"
                await s.commit()
        except Exception:
            log.exception("Nie udało się utworzyć zadania naprawy %s", case_id)

    async def _spec(self, s: AsyncSession, case: RepairCase) -> processes.ProcessSpec:
        process = await processes.get(s, case.process_id)
        return await processes.published_spec(s, process)

    async def _plan_start(self, s: AsyncSession, case: RepairCase) -> None:
        spec = await self._spec(s, case)
        all_fields = spec.inputs.input_fields()
        payload = dict(case.events[0]["payload"])
        listing = [
            {"key": f.key, "label": f.label, "type": f.type, "required": f.required, "help": f.help}
            for f in all_fields
        ]
        prompt = analysis.start_prompt(
            process=case.process_name,
            fields=listing,
            issues=[str(i["message"]) for i in case.issues],
            payload_text=_text(payload, analysis.MAX_PAYLOAD_PROMPT),
            payload_paths=analysis.paths(payload),
        )
        raw = await self._ask(prompt, case.owner_id)
        case.proposal = analysis.check_start(raw, all_fields, payload)
        found = case.proposal.pop("patch", [])
        case.proposal = {**case.proposal, "ops": patch.sanitize(spec, found)}
        await self._create_start_task(s, case, spec, [f for f in all_fields if f.type != "table"])

    async def _create_start_task(
        self,
        s: AsyncSession,
        case: RepairCase,
        spec: processes.ProcessSpec,
        fields: list[FormField],
    ) -> None:
        proposal = case.proposal
        shown: dict[str, Any] = {}
        meta: dict[str, Any] = {}
        for f in fields:
            item = proposal["fields"].get(f.key)
            if item and not item.get("invalid"):
                shown[f.key] = item["value"]
            if item:
                meta[f.key] = {k: item.get(k) for k in ("path", "confidence", "reason")}
        tables = {
            f.key: len(proposal["fields"][f.key]["value"])
            for f in spec.inputs.input_fields()
            if f.type == "table" and f.key in proposal["fields"]
        }
        form = Form(
            sections=[
                FormSection(
                    fields=[
                        f.model_copy(update={"editable": True, "source": "manual", "ai": False})
                        for f in fields
                    ]
                )
            ]
        )
        undecided = [
            f.key
            for f in fields
            if f.key not in shown or meta.get(f.key, {}).get("confidence", 0) < analysis.WARN_BELOW
        ]
        n = len(case.events)
        body = _start_body(case, proposal, n)
        task = await human.create(
            s,
            owner_id=case.owner_id,
            run_id=case.id,
            step_id="repair",
            kind="repair",
            title=f"Wznów proces: {case.process_name}"[:200],
            body=body,
            form=form,
            prefill={
                **shown,
                "$repair": {
                    "case": case.id,
                    "kind": "start",
                    "confidence": proposal["confidence"],
                    "ai": proposal["ai"],
                    "fields": meta,
                    "tables": tables,
                    "warnings": proposal["warnings"],
                    "events": n,
                    "process_id": case.process_id,
                },
            },
            undecided=undecided,
        )
        case.resume_task_id = task.id

    async def _plan_step(self, s: AsyncSession, case: RepairCase) -> None:
        run = await s.get(ProcessRun, case.run_id) if case.run_id else None
        if run is None:
            case.proposal = analysis.check_step(None, set())
            await self._create_step_task(s, case)
            return
        spec = processes.ProcessSpec.model_validate(run.spec)
        step = spec.step(run.current_step or "")
        st = run.state or {}
        event_payload = st.get("event") or {}
        known = set(analysis.paths(event_payload)) | set((st.get("params") or {}).keys())
        results = [
            f"{r.get('title', '')}: {str(r.get('text', ''))[:300]}"
            for r in (st.get("results") or [])[-5:]
        ]
        prompt = analysis.step_prompt(
            process=run.name,
            step=(step.model_dump(exclude_defaults=True) if step else {}),
            error=case.error,
            payload_text=_text(event_payload, analysis.MAX_PAYLOAD_PROMPT),
            params_text=_text(st.get("params") or {}, 1500),
            results=[anonymizer.anonymize(r) for r in results],
            payload_paths=analysis.paths(event_payload),
        )
        raw = await self._ask(prompt, case.owner_id)
        proposal = analysis.check_step(raw, known)
        try:  # poprawka procesu dotyczy opublikowanej wersji, nie migawki przebiegu
            proposal["ops"] = patch.sanitize(
                await self._spec(s, case), (raw or {}).get("process_patch")
            )
        except DomainError:
            proposal["ops"] = []
        case.proposal = proposal
        await self._create_step_task(s, case)

    async def _create_step_task(self, s: AsyncSession, case: RepairCase) -> None:
        proposal = case.proposal
        taken: set[str] = set()
        fields: list[FormField] = []
        shown: dict[str, Any] = {}
        meta: dict[str, Any] = {}
        mapping: dict[str, str] = {}
        for fix in proposal["fixes"]:
            key = analysis.field_key(fix["path"], taken)
            mapping[key] = fix["path"]
            fields.append(
                FormField(
                    key=key, label=fix["path"], type="text", required=False, help=fix["reason"]
                )
            )
            shown[key] = (
                fix["value"]
                if isinstance(fix["value"], str)
                else json.dumps(fix["value"], ensure_ascii=False)
            )
            meta[key] = {
                "path": fix["path"],
                "confidence": fix["confidence"],
                "reason": fix["reason"],
            }
        undecided = [k for k, m in meta.items() if m["confidence"] < analysis.WARN_BELOW]
        for need in proposal["needs"]:
            key = analysis.field_key(need["path"], taken)
            mapping[key] = need["path"]
            fields.append(
                FormField(
                    key=key, label=need["label"], type="text", required=True, help=need["hint"]
                )
            )
            undecided.append(key)
        proposal["paths"] = mapping
        case.proposal = {**proposal}  # nowy obiekt: zmiana w miejscu nie jest śledzona przez ORM
        form = Form(sections=[FormSection(fields=fields)]) if fields else Form()
        task = await human.create(
            s,
            owner_id=case.owner_id,
            run_id=case.run_id or case.id,
            step_id="repair",
            kind="repair",
            title=f"Wznów proces: {case.process_name}, krok „{case.step_title}”"[:200],
            body=_step_body(case, proposal),
            form=form,
            prefill={
                **shown,
                "$repair": {
                    "case": case.id,
                    "kind": "step",
                    "confidence": proposal["confidence"],
                    "ai": proposal["ai"],
                    "fields": meta,
                    "warnings": proposal["warnings"],
                    "step": case.step_title,
                    "error": case.error[:500],
                    "process_id": case.process_id,
                },
            },
            undecided=undecided,
        )
        case.resume_task_id = task.id

    async def _create_process_task(self, s: AsyncSession, case: RepairCase) -> None:
        """Drugie zadanie: zmiana procesu. Widzą je tylko osoby z uprawnieniem do edycji procesów."""
        ops = case.proposal.get("ops") or []
        escalate = str(case.proposal.get("escalate") or "")
        if not ops and not (escalate and await self._agent_id(s)):
            return
        spec = await self._spec(s, case)
        changes = patch.describe(spec, ops)
        if ops:
            lines = [
                f"Asystent proponuje poprawić proces „{case.process_name}”, żeby ten błąd się nie powtarzał.",
                "",
                *[f"- {c['title']}: {c['before'] or '(puste)'} → {c['after']}" for c in changes],
                "",
                "Zmiana trafi do szkicu i zostanie opublikowana jako nowa wersja po Twoim zatwierdzeniu.",
            ]
        else:
            lines = [
                f"Błąd w procesie „{case.process_name}” wymaga zmiany jego struktury, której asystent nie wykona "
                "jednym ruchem:",
                "",
                escalate,
                "",
                "Możesz zlecić poprawę agentowi budującemu procesy. Zmieni on tylko szkic i nie opublikuje go. "
                "Różnicę zobaczysz w kolejnym zadaniu i zatwierdzisz ją osobno.",
            ]
        task = await human.create(
            s,
            owner_id=case.owner_id,
            run_id=case.id,
            step_id="process",
            kind="repair_process",
            title=f"Popraw proces: {case.process_name}"[:200],
            body="\n".join(lines),
            prefill={
                "$repair": {
                    "case": case.id,
                    "kind": case.kind,
                    "process_id": case.process_id,
                    "confidence": case.proposal.get("confidence", 0),
                    "changes": changes,
                    "modes": await self._modes(s, case),
                }
            },
        )
        case.process_task_id = task.id

    async def _modes(self, s: AsyncSession, case: RepairCase) -> list[str]:
        """Co można zrobić po zastosowaniu poprawki: wykonać proces od nowa, kontynuować przebieg albo tylko zastosować.
        Poprawka, której asystent nie umie zapisać sam, ma tylko tryb ``agent`` (zlecenie agentowi budującemu)."""
        proposal = case.proposal
        if proposal.get("escalate") and not (proposal.get("ops") or proposal.get("draft")):
            return ["agent"] if case.status in OPEN_STATUSES else []
        if case.status in OPEN_STATUSES:
            if case.kind == "start":
                return ["run"]
            run = await s.get(ProcessRun, case.run_id) if case.run_id else None
            if run is not None and run.status == "failed":
                return ["continue", "run"]
        elif (
            case.kind == "start"
            and case.status == "discarded"
            and case.resolution.get("decision") == "reject"
            and case.events
        ):
            # dane odrzucone, ale poprawiony proces można jeszcze uruchomić na zdarzeniach z tej sprawy
            return ["run", "apply"]
        return ["apply"]

    async def validate_process_task(
        self, s: AsyncSession, task: human.HumanTask, actor: Principal, response: dict[str, Any]
    ) -> None:
        """Przed zapisem odpowiedzi: tryb jest możliwy, szkic nie ma cudzych zmian, a poprawiony proces jest gotowy."""
        case = await s.scalar(select(RepairCase).where(RepairCase.process_task_id == task.id))
        if case is None:
            raise DomainError(
                "repair.case_missing", "Sprawa naprawy już nie istnieje.", status_code=404
            )
        mode = response.get("mode")
        if mode not in await self._modes(s, case):
            raise DomainError(
                "repair.mode",
                "Tego trybu nie da się już użyć, bo sprawa jest już rozstrzygnięta. Wybierz „Zastosuj”.",
                status_code=409,
            )
        if mode == "continue" and case.proposal.get("needs") and case.resume_task_id:
            raise DomainError(
                "repair.needs_data",
                "AI nie zna wszystkich danych. Najpierw uzupełnij je w zadaniu „Wznów proces”.",
                status_code=422,
            )
        process = await processes.get(s, case.process_id)
        draft = case.proposal.get("draft")
        if mode == "agent" and not await self._agent_id(s):
            raise DomainError(
                "repair.no_agent",
                "Nie wskazano agenta do poprawek procesów. Wybierz go w Ustawieniach.",
                status_code=409,
            )
        if not draft and await processes.has_unpublished_changes(s, process):
            raise DomainError(
                "repair.draft_dirty",
                "Proces ma niezapisane zmiany w szkicu. Opublikuj je albo je cofnij i zatwierdź poprawkę ponownie.",
                status_code=409,
            )
        if mode == "agent":
            return
        spec = await self._spec(s, case)
        new = (
            processes.ProcessSpec.model_validate(process.spec)
            if draft
            else patch.apply(spec, patch.sanitize(spec, case.proposal.get("ops") or []))
        )
        found = await processes.issues(s, new, case.process_id)
        if found:
            raise DomainError(
                "repair.not_ready",
                "Po poprawce proces nadal ma uwagi, więc nie da się go opublikować.",
                issues=found,
                status_code=422,
            )

    async def _process_done(self, task: human.HumanTask) -> None:
        async with self.sessionmaker() as s:
            case = await s.scalar(select(RepairCase).where(RepairCase.process_task_id == task.id))
            if case is None:
                return
            resp = task.response
            if resp.get("decision") != "approve":
                case.resolution = {**case.resolution, "process": "rejected"}
                audit.record(
                    s,
                    action="repair.process_reject",
                    actor_type=audit.ActorType.USER,
                    actor_id=resp.get("by"),
                    target_type="process",
                    target_id=case.process_id,
                    data={"case": case.id},
                )
                await s.commit()
                return
            user = Principal(
                user_id=str(resp.get("by") or case.owner_id),
                username="",
                display_name="",
                permissions=frozenset({Permission.PROCESS_MANAGE, Permission.PROCESS_PUBLISH}),
            )
            if resp.get("mode") == "agent":
                await self._start_agent(s, case, user.user_id)
                return
            try:
                spec = await self._spec(s, case)
                ops = (
                    []
                    if case.proposal.get("draft")
                    else patch.sanitize(spec, case.proposal.get("ops") or [])
                )
                if case.proposal.get(
                    "draft"
                ):  # szkic przygotował agent, publikujemy go tak, jak jest
                    new = processes.ProcessSpec.model_validate(
                        (await processes.get(s, case.process_id)).spec
                    )
                else:
                    new = patch.apply(spec, ops)
                    await processes.update_process(s, user, case.process_id, new)
                process = await processes.publish_process(
                    s, user, case.process_id, f"Poprawka asystenta napraw (sprawa {case.id[:8]})"
                )
                audit.record(
                    s,
                    action="repair.apply",
                    actor_type=audit.ActorType.USER,
                    actor_id=user.user_id,
                    target_type="process",
                    target_id=case.process_id,
                    data={"case": case.id, "ops": ops, "mode": resp.get("mode")},
                )
                await s.commit()
                case.resolution = {
                    **case.resolution,
                    "process": "applied",
                    "version": process.published_version,
                }
                await self._execute(
                    s, case, new, int(process.published_version or 0), str(resp["mode"])
                )
            except DomainError as exc:
                await s.rollback()
                case = await s.get(RepairCase, case.id) or case
                case.resolution = {**case.resolution, "process_error": exc.message}
                audit.record(
                    s,
                    action="repair.apply",
                    actor_type=audit.ActorType.USER,
                    actor_id=user.user_id,
                    outcome="failure",
                    target_type="process",
                    target_id=case.process_id,
                    data={"case": case.id, "reason": exc.message},
                )
            await s.commit()

    # ------------------------------------------------------------------ poprawka przez agenta

    async def _agent_id(self, s: AsyncSession) -> str:
        return str(await settings.get_value(s, settings.REPAIR_AGENT) or "").strip()

    async def _run_agent(
        self, agent_id: str, prompt: str, owner_id: str, key: str
    ) -> tuple[bool, str]:
        """Praca agenta budującego (uprawnienia człowieka, który zatwierdził). ``(udało się, tekst wyniku)``."""
        started = await self.runs.start(
            agent_id=agent_id,
            prompt=prompt,
            owner_id=owner_id,
            workdir_key=key,
            kind="repair",
            # polecenie cytuje błąd i opis zbudowany z danych przebiegu, a te mogły przyjść z zewnątrz
            taint=foreign("error"),
        )
        await self.runs.wait(started.id)
        async with self.sessionmaker() as s:
            done = await s.get(AgentRun, started.id)
        if done is None:
            return False, ""
        return done.status == "succeeded", (done.result_text or done.error or "")

    async def _start_agent(self, s: AsyncSession, case: RepairCase, user_id: str) -> None:
        agent_id = await self._agent_id(s)
        process = await processes.get(s, case.process_id)
        before = process.published_version
        case.resolution = {**case.resolution, "agent": "working", "at": utcnow().isoformat()}
        audit.record(
            s,
            action="repair.agent_start",
            actor_type=audit.ActorType.USER,
            actor_id=user_id,
            target_type="process",
            target_id=case.process_id,
            data={"case": case.id, "agent": agent_id},
        )
        await s.commit()
        job = asyncio.create_task(self._agent_job(case.id, agent_id, user_id, before))
        self._background.add(job)
        job.add_done_callback(self._background.discard)

    @staticmethod
    def _agent_prompt(case: RepairCase) -> str:
        return (
            f"Popraw proces „{case.process_name}” (id {case.process_id}) w aplikacji XBPM.\n\n"
            f"Błąd: {case.error[:800]}\n\nCo trzeba zmienić: {case.proposal.get('escalate', '')}\n\n"
            "Zasady: najpierw pobierz proces narzędziem builder_get_process i schemat przez builder_get_schema. "
            "Zmiany zapisz tylko w szkicu narzędziem builder_update_process. NIE publikuj procesu i nie zmieniaj "
            "innych procesów. Na końcu opisz w dwóch zdaniach, co zmieniłeś."
        )

    async def _agent_job(
        self, case_id: str, agent_id: str, user_id: str, published_before: int | None
    ) -> None:
        try:
            async with self.sessionmaker() as s:
                case = await self.get(s, case_id)
                prompt = self._agent_prompt(case)
            ok, text = await self.agent_runner(agent_id, prompt, user_id, f"repair-{case_id}")
            async with self.sessionmaker() as s:
                case = await self.get(s, case_id)
                process = await processes.get(s, case.process_id)
                dirty = await processes.has_unpublished_changes(s, process)
                if not ok or not dirty:
                    case.resolution = {
                        **case.resolution,
                        "agent": "failed" if not ok else "no_change",
                        "agent_text": text[:500],
                    }
                    await s.commit()
                    return
                spec = processes.ProcessSpec.model_validate(process.spec)
                found = await processes.issues(s, spec, case.process_id)
                published = process.published_version != published_before
                lines = [
                    f"Agent zmienił szkic procesu „{case.process_name}”.",
                    "",
                    text[:600] or "Agent nie opisał zmian.",
                    "",
                    "Różnicę zobaczysz w edytorze procesu (historia, porównanie ze szkicem).",
                ]
                if published:
                    lines += [
                        "",
                        "Uwaga: agent opublikował proces mimo zakazu. Sprawdź wersję w historii.",
                    ]
                if found:
                    lines += [
                        "",
                        "Szkic nadal ma uwagi: " + "; ".join(i.message for i in found[:3]),
                    ]
                case.proposal = {
                    **case.proposal,
                    "ops": [],
                    "draft": {"summary": text[:600], "published_during": published},
                }
                changes = [
                    {
                        "op": "draft",
                        "title": "Szkic procesu zmieniony przez agenta",
                        "before": f"opublikowana wersja {process.published_version}",
                        "after": (text[:400] or "zmiany w szkicu"),
                    }
                ]
                task = await human.create(
                    s,
                    owner_id=case.owner_id,
                    run_id=case.id,
                    step_id="process_draft",
                    kind="repair_process",
                    title=f"Zatwierdź poprawkę agenta: {case.process_name}"[:200],
                    body="\n".join(lines),
                    prefill={
                        "$repair": {
                            "case": case.id,
                            "kind": case.kind,
                            "process_id": case.process_id,
                            "confidence": case.proposal.get("confidence", 0),
                            "changes": changes,
                            "modes": await self._modes(s, case),
                        }
                    },
                )
                case.process_task_id = task.id
                case.resolution = {**case.resolution, "agent": "done", "agent_text": text[:500]}
                audit.record(
                    s,
                    action="repair.agent_done",
                    actor_type=audit.ActorType.AGENT,
                    actor_id=agent_id,
                    target_type="process",
                    target_id=case.process_id,
                    data={"case": case.id, "published_during": published},
                )
                await s.commit()
        except Exception:
            log.exception("Poprawka agenta w sprawie %s zawiodła", case_id)

    async def _cancel_task(self, s: AsyncSession, task_id: str | None) -> None:
        task = await s.get(human.HumanTask, task_id) if task_id else None
        if task is not None and task.status == "open":
            task.status, task.completed_at = "cancelled", utcnow()

    async def _execute(
        self,
        s: AsyncSession,
        case: RepairCase,
        spec: processes.ProcessSpec,
        version: int,
        mode: str,
    ) -> None:
        """Po opublikowaniu poprawki: wykonaj proces od nowa albo kontynuuj przebieg (wybór człowieka)."""
        if mode == "apply":
            return
        actor = engine.system_actor(case.owner_id)
        if case.kind == "start":
            runs: list[str] = []
            for entry in case.events:
                try:
                    run = await self.engine.start(
                        s,
                        actor,
                        case.process_id,
                        entry["text"],
                        "",
                        event_params(spec, entry["payload"]),
                        entry["source"],
                    )
                except DomainError as exc:
                    await s.rollback()
                    if self.event_done is not None:
                        await self.event_done(
                            entry["event_id"], case.process_id, None, exc.message, True
                        )
                    continue
                runs.append(run.id)
                if self.event_done is not None:
                    await self.event_done(entry["event_id"], case.process_id, run.id, "", False)
            case.resolution = {**case.resolution, "decision": "approve", "runs": runs}
        elif mode == "run":
            fresh = await self.engine.retry_run(s, actor, case.run_id or "")
            await self.engine.discard_run(
                s, actor, case.run_id or "", "Zastąpiony nowym przebiegiem po poprawce procesu."
            )
            case.resolution = {**case.resolution, "decision": "approve", "run_id": fresh.id}
        else:  # continue
            fixes = {f["path"]: f["value"] for f in case.proposal.get("fixes") or []}
            run = await self.engine.resume_run(
                s,
                actor,
                case.run_id or "",
                fixes=fixes,
                note=str(case.proposal.get("note") or ""),
                via="repair",
                respec=(spec, version),
            )
            case.resolution = {**case.resolution, "decision": "approve", "run_id": run.id}
        await self._cancel_task(s, case.resume_task_id)
        case.status, case.resolved_at = "resolved", utcnow()

    # ------------------------------------------------------------------ decyzja człowieka

    async def on_task_done(self, task: human.HumanTask) -> None:
        """Nasłuchiwacz zadań (A16): zatwierdzenie wznawia proces, odrzucenie kończy sprawę."""
        if task.kind == "repair_process":
            await self._process_done(task)
            return
        if task.kind != "repair":
            return
        async with self.sessionmaker() as s:
            case = await s.scalar(select(RepairCase).where(RepairCase.resume_task_id == task.id))
            if case is None or case.status not in OPEN_STATUSES:
                return
            try:
                if task.response.get("decision") == "approve":
                    await self._approve(s, case, task.response.get("values") or {})
                else:
                    await self._reject(s, case, str(task.response.get("text") or ""))
                if case.process_task_id and case.proposal.get("ops"):
                    pt = await s.get(human.HumanTask, case.process_task_id)
                    if pt is not None and pt.status == "open":
                        # po odrzuceniu danych zostaje „Zastosuj”, a dla startu także uruchomienie od nowa
                        pt.prefill = {
                            **pt.prefill,
                            "$repair": {
                                **pt.prefill["$repair"],
                                "modes": await self._modes(s, case),
                            },
                        }
            except DomainError as exc:
                case.status = "discarded"
                case.resolution = {"error": exc.message, "at": utcnow().isoformat()}
                audit.record(
                    s,
                    action="repair.failed",
                    actor_type=audit.ActorType.SYSTEM,
                    outcome="failure",
                    target_type="process",
                    target_id=case.process_id,
                    data={"case": case.id, "reason": exc.message},
                )
                await self._notify_events(case, None, exc.message, failed=True)
            case.resolved_at = utcnow()
            await s.commit()

    async def _notify_events(
        self, case: RepairCase, run_id: str | None, reason: str, *, failed: bool = False
    ) -> None:
        if self.event_done is None:
            return
        for e in case.events:
            await self.event_done(e["event_id"], case.process_id, run_id, reason, failed)

    async def _reject(self, s: AsyncSession, case: RepairCase, reason: str) -> None:
        case.status = "discarded"
        case.resolution = {"decision": "reject", "text": reason, "at": utcnow().isoformat()}
        if case.kind == "step" and case.run_id:
            await self.engine.discard_run(
                s,
                engine.system_actor(case.owner_id),
                case.run_id,
                reason or "Odrzucony po błędzie.",
            )
        audit.record(
            s,
            action="repair.reject",
            actor_type=audit.ActorType.USER,
            target_type="process",
            target_id=case.process_id,
            run_id=case.run_id,
            data={"case": case.id},
        )
        await s.commit()
        if case.kind == "start":
            await self._notify_events(case, None, reason or "Odrzucone po błędzie.")

    async def _approve(self, s: AsyncSession, case: RepairCase, values: dict[str, Any]) -> None:
        actor = engine.system_actor(case.owner_id)
        if case.kind == "step":
            paths = case.proposal.get("paths") or {}
            fixes = {paths[k]: v for k, v in values.items() if k in paths and v not in (None, "")}
            run = await self.engine.resume_run(
                s,
                actor,
                case.run_id or "",
                fixes=fixes,
                note=str(case.proposal.get("note") or ""),
                via="repair",
            )
            case.status = "resolved"
            case.resolution = {
                "decision": "approve",
                "fixes": sorted(fixes),
                "run_id": run.id,
                "at": utcnow().isoformat(),
            }
        else:
            started: list[str] = []
            spec = await self._spec(s, case)
            fields = case.proposal.get("fields") or {}
            for i, entry in enumerate(case.events):
                given = self._values_for(i, entry, spec, fields, values)
                try:
                    run = await self.engine.start(
                        s,
                        actor,
                        case.process_id,
                        entry["text"],
                        "",
                        given,
                        entry["source"],
                        waive=WAIVE,
                    )
                except DomainError as exc:
                    await s.rollback()
                    if self.event_done is not None:
                        await self.event_done(
                            entry["event_id"], case.process_id, None, exc.message, True
                        )
                    continue
                started.append(run.id)
                if self.event_done is not None:
                    await self.event_done(entry["event_id"], case.process_id, run.id, "", False)
            case.status = "resolved"
            case.resolution = {
                "decision": "approve",
                "runs": started,
                "values": sorted(values),
                "at": utcnow().isoformat(),
            }
        audit.record(
            s,
            action="repair.approve",
            actor_type=audit.ActorType.USER,
            target_type="process",
            target_id=case.process_id,
            run_id=case.run_id,
            data={"case": case.id, "kind": case.kind},
        )

    @staticmethod
    def _values_for(
        index: int,
        entry: dict[str, Any],
        spec: processes.ProcessSpec,
        proposed: dict[str, Any],
        approved: dict[str, Any],
    ) -> dict[str, Any]:
        """Wartości startu zdarzenia: pierwsze dostaje dokładnie to, co zatwierdził człowiek, pozostałe to samo
        mapowanie po ścieżkach (stałe wartości człowieka też)."""
        out: dict[str, Any] = dict(entry.get("values") or {})
        payload = entry["payload"]
        for f in spec.inputs.input_fields():
            item = proposed.get(f.key)
            if f.type == "table":
                if item and item.get("path"):
                    found = analysis.dig(payload, item["path"])
                    if isinstance(found, list):
                        out[f.key] = found
                continue
            if index == 0 and f.key in approved:
                out[f.key] = approved[f.key]
            elif item and item.get("path"):
                found = analysis.dig(payload, item["path"])
                if found is not None:
                    out[f.key] = found if not isinstance(found, bool) else str(found).lower()
            elif f.key in approved:
                out[f.key] = approved[f.key]
        return out

    # ------------------------------------------------------------------ odczyt

    async def get(
        self, s: AsyncSession, case_id: str, viewer: Principal | None = None
    ) -> RepairCase:
        """Sprawę widzi ten, kto widzi jej proces (dane zdarzeń i błędy pochodzą z przebiegów procesu)."""
        case = await s.get(RepairCase, case_id)
        if case is None:
            raise NotFound("sprawa naprawy", case_id)
        if viewer is not None and not access.is_admin(viewer):
            process = await s.get(processes.Process, case.process_id) if case.process_id else None
            if process is None or not access.can_view(
                viewer, process.owner_id, process.visibility, process.id
            ):
                raise NotFound("sprawa naprawy", case_id)
        return case

    async def list(
        self,
        s: AsyncSession,
        *,
        open_only: bool = True,
        viewer: Principal | None = None,
        run_id: str | None = None,
        no_run: bool = False,
        limit: int = 200,
        offset: int = 0,
    ) -> list[RepairCase]:
        stmt = self._filtered(open_only, viewer, run_id, no_run)
        order = (RepairCase.created_at.desc(), RepairCase.id.desc())
        return list(await s.scalars(stmt.order_by(*order).limit(limit).offset(offset)))

    async def count(
        self,
        s: AsyncSession,
        *,
        open_only: bool = True,
        viewer: Principal | None = None,
        run_id: str | None = None,
        no_run: bool = False,
    ) -> int:
        stmt = self._filtered(open_only, viewer, run_id, no_run).subquery()
        return await s.scalar(select(func.count()).select_from(stmt)) or 0

    def _filtered(
        self, open_only: bool, viewer: Principal | None, run_id: str | None, no_run: bool
    ) -> Select[RepairCase]:
        stmt = select(RepairCase).where(RepairCase.kind != doctor.KIND)
        if run_id:
            stmt = stmt.where(RepairCase.run_id == run_id)
        if no_run:
            stmt = stmt.where(RepairCase.run_id.is_(None))
        if open_only:
            stmt = stmt.where(RepairCase.status.in_(OPEN_STATUSES))
        visible = access.visible_clause(processes.Process, viewer) if viewer is not None else None
        if visible is not None:
            stmt = stmt.where(
                RepairCase.process_id.in_(select(processes.Process.id).where(visible))
            )
        return stmt


def _start_body(case: RepairCase, proposal: dict[str, Any], events: int) -> str:
    lines = [
        f"Zdarzenie nie uruchomiło procesu „{case.process_name}”.",
        "",
        "**Co jest nie tak:** " + "; ".join(str(i["message"]) for i in case.issues),
        "",
        proposal["summary"]
        or (
            "AI nie przygotowała propozycji. Uzupełnij wartości ręcznie."
            if not proposal["ai"]
            else "Sprawdź zaproponowane wartości."
        ),
    ]
    if proposal["ai"]:
        lines += ["", f"Pewność AI: **{proposal['confidence']}%**."]
    if events > 1:
        lines += [
            "",
            f"Z tym samym błędem czeka {events} zdarzeń. Po zatwierdzeniu wystartują wszystkie.",
        ]
    lines += ["", "AI niczego nie uruchomiła. Proces wystartuje dopiero po Twoim zatwierdzeniu."]
    return "\n".join(lines)


def _step_body(case: RepairCase, proposal: dict[str, Any]) -> str:
    lines = [
        f"Proces „{case.process_name}” stanął na kroku „{case.step_title}”.",
        "",
        f"**Błąd:** {case.error[:500]}",
        "",
        proposal["summary"]
        or ("AI nie przygotowała propozycji." if not proposal["ai"] else "Sprawdź propozycję."),
    ]
    if proposal["ai"]:
        lines += ["", f"Pewność AI: **{proposal['confidence']}%**."]
    if not proposal["fixes"] and not proposal["needs"]:
        lines += [
            "",
            "To nie wygląda na błąd danych. Możesz wznowić krok bez zmian albo odrzucić przebieg.",
        ]
    lines += ["", "Przebieg wznowi się od tego kroku dopiero po Twoim zatwierdzeniu."]
    return "\n".join(lines)


def to_dict(case: RepairCase) -> dict[str, Any]:
    return {
        "id": case.id,
        "kind": case.kind,
        "status": case.status,
        "process_id": case.process_id,
        "process_name": case.process_name,
        "run_id": case.run_id,
        "step_id": case.step_id,
        "step_title": case.step_title,
        "error": case.error,
        "issues": case.issues,
        "events": len(case.events),
        "proposal": {k: v for k, v in case.proposal.items() if k != "paths"},
        "resume_task_id": case.resume_task_id,
        "process_task_id": case.process_task_id,
        "resolution": case.resolution,
        "created_at": case.created_at.isoformat(),
        "resolved_at": case.resolved_at.isoformat() if case.resolved_at else None,
    }
