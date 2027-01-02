# SPDX-License-Identifier: LicenseRef-ABPM
"""Obserwator narzędzi, bariera (``barrier``) i raport. Poza trybem blokady nic tu nie zatrzymuje wywołań."""

from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import Awaitable, Callable, Mapping
from datetime import timedelta
from typing import Any

from sqlalchemy import ColumnElement, and_, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.db import utcnow
from app.core.errors import DomainError, NotFound
from app.core.redaction import redact
from app.core.taint import CLEAN, OWN_DATA, Mark, foreign, join, sources_to_json
from modules import audit, engine, knowledge, objects, runtime, services
from modules.engine import ProcessRun, StepRun
from modules.identity import Principal, access
from modules.immunity import barrier, deletes
from modules.immunity.models import TaintFinding, TaintHold
from modules.library import LibraryFile
from modules.runtime import AgentRun, delegation, outside, provenance
from modules.services import Gate, ToolShape, Via, control_args, mark_of

log = logging.getLogger(__name__)

MAX_VALUE = 200
#: ile argumentów sterujących jednego wywołania zapisujemy
MAX_ARGS = 20
MAX_PAGE = 100
MAX_DAYS = 365
#: ile dokumentów wiedzy wymieniamy z nazwy jako źródła
MAX_TITLES = 5
_KNOWLEDGE = frozenset({"knowledge_search", "knowledge_read", "knowledge_relation_search"})
_RECORDS = frozenset({"objects_search", "objects_get", "element_read"})
#: wynik obcy dla przebiegu z narzędziami poza bramą nie jest mu przekazywany
WITHHELD = (
    "Wynik zawiera dane spoza firmy, a ten agent ma narzędzia, których XBPM nie pilnuje (np. powłokę albo zapis "
    "plików), więc w trybie blokady go nie dostaje. Napisz w wyniku, czego zabrakło."
)
UNCHECKED = "Bariera nie mogła sprawdzić wywołania, więc zostało wstrzymane."
SHELL_BLOCKED = (
    "Przebieg czytał dane spoza firmy, więc powłoka i komendy lokalne są zablokowane (autor procesu może na to "
    "pozwolić w ustawieniach procesu). Nie obchodź tego innym narzędziem. Napisz w wyniku, czego nie zrobiono."
)
SHELL_WITHHELD = (
    "Wynik zawiera dane spoza firmy, a ten agent ma powłokę, której po ich przeczytaniu nie wolno używać, więc ich "
    "nie dostaje. Napisz w wyniku, czego zabrakło."
)


def shown(value: Any) -> str:
    """Wartość do raportu. Redakcja przed skróceniem, żeby obcięty sekret nie ominął wzorców."""
    clean = redact({"value": value}, text=True)["value"]
    text = clean if isinstance(clean, str) else json.dumps(clean, ensure_ascii=False, default=str)
    return text[:MAX_VALUE] + ("…" if len(text) > MAX_VALUE else "")


class Watch:
    """Implementacja portu ``services.ToolWatch``. Własne błędy zostają w logu."""

    def __init__(self, sessionmaker: async_sessionmaker[AsyncSession]) -> None:
        self.sessionmaker = sessionmaker
        #: narzędzia jednego agenta kończą się równolegle, a lista źródeł to odczyt i zapis
        self._reading = asyncio.Lock()
        #: ostatnio odczytany tryb bariery: gdy nie da się go odczytać, decyduje on
        self._last = "off"

    async def _mode(self, s: AsyncSession) -> str:
        try:
            self._last = await barrier.mode(s)
        except Exception:
            log.warning("Nie odczytano trybu bariery", exc_info=True)
        return self._last

    async def blocking(self) -> bool:
        """Czy trwa tryb blokady. Wołający pyta, gdy bariera zawiodła: wtedy zatrzymuje zamiast przepuścić."""
        try:
            async with self.sessionmaker() as s:
                return await self._mode(s) == "block"
        except Exception:
            return self._last == "block"

    async def step_call(
        self,
        run_id: str,
        step_run_id: str,
        shape: ToolShape,
        args: Mapping[str, Any],
        marks: Mapping[str, Mark],
    ) -> Gate:
        mode = "block" if await self.blocking() else self._last
        try:
            async with self.sessionmaker() as s:
                run = await s.get(ProcessRun, run_id)
                step = await s.get(StepRun, step_run_id)
                if run is None:
                    return Gate()
                gate, verdict = await self._step_gate(s, mode, shape, args, marks, run, step)
                _add(s, shape, args, marks, "step", None, run, step, verdict)
                await s.commit()
                return gate
        except Exception:
            if mode == "block":
                raise
            log.warning("Raport pochodzenia: pominięty krok przebiegu %s", run_id, exc_info=True)
            return Gate()

    async def _step_gate(
        self,
        s: AsyncSession,
        mode: str,
        shape: ToolShape,
        args: Mapping[str, Any],
        marks: Mapping[str, Mark],
        run: ProcessRun,
        step: StepRun | None,
    ) -> tuple[Gate, str | None]:
        if mode == "off":
            return Gate(), None
        found = barrier.guarded(shape, args)
        worst = join(*marks.values())
        pairs = [
            (a, worst if a.path == barrier.EVERYTHING else mark_of(a.path, marks)) for a in found
        ]
        bad = [(a, m) for a, m in pairs if m is not None and m.foreign and not m.confirmed]
        if not bad:
            return Gate(), None
        if mode == "warn":
            names = ", ".join(dict.fromkeys(a.path for a, _ in bad))[:300]
            return Gate(
                warning=f"Ostrzeżenie: dane spoza firmy sterują argumentami: {names}."
            ), "warned"
        guarded = [a for a, _ in bad]
        verdict = await barrier.check(
            s,
            shape,
            args,
            guarded,
            [m for _, m in bad],
            agent=None,
            run=run,
            step=step,
            ask_again=True,
        )
        if verdict.state == "released":
            return Gate(), "released"
        message = barrier.refusal(shape, guarded, verdict)
        return Gate(ok=False, message=message, holds=(verdict.hold_id,)), "held"

    async def gate_agent(
        self,
        run_id: str,
        shape: ToolShape,
        args: Mapping[str, Any],
        request: dict[str, Any] | None = None,
        describe: Callable[[], Awaitable[tuple[str, str]]] | None = None,
    ) -> Gate:
        """``request``: wywołanie usuwa, więc przy obcej treści czeka na człowieka (``deletes``)."""
        mode = self._last
        strict = request is not None or shape.runs_command
        try:
            async with self.sessionmaker() as s:
                mode = await self._mode(s)
                agent = await s.get(AgentRun, run_id)
                mark = provenance.of_run(agent) if agent is not None else None
                if agent is None or mark is None or not mark.foreign:
                    return Gate()
                run, step = await _process_of(s, agent)
                # niezależnie od bariery: komendy i usuwanie przy obcej treści
                if shape.runs_command and not _shell_allowed(run):
                    _shell_audit(s, agent, shape.name)
                    await s.commit()
                    return Gate(ok=False, message=SHELL_BLOCKED)
                if request is not None and (run is None or run.world_id is None):
                    return await _ask_delete(
                        s, shape, args, mark, request, describe, agent, run, step
                    )
                gate, verdict = Gate(), None
                found = barrier.guarded(shape, args) if mode != "off" else []
                if found and mode == "warn":
                    verdict = "warned"
                elif found:
                    decision = await barrier.check(
                        s,
                        shape,
                        args,
                        found,
                        [mark] * len(found),
                        agent=agent,
                        run=run,
                        step=step,
                        ask_again=False,
                    )
                    if decision.state == "released":
                        verdict = "released"
                    else:
                        verdict = "held"
                        gate = Gate(
                            ok=False,
                            message=barrier.refusal(shape, found, decision),
                            holds=(decision.hold_id,),
                        )
                _add(s, shape, args, mark, "gateway", agent, run, step, verdict)
                await s.commit()
                return gate
        except Exception:
            log.warning("Bariera: nie sprawdzono %s w %s", shape.name, run_id, exc_info=True)
            return Gate(ok=False, message=UNCHECKED) if strict or mode == "block" else Gate()

    # ---------------------------------------------------------------- powłoka przy obcej treści

    async def shell_policy(self, s: AsyncSession, run_id: str, builtins: list[str]) -> str:
        """Start przebiegu: ``""`` (bez powłoki), ``allow`` (autor procesu pozwolił), ``removed`` (obca treść od
        startu) albo ``guard`` (powłoka, która musi zniknąć po przeczytaniu obcej treści)."""
        agent = await s.get(AgentRun, run_id)
        if agent is None or "Bash" not in builtins:
            return ""
        run, _step = await _process_of(s, agent)
        if _shell_allowed(run):
            return "allow"
        mark = provenance.of_run(agent)
        return "removed" if mark is not None and mark.foreign else "guard"

    async def shell_call(self, run_id: str, tool: str, args: Mapping[str, Any]) -> str:
        """Hak Claude CLI przed narzędziem poza bramą. Niepusty tekst: wywołania nie wolno wykonać. Źródło z
        zewnątrz (WWW, zewnętrzny MCP) oznacza przebieg od razu, przed kolejnym wywołaniem powłoki."""
        found = outside.classify(tool, args, frozenset())
        async with self.sessionmaker() as s:
            agent = await s.get(AgentRun, run_id)
            if agent is None:
                return SHELL_BLOCKED
            if found is not None and found[0].name != "Bash":
                if found[2] is not None:
                    async with self._reading:
                        await provenance.worsen(s, run_id, found[2])
                        await s.commit()
                return ""
            mark = provenance.of_run(agent)
            if mark is None or not mark.foreign:
                return ""
            run, _step = await _process_of(s, agent)
            if _shell_allowed(run):
                return ""
            _shell_audit(s, agent, tool)
            await s.commit()
            return SHELL_BLOCKED

    # ---------------------------------------------------------------- usuwanie przy obcej treści

    async def step_delete(
        self,
        run_id: str,
        step_run_id: str,
        shape: ToolShape,
        args: Mapping[str, Any],
        mark: Mark,
        operation: str,
    ) -> str:
        """Prośba o usunięcie z kroku „Wywołaj usługę” (po zgodzie wywołuje silnik). Zwraca jej identyfikator."""
        async with self.sessionmaker() as s:
            run = await s.get(ProcessRun, run_id)
            step = await s.get(StepRun, step_run_id)
            label = _service_label(shape, args)
            hold = await deletes.ask(
                s,
                request={
                    "via": deletes.STEP,
                    "name": operation,
                    "service_id": shape.service_id,
                    "service_name": shape.service_name,
                    "args": dict(args),
                },
                label=label,
                mark=mark,
                agent=None,
                run=run,
                step=step,
                once=False,
            )
            await s.commit()
            return hold.id

    async def delete_waiting(self, run_id: str) -> list[str]:
        """Prośby agentów tego przebiegu, o które jeszcze nikt nie zapytał człowieka."""
        async with self.sessionmaker() as s:
            found = await s.scalars(
                select(TaintHold.id)
                .where(
                    TaintHold.process_run_id == run_id,
                    TaintHold.kind == deletes.KIND,
                    TaintHold.status == "pending",
                    TaintHold.task_id.is_(None),
                )
                .order_by(TaintHold.created_at)
                .limit(deletes.MAX_ASKED)
            )
            return list(found)

    async def delete_question(self, holds: list[str]) -> str:
        async with self.sessionmaker() as s:
            return deletes.question(await deletes.rows(s, holds))

    async def delete_answer(
        self, holds: list[str], approve: bool, user_id: str | None
    ) -> list[tuple[str, str, str]]:
        """Decyzja z zadania i wykonanie. Zwraca ``(krok, rzecz, wynik)``."""
        async with self.sessionmaker() as s:
            await deletes.decide(s, holds, approve, user_id)
            await s.commit()
        done = await deletes.execute(self.sessionmaker, holds)
        return [(h.step_id or "", h.title, text) for h, text in done]

    async def delete_step_done(self, holds: list[str], outcome: str) -> None:
        """Krok „Wywołaj usługę” wykonał zatwierdzone usunięcie."""
        async with self.sessionmaker() as s:
            await s.execute(
                update(TaintHold)
                .where(TaintHold.id.in_(holds), TaintHold.status == "approved")
                .values(status="done", outcome=outcome[:500])
            )
            await s.commit()

    async def agent_call(
        self, run_id: str, shape: ToolShape, args: Mapping[str, Any], via: Via
    ) -> None:
        try:
            async with self.sessionmaker() as s:
                agent = await s.get(AgentRun, run_id)
                mark = provenance.of_run(agent) if agent is not None else None
                if agent is None or mark is None or not mark.foreign:
                    return
                run, step = await _process_of(s, agent)
                if _add(s, shape, args, mark, via, agent, run, step, None):
                    await s.commit()
        except Exception:
            log.warning("Raport pochodzenia: pominięte %s w %s", shape.name, run_id, exc_info=True)

    async def agent_read(self, run_id: str, mark: Mark) -> str:
        if mark == CLEAN:
            return ""
        try:
            async with self._reading, self.sessionmaker() as s:
                await provenance.worsen(s, run_id, mark)
                await s.commit()
                return await _withheld(s, run_id, mark)
        except Exception:
            log.warning("Pochodzenie danych przebiegu %s pominięte", run_id, exc_info=True)
            return await self._unchecked()

    async def builtin_read(
        self, run_id: str, name: str, value: Any, args: Mapping[str, Any] | None = None
    ) -> str:
        try:
            async with self.sessionmaker() as s:
                mark = await _builtin_mark(s, run_id, name, value, args or {})
        except Exception:
            log.warning("Pochodzenie wyniku %s w %s pominięte", name, run_id, exc_info=True)
            return await self._unchecked()
        return await self.agent_read(run_id, mark)

    async def _unchecked(self) -> str:
        """Nieznane pochodzenie wyniku zatrzymuje go tylko w trybie blokady."""
        return UNCHECKED if await self.blocking() else ""

    async def seal(
        self,
        s: AsyncSession,
        run_id: str,
        builtins: list[str],
        external: bool,
        service_ids: list[str],
    ) -> str:
        """Sam odczyt: woła to menedżer przebiegów w swojej sesji i sam zapisuje ślad."""
        run = await s.get(AgentRun, run_id)
        if run is None or await barrier.mode(s) != "block":
            return ""
        mark = provenance.of_run(run)
        exposed = (
            bool(mark and mark.foreign) or external or bool(barrier.SOURCE_BUILTINS & set(builtins))
        )
        for service_id in dict.fromkeys(service_ids):
            if exposed:
                break
            try:
                svc = await services.get(s, service_id)
            except DomainError:
                continue
            exposed = services.response_mark(svc).foreign
        if exposed:
            return "sealed"
        return "open" if barrier.SINK_BUILTINS & set(builtins) else ""

    async def step_holds(self, run_id: str, step_id: str) -> list[str]:
        async with self.sessionmaker() as s:
            rows = await s.scalars(
                select(TaintHold.id)
                .where(
                    TaintHold.process_run_id == run_id,
                    TaintHold.step_id == step_id,
                    TaintHold.kind == "value",
                    TaintHold.status == "pending",
                    TaintHold.task_id.is_(None),
                )
                .order_by(TaintHold.created_at)
                .limit(MAX_ARGS)
            )
            return list(rows)

    async def question(self, holds: list[str]) -> str:
        async with self.sessionmaker() as s:
            return await barrier.question(s, holds)

    async def asked(self, holds: list[str], task_id: str) -> None:
        async with self.sessionmaker() as s:
            await s.execute(
                update(TaintHold).where(TaintHold.id.in_(holds)).values(task_id=task_id)
            )
            await s.commit()

    async def decide(self, holds: list[str], approve: bool, user_id: str | None) -> None:
        async with self.sessionmaker() as s:
            await barrier.decide(s, holds, approve, user_id)
            await s.commit()


async def _withheld(s: AsyncSession, run_id: str, mark: Mark) -> str:
    """Przebieg z narzędziami poza bramą (``open``) nie dostaje w trybie blokady obcych wyników z bramy, a przebieg
    z powłoką, której nie da się zablokować w locie (``guard``), nie dostaje ich nigdy."""
    if not mark.foreign:
        return ""
    run = await s.get(AgentRun, run_id, populate_existing=True)
    if run is not None and run.barrier == "guard":
        return SHELL_WITHHELD
    if run is None or run.barrier != "open" or await barrier.mode(s) != "block":
        return ""
    return WITHHELD


def _shell_allowed(run: ProcessRun | None) -> bool:
    """Ustawienie procesu z chwili startu przebiegu. Rozmowa i przebieg poza procesem nie mają wyjątku."""
    return run is not None and (run.spec or {}).get("foreign_shell") is True


def _shell_audit(s: AsyncSession, agent: AgentRun, tool: str) -> None:
    audit.record(
        s,
        action="immunity.shell_blocked",
        actor_type=audit.ActorType.AGENT,
        actor_id=agent.agent_id,
        outcome="failure",
        target_type="agent_run",
        target_id=agent.id,
        run_id=agent.id,
        data={"tool": tool[:160]},
    )


def _service_label(shape: ToolShape, args: Mapping[str, Any]) -> str:
    what = json.dumps(redact(dict(args)), ensure_ascii=False, default=str)
    return f"{shape.service_name}: {shape.title or shape.name} {what}"[:200]


async def _ask_delete(
    s: AsyncSession,
    shape: ToolShape,
    args: Mapping[str, Any],
    mark: Mark,
    request: dict[str, Any],
    describe: Callable[[], Awaitable[tuple[str, str]]] | None,
    agent: AgentRun,
    run: ProcessRun | None,
    step: StepRun | None,
) -> Gate:
    if request.get("via") == "service":
        label, version = _service_label(shape, args), ""
        request = {**request, "service_name": shape.service_name}
    elif describe is not None:
        try:
            label, version = await describe()
        except DomainError as exc:  # i tak by się nie udało, więc nie ma o co pytać
            return Gate(ok=False, message=exc.message)
    else:
        label, version = f"{shape.name} {json.dumps(dict(args), ensure_ascii=False)}", ""
    hold = await deletes.ask(
        s,
        request={**request, "version": version, "run_id": agent.id},
        label=label,
        mark=mark,
        agent=agent,
        run=run,
        step=step,
    )
    _add(s, shape, args, mark, "gateway", agent, run, step, "held")
    await s.commit()
    return Gate(ok=False, message=deletes.message(hold))


def _add(
    s: AsyncSession,
    shape: ToolShape,
    args: Mapping[str, Any],
    marks: Mark | Mapping[str, Mark],
    via: Via,
    agent: AgentRun | None,
    run: ProcessRun | None,
    step: StepRun | None,
    verdict: str | None,
) -> int:
    """Wpisy dla obcych argumentów sterujących. ``marks``: jedna etykieta (agent) albo osobna dla argumentu (krok)."""
    added = 0
    for arg in control_args(shape, args):
        mark = marks if isinstance(marks, Mark) else mark_of(arg.path, marks)
        if mark is None or not mark.foreign:
            continue
        s.add(
            TaintFinding(
                agent_run_id=agent.id if agent else None,
                process_run_id=run.id if run else None,
                process_id=run.process_id if run else None,
                process_name=run.name if run else None,
                step_id=step.step_id if step else None,
                step_title=step.title if step else None,
                via=via,
                service_id=shape.service_id,
                service_name=shape.service_name[:200],
                tool=shape.name[:160],
                title=(shape.title or shape.name)[:200],
                argument=arg.path[:200],
                kind=arg.kind,
                value=shown(arg.value),
                sources=sources_to_json(mark.sources),
                confirmed=mark.confirmed,
                verdict=verdict,
            )
        )
        added += 1
        if added >= MAX_ARGS:
            break
    return added


async def _process_of(s: AsyncSession, agent: AgentRun) -> tuple[ProcessRun | None, StepRun | None]:
    """Przebieg procesu i krok agenta. Sub-agent dziedziczy je po przebiegu głównym."""
    root = agent
    while root.parent_run_id:
        parent = await s.get(AgentRun, root.parent_run_id)
        if parent is None:
            break
        root = parent
    run = await s.get(ProcessRun, root.context_ref) if root.context_ref else None
    if run is None:
        return None, None
    # silnik podaje rekord kroku jako rozmowę przebiegu agenta
    step = await s.get(StepRun, root.conversation_id) if root.conversation_id else None
    return run, step if step is not None and step.run_id == run.id else None


async def _runs_mark(s: AsyncSession, where: ColumnElement[bool]) -> Mark:
    """Pochodzenie tego, co zostało po przebiegach (pamięć, biblioteka, dawne wyniki): obce, gdy któryś był obcy."""
    rows = await s.scalars(
        select(AgentRun).where(where, AgentRun.taint == "foreign").limit(MAX_TITLES)
    )
    return join(OWN_DATA, *(provenance.of_run(r) for r in rows))


async def _kept_mark(
    s: AsyncSession, run: AgentRun, name: str, args: Mapping[str, Any]
) -> Mark | None:
    """Dane zapisane przez wcześniejsze przebiegi i czytane ponownie. ``None``: inne narzędzie."""
    if name == "memory_search":
        limit = int(args.get("limit") or 5)
        hits = await knowledge.search(s, run.agent_id, str(args.get("query", "")), limit)
        return await _runs_mark(s, AgentRun.id.in_([h.run_id for h in hits if h.run_id]))
    if name == "library_read":
        file = await s.get(LibraryFile, str(args.get("id") or ""))
        return await _runs_mark(s, AgentRun.id == (file.run_id if file else None))
    if name == "agent_runs_search":
        found = await engine.history.search(
            s,
            agent_id=run.agent_id,
            user_id=run.owner_id,
            query=str(args.get("query", "")),
            days=int(args.get("days") or 30),
            limit=max(1, min(int(args.get("limit") or 10), 20)),
        )
        ids = [h["run_id"] for h in found]
        return await _runs_mark(
            s, and_(AgentRun.context_ref.in_(ids), AgentRun.agent_id == run.agent_id)
        )
    return None


async def _builtin_mark(
    s: AsyncSession, run_id: str, name: str, value: Any, args: Mapping[str, Any]
) -> Mark:
    """Pochodzenie wyniku narzędzia wbudowanego. Czego nie umiemy rozstrzygnąć, to własne dane firmy."""
    if name == engine.excerpts.TOOL:
        return CLEAN  # treść z polecenia, jej pochodzenie przebieg agenta ma od startu
    data = getattr(value, "value", value)  # ``RichResult`` niesie wartość obok obrazów
    run = await s.get(AgentRun, run_id)
    if run is not None and (kept := await _kept_mark(s, run, name, args)) is not None:
        return kept
    if name == "builder_save_record" and run is not None and isinstance(data, dict):
        # rekord zapisany przez agenta z obcymi danymi zostaje obcy także przy późniejszym odczycie
        mark = provenance.of_run(run)
        record = await s.get(objects.ObjectRecord, str(data.get("id") or ""))
        if record is not None and mark is not None and mark.foreign:
            await objects.records.mark_origin(s, record, mark.label)
            await s.commit()
        return OWN_DATA
    if name == delegation.DELEGATE:
        # wynik ma pochodzenie tego sub-agenta. Równoległych nie rozróżniamy, więc liczą się wszyscy
        children = await s.scalars(select(AgentRun).where(AgentRun.parent_run_id == run_id))
        return join(OWN_DATA, *(provenance.of_run(c) for c in children))
    if not isinstance(data, dict):
        return OWN_DATA  # komunikat, np. „nic nie znaleziono”
    if name in _KNOWLEDGE:
        found = data.get("wyniki")
        items = found if isinstance(found, list) else [data]
        titles = [str(x.get("title") or "") for x in items if isinstance(x, dict)]
        return join(*(foreign("knowledge", t) for t in list(dict.fromkeys(titles))[:MAX_TITLES]))
    if name in _RECORDS:
        found = data.get("items")
        items = found if isinstance(found, list) else [data]
        ids = [str(x["record_id"]) for x in items if isinstance(x, dict) and x.get("record_id")]
        return await objects.records.origin(s, ids)
    return OWN_DATA


# ---------------------------------------------------------------- odczyt


def to_dict(f: TaintFinding) -> dict[str, Any]:
    return {
        "id": f.id,
        "agent_run_id": f.agent_run_id,
        "process_run_id": f.process_run_id,
        "step_id": f.step_id,
        "step_title": f.step_title,
        "via": f.via,
        "service_id": f.service_id,
        "service_name": f.service_name,
        "tool": f.tool,
        "title": f.title or f.tool,
        "argument": f.argument,
        "kind": f.kind,
        "value": f.value,
        "sources": f.sources,
        "confirmed": f.confirmed,
        "verdict": f.verdict,
        "created_at": f.created_at.isoformat(),
    }


def hold_dict(h: TaintHold) -> dict[str, Any]:
    return {
        "id": h.id,
        "agent_run_id": h.agent_run_id,
        "process_run_id": h.process_run_id,
        "task_id": h.task_id,
        "service_name": h.service_name,
        "tool": h.tool,
        "title": h.title or h.tool,
        "arguments": h.arguments,
        "status": h.status,
        "kind": h.kind,
        "outcome": h.outcome,
        "created_at": h.created_at.isoformat(),
    }


def _visible_holds(p: Principal) -> ColumnElement[bool] | None:
    process_runs, agent_runs = (
        engine.visibility.visible_clause(p),
        runtime.visibility.visible_clause(p),
    )
    if process_runs is None or agent_runs is None:
        return None
    return or_(
        TaintHold.process_run_id.in_(select(ProcessRun.id).where(process_runs)),
        and_(
            TaintHold.process_run_id.is_(None),
            TaintHold.agent_run_id.in_(select(AgentRun.id).where(agent_runs)),
        ),
    )


async def waiting(
    s: AsyncSession, p: Principal, *, limit: int = 25, offset: int = 0
) -> dict[str, Any]:
    """Wywołania wstrzymane przez barierę, które czekają na człowieka, najstarsze pierwsze."""
    # przebieg zakończony albo przerwany niczego już nie wyśle
    closed = select(ProcessRun.id).where(ProcessRun.status.not_in(engine.OPEN_STATUSES))
    where: ColumnElement[bool] = and_(
        TaintHold.status == "pending",
        or_(TaintHold.process_run_id.is_(None), TaintHold.process_run_id.not_in(closed)),
    )
    if (visible := _visible_holds(p)) is not None:
        where = and_(where, visible)
    total = await s.scalar(select(func.count()).select_from(TaintHold).where(where)) or 0
    rows = await s.scalars(
        select(TaintHold)
        .where(where)
        .order_by(TaintHold.created_at, TaintHold.id)
        .limit(max(1, min(limit, MAX_PAGE)))
        .offset(max(0, offset))
    )
    return {"items": [hold_dict(h) for h in rows], "total": total}


async def decide_hold(s: AsyncSession, p: Principal, hold_id: str, approve: bool) -> dict[str, Any]:
    """Decyzja z listy wstrzymanych (bez commitu): właściciel przebiegu albo administrator. Wywołanie z otwartym
    zadaniem i usunięcie w procesie rozstrzyga się w zadaniu. Zgodę na usunięcie wołający po commicie wykonuje
    (``deletes.execute``)."""
    hold = await s.get(TaintHold, hold_id)
    where = _visible_holds(p)
    if hold is not None and where is not None:
        hold = await s.scalar(select(TaintHold).where(TaintHold.id == hold_id, where))
    if hold is None:
        raise NotFound("wstrzymane wywołanie", hold_id)
    run = await s.get(ProcessRun, hold.process_run_id) if hold.process_run_id else None
    agent = await s.get(AgentRun, hold.agent_run_id) if hold.agent_run_id else None
    owner = run.owner_id if run else (agent.owner_id if agent else None)
    if owner != p.user_id and not access.is_admin(p):
        raise DomainError(
            "immunity.forbidden",
            "Decyzję podejmuje właściciel przebiegu albo administrator.",
            status_code=403,
        )
    if hold.task_id or (hold.kind == deletes.KIND and hold.process_run_id):
        raise DomainError(
            "immunity.in_task", "To wywołanie rozstrzyga się w zadaniu przebiegu.", status_code=409
        )
    if hold.kind == deletes.KIND:
        if approve and (why := await deletes.check([hold], p)):
            raise DomainError("immunity.delete_forbidden", why, status_code=403)
        decided = await deletes.decide(s, [hold.id], approve, p.user_id)
    else:
        decided = await barrier.decide(s, [hold.id], approve, p.user_id)
    if not decided:
        raise DomainError(
            "immunity.decided", "Ktoś już zdecydował o tym wywołaniu.", status_code=409
        )
    await s.refresh(hold)
    return hold_dict(hold)


async def _page(
    s: AsyncSession, where: ColumnElement[bool], limit: int, offset: int
) -> dict[str, Any]:
    total = await s.scalar(select(func.count()).select_from(TaintFinding).where(where)) or 0
    rows = await s.scalars(
        select(TaintFinding)
        .where(where)
        .order_by(TaintFinding.created_at, TaintFinding.id)
        .limit(max(1, min(limit, MAX_PAGE)))
        .offset(max(0, offset))
    )
    return {"items": [to_dict(f) for f in rows], "total": total}


async def for_process_run(
    s: AsyncSession, run_id: str, *, limit: int = 50, offset: int = 0
) -> dict[str, Any]:
    """Obserwacje przebiegu procesu razem z jego gałęziami, w kolejności wywołań."""
    tree = select(ProcessRun.id).where(ProcessRun.id == run_id).cte("run_tree", recursive=True)
    tree = tree.union(select(ProcessRun.id).join(tree, ProcessRun.parent_run_id == tree.c.id))
    return await _page(s, TaintFinding.process_run_id.in_(select(tree.c.id)), limit, offset)


async def for_agent_run(
    s: AsyncSession, run_id: str, *, limit: int = 50, offset: int = 0
) -> dict[str, Any]:
    """Obserwacje przebiegu agenta razem z jego sub-agentami, w kolejności wywołań."""
    tree = select(AgentRun.id).where(AgentRun.id == run_id).cte("run_tree", recursive=True)
    tree = tree.union(select(AgentRun.id).join(tree, AgentRun.parent_run_id == tree.c.id))
    return await _page(s, TaintFinding.agent_run_id.in_(select(tree.c.id)), limit, offset)


def _visible(p: Principal) -> ColumnElement[bool] | None:
    """Widać obserwacje z przebiegów, które osoba i tak może otworzyć (``None`` = wszystkie)."""
    process_runs, agent_runs = (
        engine.visibility.visible_clause(p),
        runtime.visibility.visible_clause(p),
    )
    if process_runs is None or agent_runs is None:
        return None
    return or_(
        TaintFinding.process_run_id.in_(select(ProcessRun.id).where(process_runs)),
        and_(
            TaintFinding.process_run_id.is_(None),
            TaintFinding.agent_run_id.in_(select(AgentRun.id).where(agent_runs)),
        ),
    )


async def report(
    s: AsyncSession, p: Principal, *, days: int = 30, limit: int = 25, offset: int = 0
) -> dict[str, Any]:
    """Gdzie obca wartość steruje narzędziem: grupy (proces, krok, narzędzie, argument) od najczęstszych, z liczbą
    wywołań i ostatnim przykładem."""
    where = TaintFinding.created_at >= utcnow() - timedelta(days=max(1, min(days, MAX_DAYS)))
    if (visible := _visible(p)) is not None:
        where = and_(where, visible)
    keys = (
        TaintFinding.process_id,
        TaintFinding.step_id,
        TaintFinding.via,
        TaintFinding.service_id,
        TaintFinding.service_name,
        TaintFinding.tool,
        TaintFinding.argument,
        TaintFinding.kind,
        TaintFinding.confirmed,
        TaintFinding.verdict,
    )
    calls = func.count()
    groups = select(
        *keys,
        calls.label("calls"),
        func.count(
            func.distinct(func.coalesce(TaintFinding.process_run_id, TaintFinding.agent_run_id))
        ).label("runs"),
        func.max(TaintFinding.created_at).label("last_at"),
    )
    grouped = groups.where(where).group_by(*keys)
    total = await s.scalar(select(func.count()).select_from(grouped.subquery())) or 0
    rows = await s.execute(
        grouped.order_by(calls.desc(), func.max(TaintFinding.created_at).desc(), *keys)
        .limit(max(1, min(limit, MAX_PAGE)))
        .offset(max(0, offset))
    )
    items = []
    for row in rows.all():
        same = [k.is_(None) if v is None else k == v for k, v in zip(keys, row, strict=False)]
        last = await s.scalar(
            select(TaintFinding)
            .where(where, *same)
            .order_by(TaintFinding.created_at.desc(), TaintFinding.id)
            .limit(1)
        )
        if last is not None:  # przebieg usunięty między zapytaniami
            items.append(
                {
                    **to_dict(last),
                    "process_id": last.process_id,
                    "process_name": last.process_name,
                    "calls": row.calls,
                    "runs": row.runs,
                }
            )
    return {"items": items, "total": total, "days": max(1, min(days, MAX_DAYS))}
