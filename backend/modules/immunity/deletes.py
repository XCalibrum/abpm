# SPDX-License-Identifier: LicenseRef-ABPM
"""Usuwanie przy obcej treści: agent nie usuwa sam, tylko zapisuje prośbę, a decyduje człowiek.

Zasada działa zawsze, niezależnie od ustawienia ``immunity.barrier``. Prośba to ``TaintHold`` z ``kind="delete"``:
``pending`` → ``approved`` (zgoda, jeszcze nie wykonane) → ``done`` albo ``rejected``. Przebieg procesu pyta zadaniem
właściciela procesu, rozmowa i przebieg poza procesem czekają na ``/runs/foreign``. Po zgodzie usuwa serwer
z prawami decydującego (``EXECUTORS``, wpinane w ``app/wiring.py``), więc zgoda nie wraca do agenta jako pozwolenie.
"""

from __future__ import annotations

import hashlib
import json
import logging
from collections.abc import Awaitable, Callable, Iterable, Mapping
from dataclasses import dataclass
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.db import utcnow
from app.core.errors import DomainError
from app.core.redaction import redact
from app.core.taint import Mark, sources_to_json
from modules import audit
from modules.engine import ProcessRun, StepRun
from modules.identity import Principal, User, principal_for
from modules.immunity import barrier
from modules.immunity.models import TaintHold
from modules.runtime import AgentRun

log = logging.getLogger(__name__)

KIND = "delete"
#: nazwy rodzajów źródeł w treści zadania (te same co ``foreign.source.*`` w UI)
SOURCE_NAMES = {
    "event": "zdarzenie",
    "web_form": "formularz",
    "app": "aplikacja",
    "mail": "poczta",
    "file": "plik",
    "record": "rekord",
    "service": "usługa",
    "web": "WWW",
    "mcp": "serwer MCP",
    "knowledge": "wiedza",
    "error": "komunikat błędu",
}
#: ile próśb najwyżej trafia do jednego zadania
MAX_ASKED = 50
#: prośba kroku „Wywołaj usługę”: po zgodzie wywołanie robi silnik, a nie ``EXECUTORS``
STEP = "step"
LOST = "Serwer przerwał pracę w trakcie usuwania. Sprawdź, czy rzecz nadal istnieje."
CHANGED = (
    "Rzecz zmieniła się od czasu prośby, więc nie została usunięta. Sprawdź ją i usuń ręcznie."
)


@dataclass(frozen=True)
class Executor:
    """``run(prośba, decydujący)`` usuwa i zwraca opis wyniku. ``check``: czemu ta osoba nie może (albo pusto)."""

    run: Callable[[Mapping[str, Any], Principal], Awaitable[str]]
    check: Callable[[Mapping[str, Any], Principal], Awaitable[str]]


#: ``request["via"]`` → wykonawca (``builtin``, ``service``)
EXECUTORS: dict[str, Executor] = {}


def _digest(request: Mapping[str, Any]) -> str:
    raw = json.dumps(
        [request.get("via"), request.get("name"), request.get("service_id"), request.get("args")],
        ensure_ascii=False,
        sort_keys=True,
        default=str,
    )
    return hashlib.sha256(raw.encode()).hexdigest()


async def ask(
    s: AsyncSession,
    *,
    request: dict[str, Any],
    label: str,
    mark: Mark,
    agent: AgentRun | None,
    run: ProcessRun | None,
    step: StepRun | None,
    once: bool = True,
) -> TaintHold:
    """Prośba o usunięcie (bez commitu). ``once``: ta sama prośba w tym zasięgu, czekająca albo odrzucona, nie
    powstaje drugi raz. Wykonana zgoda nigdy nie obejmuje następnego usunięcia."""
    scope = await barrier.scope_of(s, agent, run)
    key = _digest(request)
    if once:
        same = await s.scalar(
            select(TaintHold)
            .where(
                TaintHold.scope == scope,
                TaintHold.digest == key,
                TaintHold.kind == KIND,
                TaintHold.status.in_(("pending", "rejected")),
            )
            .order_by(TaintHold.created_at.desc())
            .limit(1)
        )
        if same is not None:
            return same
    hold = TaintHold(
        scope=scope,
        digest=key,
        kind=KIND,
        status="pending",
        agent_run_id=agent.id if agent else None,
        process_run_id=run.id if run else None,
        step_id=step.step_id if step else None,
        service_id=request.get("service_id"),
        service_name=str(request.get("service_name") or "")[:200],
        tool=str(request.get("name") or "")[:160],
        title=label[:200],
        arguments=[
            {
                "argument": "rzecz",
                "kind": "target",
                "value": barrier.shown(label),
                "sources": sources_to_json(mark.sources),
            }
        ],
        shown=barrier.shown(request.get("args") or {}, barrier.SHOWN_REST),
        request=redact(request) if request.get("via") == STEP else request,
    )
    s.add(hold)
    await s.flush()
    audit.record(
        s,
        action="immunity.delete_requested",
        actor_type=audit.ActorType.AGENT if agent else audit.ActorType.SYSTEM,
        actor_id=agent.agent_id if agent else None,
        target_type="taint_hold",
        target_id=hold.id,
        run_id=agent.id if agent else (run.id if run else None),
        data={"tool": hold.tool, "item": barrier.shown(label, 200)},
    )
    return hold


def message(hold: TaintHold) -> str:
    """Odpowiedź dla agenta zamiast wyniku usunięcia."""
    if hold.status == "rejected":
        return "Człowiek nie zgodził się na to usunięcie. Nie ponawiaj go."
    where = (
        "Właściciel procesu dostanie zadanie z decyzją po zakończeniu tego kroku."
        if hold.process_run_id
        else "Decyzję podejmuje człowiek na ekranie „Wstrzymane wywołania” (/runs/foreign). Powiedz mu to."
    )
    return (
        "NIE usunięte. Przebieg czytał dane spoza firmy, więc nie usuwasz sam. Prośba o usunięcie została zapisana. "
        f"{where} Nie ponawiaj, nie obchodź tego innym narzędziem i nie pisz, że usunięte. Dokończ resztę zadania."
    )


async def rows(s: AsyncSession, holds: Iterable[str]) -> list[TaintHold]:
    found = await s.scalars(
        select(TaintHold)
        .where(TaintHold.id.in_(list(holds)), TaintHold.kind == KIND)
        .order_by(TaintHold.created_at, TaintHold.id)
    )
    return list(found)


async def of_task(s: AsyncSession, task_id: str) -> list[TaintHold]:
    found = await s.scalars(
        select(TaintHold).where(TaintHold.task_id == task_id, TaintHold.kind == KIND)
    )
    return list(found)


def question(holds: list[TaintHold]) -> str:
    parts = [
        "Przebieg czytał dane spoza firmy, więc nic nie usunął sam. Zdecyduj o poniższych rzeczach. „Usuń” usuwa je "
        "z Twoimi uprawnieniami, „Anuluj” zostawia. Przebieg czeka na tę decyzję.",
    ]
    for hold in holds:
        sources = ", ".join(
            f"{SOURCE_NAMES.get(str(x.get('kind')), 'inne')} {x.get('name') or ''}".strip()
            for x in (hold.arguments[0].get("sources") if hold.arguments else None) or []
        )
        value = hold.arguments[0]["value"] if hold.arguments else hold.title
        parts.append(barrier._block(value))
        if sources:
            parts.append(f"Źródła obcych danych w przebiegu: {sources}")
    return "\n\n".join(parts)


async def check(holds: list[TaintHold], principal: Principal) -> str:
    """Pierwszy powód, dla którego ta osoba nie może wykonać którejś z próśb (pusto: może wszystkie)."""
    for hold in holds:
        request = hold.request or {}
        executor = EXECUTORS.get(str(request.get("via")))
        if executor is not None and (why := await executor.check(request, principal)):
            return f"{hold.title}: {why}"
    return ""


async def decide(s: AsyncSession, holds: Iterable[str], approve: bool, user_id: str | None) -> int:
    """Zapisuje decyzję o czekających prośbach (bez commitu i bez usuwania)."""
    done = 0
    for hold in await rows(s, holds):
        res = await s.execute(
            update(TaintHold)
            .where(TaintHold.id == hold.id, TaintHold.status == "pending")
            .values(
                status="approved" if approve else "rejected",
                decided_by=user_id,
                decided_at=utcnow(),
            )
        )
        if not res.rowcount:  # type: ignore[attr-defined]
            continue
        done += 1
        audit.record(
            s,
            action="immunity.delete_approved" if approve else "immunity.delete_rejected",
            actor_type=audit.ActorType.USER if user_id else audit.ActorType.SYSTEM,
            actor_id=user_id,
            target_type="taint_hold",
            target_id=hold.id,
            run_id=hold.agent_run_id or hold.process_run_id,
            data={"tool": hold.tool, "item": hold.title},
        )
    return done


async def principal_of(s: AsyncSession, user_id: str | None) -> Principal | None:
    user = await s.get(User, user_id) if user_id else None
    return await principal_for(s, user) if user is not None and user.is_active else None


async def execute(
    sessionmaker: async_sessionmaker[AsyncSession], holds: Iterable[str]
) -> list[tuple[TaintHold, str]]:
    """Wykonuje zatwierdzone prośby z prawami decydującego, każdą najwyżej raz. Zwraca wyniki w kolejności próśb
    (także wcześniej wykonanych i odrzuconych)."""
    out: list[tuple[TaintHold, str]] = []
    async with sessionmaker() as s:
        found = await rows(s, holds)
    for hold in found:
        if hold.status == "rejected":
            out.append((hold, "Anulowano, nie usunięto."))
            continue
        if hold.status == "done":
            out.append((hold, hold.outcome))
            continue
        if hold.status != "approved" or (hold.request or {}).get("via") == STEP:
            continue
        async with sessionmaker() as s:
            # zajęcie przed usunięciem: przerwana praca serwera nie usuwa drugi raz
            claimed = await s.execute(
                update(TaintHold)
                .where(TaintHold.id == hold.id, TaintHold.status == "approved")
                .values(status="done", outcome=LOST)
            )
            await s.commit()
            if not claimed.rowcount:  # type: ignore[attr-defined]
                continue
            principal = await principal_of(s, hold.decided_by)
        ok = False
        request = hold.request or {}
        executor = EXECUTORS.get(str(request.get("via")))
        try:
            if principal is None or executor is None:
                raise DomainError("immunity.no_executor", "Nie da się wykonać tego usunięcia.")
            text, ok = await executor.run(request, principal), True
        except DomainError as exc:
            text = f"Nie usunięto. {exc.message}"
        except Exception:
            log.exception("Usunięcie z prośby %s nie zadziałało", hold.id)
            text = "Nie usunięto: narzędzie nie zadziałało (szczegóły w logu serwera)."
        async with sessionmaker() as s:
            await s.execute(update(TaintHold).where(TaintHold.id == hold.id).values(outcome=text))
            audit.record(
                s,
                action="immunity.delete_executed",
                actor_type=audit.ActorType.USER,
                actor_id=hold.decided_by,
                outcome="success" if ok else "failure",
                target_type="taint_hold",
                target_id=hold.id,
                run_id=hold.agent_run_id or hold.process_run_id,
                data={"tool": hold.tool, "item": hold.title, "result": text[:500]},
            )
            await s.commit()
        out.append((hold, text))
    return out
