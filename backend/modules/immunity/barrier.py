# SPDX-License-Identifier: LicenseRef-ABPM
"""Bariera (układ odpornościowy, etap 2): wstrzymane wywołania, zgoda człowieka i narzędzia poza bramą.

Decyzja należy do kodu: w trybie blokady obca, niezatwierdzona wartość w argumencie sterującym nie wychodzi, dopóki
człowiek nie zobaczy tej właśnie wartości i jej nie przyjmie. Zgoda dotyczy narzędzia, wartości argumentów sterujących
i zasięgu (przebieg procesu z gałęziami, rozmowa albo przebieg agenta), więc inna wartość pyta od nowa.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import utcnow
from app.core.redaction import redact
from app.core.taint import Mark, sources_to_json
from modules import audit, settings
from modules.engine import ProcessRun, StepRun
from modules.immunity.models import TaintHold
from modules.runtime import AgentRun
from modules.services import ControlArg, ToolShape, control_args, oversized

#: ile znaków wartości widzi człowiek w pytaniu (reszta jest liczona, ale nie pokazana)
SHOWN_VALUE = 4000
#: pozostałe argumenty wywołania (nie sterują, pokazywane dla kontekstu)
SHOWN_REST = 2000
#: ścieżka wpisu zastępczego, gdy argumentów jest zbyt dużo, żeby obejrzeć każdy
EVERYTHING = "*"
#: narzędzia CLI, których brama XBPM nie widzi, a potrafią coś wysłać albo zapisać
SINK_BUILTINS = frozenset({"Bash", "Write", "Edit"})
#: narzędzia CLI, których wynik przychodzi z zewnątrz
SOURCE_BUILTINS = frozenset({"WebFetch", "WebSearch"})


async def mode(s: AsyncSession) -> str:
    return str(await settings.get_value(s, settings.IMMUNITY_BARRIER))


def text_of(value: Any) -> str:
    return value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, default=str)


def shown(value: Any, limit: int = SHOWN_VALUE) -> str:
    """Wartość dla człowieka: redakcja sekretów, potem skrócenie z liczbą pominiętych znaków."""
    clean = redact({"value": value}, text=True)["value"]
    text = text_of(clean)
    return text if len(text) <= limit else f"{text[:limit]}… (jeszcze {len(text) - limit} znaków)"


def guarded(shape: ToolShape, args: Mapping[str, Any]) -> list[ControlArg]:
    found = control_args(shape, args, every=True)
    if oversized(args):  # nie umiemy obejrzeć wszystkiego, więc pyta o całość
        found.append(ControlArg(EVERYTHING, "target", dict(args)))
    return found


def digest(shape: ToolShape, found: Sequence[ControlArg]) -> str:
    values = sorted(
        (a.path, a.kind, json.dumps(a.value, ensure_ascii=False, sort_keys=True, default=str))
        for a in found
    )
    raw = json.dumps([shape.service_id or "", shape.name, values], ensure_ascii=False)
    return hashlib.sha256(raw.encode()).hexdigest()


async def scope_of(s: AsyncSession, agent: AgentRun | None, run: ProcessRun | None) -> str:
    if run is not None:
        root = run
        while root.parent_run_id:
            parent = await s.get(ProcessRun, root.parent_run_id)
            if parent is None:
                break
            root = parent
        return f"p:{root.id}"
    assert agent is not None
    top = agent
    while top.parent_run_id:
        above = await s.get(AgentRun, top.parent_run_id)
        if above is None:
            break
        top = above
    return f"c:{top.conversation_id}" if top.conversation_id else f"a:{top.id}"


@dataclass(frozen=True)
class Verdict:
    """``state``: released (człowiek już się zgodził), rejected (odmówił) albo pending (czeka)."""

    state: str
    hold_id: str


async def check(
    s: AsyncSession,
    shape: ToolShape,
    args: Mapping[str, Any],
    found: Sequence[ControlArg],
    marks: Sequence[Mark | None],
    *,
    agent: AgentRun | None,
    run: ProcessRun | None,
    step: StepRun | None,
    ask_again: bool,
) -> Verdict:
    """Zgoda dla tych wartości w tym zasięgu albo wstrzymanie (bez commitu). ``marks``: etykieta każdej pozycji
    ``found``. ``ask_again``: po odmowie zapytaj ponownie (krok procesu), zamiast odpowiadać od razu odmową."""
    scope = await scope_of(s, agent, run)
    key = digest(shape, found)
    rows = list(
        await s.scalars(
            select(TaintHold)
            .where(TaintHold.scope == scope, TaintHold.digest == key)
            .order_by(TaintHold.created_at.desc())
        )
    )
    for row in rows:
        if row.status == "approved":
            return Verdict("released", row.id)
    for row in rows:
        if row.status == "pending":
            return Verdict("pending", row.id)
    if rows and not ask_again:
        return Verdict("rejected", rows[0].id)
    control = {a.path for a in found}
    hold = TaintHold(
        scope=scope,
        digest=key,
        status="pending",
        agent_run_id=agent.id if agent else None,
        process_run_id=run.id if run else None,
        step_id=step.step_id if step else None,
        service_id=shape.service_id,
        service_name=shape.service_name[:200],
        tool=shape.name[:160],
        title=(shape.title or shape.name)[:200],
        arguments=[
            {
                "argument": a.path[:200],
                "kind": a.kind,
                "value": shown(a.value),
                "sources": sources_to_json(m.sources) if m else [],
            }
            for a, m in zip(found, marks, strict=True)
        ],
        shown=""
        if EVERYTHING in control
        else shown({k: v for k, v in args.items() if k not in control}, SHOWN_REST),
    )
    s.add(hold)
    await s.flush()
    audit.record(
        s,
        action="immunity.held",
        actor_type=audit.ActorType.AGENT if agent else audit.ActorType.SYSTEM,
        actor_id=agent.agent_id if agent else None,
        outcome="failure",
        target_type="taint_hold",
        target_id=hold.id,
        run_id=agent.id if agent else (run.id if run else None),
        data={"tool": shape.name[:160], "arguments": sorted(control)[:20]},
    )
    return Verdict("pending", hold.id)


def refusal(shape: ToolShape, found: Sequence[ControlArg], verdict: Verdict) -> str:
    """Komunikat dla agenta. Bez wartości, żeby nie powielać obcej treści."""
    names = ", ".join(dict.fromkeys(a.path for a in found))[:300]
    if verdict.state == "rejected":
        return (
            f"Człowiek nie zgodził się na to wywołanie ({shape.title or shape.name}, argumenty: {names}). "
            "Nie ponawiaj go."
        )
    return (
        f"Wstrzymane: argumenty sterujące ({names}) mogą pochodzić z danych spoza firmy i czekają na decyzję "
        "człowieka. Nie ponawiaj i nie obchodź tego innym narzędziem. Dokończ resztę zadania i napisz w wyniku, "
        "że to wywołanie czeka na zgodę."
    )


def _block(value: str) -> str:
    """Obca wartość jako blok kodu: Markdown pytania nie może z niej zrobić odnośnika ani obrazka."""
    return f"```\n{value.replace('```', chr(39) * 3)}\n```"


async def question(s: AsyncSession, holds: Iterable[str]) -> str:
    rows = await s.scalars(
        select(TaintHold).where(TaintHold.id.in_(list(holds))).order_by(TaintHold.created_at)
    )
    parts = [
        "Dane spoza firmy mają sterować poniższym wywołaniem. Sprawdź każdą wartość. Akceptacja wyśle dokładnie te "
        "wartości, odrzucenie zatrzyma krok."
    ]
    for row in rows:
        name = f"{row.title} ({row.service_name})" if row.service_name else row.title
        parts.append(f"### {name}".replace("\n", " "))
        for a in row.arguments:
            sources = ", ".join(
                f"{x.get('kind')} {x.get('name') or ''}".strip() for x in a.get("sources") or []
            )
            parts.append(
                f"Argument `{a['argument']}`" + (f", źródło: {sources}" if sources else "")
            )
            parts.append(_block(a["value"]))
        if row.shown and row.shown != "{}":
            parts.append("Pozostałe argumenty:")
            parts.append(_block(row.shown))
    return "\n\n".join(parts)


async def decide(s: AsyncSession, holds: Iterable[str], approve: bool, user_id: str | None) -> int:
    """Zgoda (odkażenie z audytem) albo odmowa. Tylko wpisy, które jeszcze czekają (bez commitu)."""
    ids = list(holds)
    rows = list(
        await s.scalars(
            select(TaintHold).where(TaintHold.id.in_(ids), TaintHold.status == "pending")
        )
    )
    done = 0
    for row in rows:
        res = await s.execute(
            update(TaintHold)
            .where(TaintHold.id == row.id, TaintHold.status == "pending")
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
            action="immunity.released" if approve else "immunity.rejected",
            actor_type=audit.ActorType.USER if user_id else audit.ActorType.SYSTEM,
            actor_id=user_id,
            target_type="taint_hold",
            target_id=row.id,
            run_id=row.agent_run_id or row.process_run_id,
            data={
                "tool": row.tool,
                "service": row.service_name,
                "arguments": [
                    {
                        "argument": a["argument"],
                        "value": str(a["value"])[:200],
                        "sources": a["sources"],
                    }
                    for a in row.arguments[:20]
                ],
            },
        )
    return done
