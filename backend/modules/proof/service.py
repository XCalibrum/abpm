# SPDX-License-Identifier: LicenseRef-ABPM
"""Raport z zapisanego przebiegu, liczony na żądanie. Tylko odczyt, bez tabeli i bez AI.

Funkcje nie sprawdzają uprawnień: robi to wołający (router tak samo jak podgląd przebiegu). Tabela kroków procesu jest
czytana bez importu modułu ``engine``, bo silnik ma w etapie 2 wołać sprawdzacz i powstałby cykl.
"""

from __future__ import annotations

import asyncio
import re
from collections import Counter
from collections.abc import Collection
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import column, select, table
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFound
from modules.proof.claims import INPUT, Proof, Verdict, check_claims, parse_proof
from modules.proof.evidence import Evidence, ToolOutput, gather
from modules.proof.rules import own_prompt
from modules.proof.scan import Finding, atom_key, scan
from modules.runtime import AgentRun, RunEvent

#: ile wcześniejszych uruchomień tej samej sesji (rozmowa, odpowiedź na pytanie) wchodzi do źródeł
MAX_EARLIER = 20
_CONTEXT_CHARS = 60
_READABLE = re.compile(r"(```)abpm-(table|data)(?=[ \t]*\r?\n)")
_steps = table(
    "process_step_runs",
    *(
        column(c)
        for c in (
            "run_id",
            "seq",
            "step_id",
            "title",
            "status",
            "voided",
            "agent_run_id",
            "started_at",
        )
    ),
)
_process_runs = table("process_runs", column("id"), column("parent_run_id"), column("branch_index"))


@dataclass
class Material:
    """Wszystko, co trzeba do raportu jednego uruchomienia agenta, już bez bazy."""

    result: str
    prompt: str = ""
    tools: list[ToolOutput] = field(default_factory=list)
    #: narzędzia i polecenia z wcześniejszych uruchomień tej samej sesji
    earlier_tools: list[ToolOutput] = field(default_factory=list)
    earlier_prompts: list[str] = field(default_factory=list)
    #: dni, które agent zna z zegara (dzień uruchomienia)
    days: list[str] = field(default_factory=list)


@dataclass
class Analysis:
    proof: Proof
    verdicts: list[Verdict]
    findings: list[Finding]
    partial: bool


def tool_outputs(events: list[tuple[str, dict[str, Any]]]) -> list[ToolOutput]:
    """Pary wywołanie i wynik w kolejności wywołań. Numer nadany przez bramę (``ref`` w zdarzeniu) ma pierwszeństwo,
    a gdy żaden wynik go nie ma, pierwsze wywołanie to ``t1``. Zdarzenie, z którego ``bounded_event`` zostawił sam
    rozmiar, nie ma identyfikatora, więc jego wywołanie zostaje bez wyniku (``text=None``)."""
    results: dict[str, dict[str, Any]] = {}
    for kind, data in events:
        if kind == "tool_result" and data.get("tool_use_id"):
            results[str(data["tool_use_id"])] = data
    numbered = any(data.get("ref") for data in results.values())
    out: list[ToolOutput] = []
    for kind, data in events:
        if kind != "tool_use":
            continue
        use_id = str(data.get("id") or "")
        found = results.get(use_id) if use_id else None
        text = found.get("text") if found else None
        out.append(
            ToolOutput(
                ref=str((found or {}).get("ref") or "") if numbered else f"t{len(out) + 1}",
                use_id=use_id,
                name=str(data.get("name") or ""),
                text=None if found is None else str(text or ""),
                is_error=bool(found and found.get("is_error")),
                numbered=bool(found and found.get("ref")),
            )
        )
    return out


def analyze(
    material: Material,
    suspect: frozenset[str] = frozenset(),
    suspect_unknown: frozenset[str] = frozenset(),
) -> Analysis:
    """Sprawdzenie jednego wyniku. Czysta funkcja: te same dane dają ten sam raport."""
    # numer z bramy jest wspólny dla całej sesji, więc agent może wskazać też wywołanie sprzed pytania albo poprawki,
    # a narzędzie bez numeru wskazuje nazwą
    earlier = [
        ToolOutput(t.ref if t.numbered else "earlier", "", t.name, t.text, t.is_error, t.numbered)
        for t in material.earlier_tools
    ]
    tools = [*material.tools, *earlier]
    prompts = [p for raw in (material.prompt, *material.earlier_prompts) if (p := own_prompt(raw))]
    evidence = gather([*material.tools, *earlier], [(INPUT, p) for p in prompts], material.days)
    hearsay = Evidence()
    for tool in (*material.tools, *earlier):
        if tool.by_agent:
            hearsay.add_tool(tool)
    # tabela i dane dla kroków też są wynikiem: blok traci znacznik (tej samej długości), więc skaner go czyta
    result = _READABLE.sub(lambda m: m[1] + " " * 5 + m[2], material.result)
    proof = parse_proof(result)
    verdicts = check_claims(proof.claims, tools, prompts, evidence)
    findings, partial = scan(result, evidence, verdicts, suspect, suspect_unknown, hearsay)
    return Analysis(proof, verdicts, findings, partial)


def _plain(value: Any) -> Any:
    if isinstance(value, Decimal):
        return float(value)
    return value


def _claim_dict(v: Verdict) -> dict[str, Any]:
    c = v.claim
    return {
        "id": c.id,
        "text": c.text,
        "kind": c.kind,
        "from": list(c.sources),
        "value": _plain(c.value),
        "expr": c.expr,
        "verdict": v.outcome,
        "reason": v.reason,
        "rank": v.rank,
        "approx": v.approx,
        "mock": v.mock,
    }


def _finding_dict(f: Finding, text: str) -> dict[str, Any]:
    a = f.atom
    return {
        "kind": a.kind,
        "text": a.text,
        "start": a.start,
        "end": a.end,
        "context": text[max(0, a.start - _CONTEXT_CHARS) : a.end + _CONTEXT_CHARS],
        "state": f.state,
        "source": f.source,
        "reason": f.reason,
        "approx": f.approx,
    }


def _summary(findings: list[Finding], verdicts: list[Verdict]) -> dict[str, dict[str, int]]:
    states = Counter(f.state for f in findings)
    outcomes = Counter(v.outcome for v in verdicts)
    return {
        "scan": {k: states[k] for k in ("grounded", "naked", "unknown")},
        "claims": {
            k: outcomes[k]
            for k in ("confirmed", "refuted", "unknown", "unchecked", "opinion", "invalid")
        },
    }


def _report(run: AgentRun, material: Material, result: Analysis) -> dict[str, Any]:
    return {
        "run_id": run.id,
        "status": run.status,
        "sources": [
            {
                "ref": t.ref,
                "tool": t.name,
                "error": t.is_error,
                "cut": t.cut,
                "mock": t.mock,
            }
            for t in material.tools
        ],
        "proof": {"found": result.proof.found, "error": result.proof.error},
        "claims": [_claim_dict(v) for v in result.verdicts],
        "findings": [_finding_dict(f, material.result) for f in result.findings],
        "partial": result.partial,
        "summary": _summary(result.findings, result.verdicts),
    }


async def _events(
    s: AsyncSession, run_ids: list[str]
) -> dict[str, list[tuple[str, dict[str, Any]]]]:
    rows = await s.execute(
        select(RunEvent.run_id, RunEvent.kind, RunEvent.data)
        .where(RunEvent.run_id.in_(run_ids), RunEvent.kind.in_(("tool_use", "tool_result")))
        .order_by(RunEvent.run_id, RunEvent.seq)
    )
    out: dict[str, list[tuple[str, dict[str, Any]]]] = {}
    for run_id, kind, data in rows:
        out.setdefault(run_id, []).append((kind, data if isinstance(data, dict) else {}))
    return out


def _days_around(moments: list[datetime | None]) -> list[str]:
    """Dzień w UTC i dzień w Polsce (przesunięcie najwyżej o 2 godziny do przodu)."""
    days: dict[str, None] = {}
    for moment in moments:
        if moment is not None:
            days[moment.date().isoformat()] = None
            days[(moment + timedelta(hours=2)).date().isoformat()] = None
    return list(days)


async def _material(s: AsyncSession, run: AgentRun) -> Material:
    earlier = list(
        await s.scalars(
            select(AgentRun)
            .where(
                AgentRun.session_id == run.session_id,
                AgentRun.id != run.id,
                AgentRun.created_at <= run.created_at,
                AgentRun.owner_id == run.owner_id,
            )
            .order_by(AgentRun.created_at.desc())
            .limit(MAX_EARLIER)
        )
        if run.resumed
        else []
    )
    events = await _events(s, [run.id, *(r.id for r in earlier)])
    return Material(
        result=run.result_text or "",
        prompt=run.prompt,
        tools=tool_outputs(events.get(run.id, [])),
        earlier_tools=[t for r in earlier for t in tool_outputs(events.get(r.id, []))],
        earlier_prompts=[r.prompt for r in earlier],
        days=_days_around([run.created_at, run.started_at, run.finished_at]),
    )


async def run_report(s: AsyncSession, run: AgentRun) -> dict[str, Any]:
    """Raport jednego uruchomienia agenta."""
    material = await _material(s, run)
    return _report(run, material, await asyncio.to_thread(analyze, material))


async def check_run(s: AsyncSession, run: AgentRun, process_run_ids: Collection[str]) -> Analysis:
    """Sprawdzenie wyniku kroku zaraz po odpowiedzi agenta. Dana niepotwierdzona w kroku, z którego ten krok dostał
    wynik, zostaje niepotwierdzona. ``process_run_ids``: przebieg kroku razem z nadrzędnymi i gałęziami."""
    suspect: set[str] = set()
    suspect_unknown: set[str] = set()
    rows = await s.execute(
        select(_steps.c.step_id, _steps.c.agent_run_id)
        .join(AgentRun, AgentRun.id == _steps.c.agent_run_id)
        .where(
            _steps.c.run_id.in_(process_run_ids),
            _steps.c.voided.is_(False),
            AgentRun.session_id != run.session_id,
        )
        .order_by(_steps.c.started_at, _steps.c.seq)
    )
    # polecenie niesie tylko ostatni wynik każdego kroku (także poprzednią wersję tego samego), więc wcześniejsze obroty
    # pętli nie są potrzebne
    latest = {step_id: agent_run_id for step_id, agent_run_id in rows}
    for agent_run_id in latest.values():
        before = await s.get(AgentRun, agent_run_id)
        if before is None:
            continue
        found = await asyncio.to_thread(analyze, await _material(s, before))
        _carry(found.findings, suspect, suspect_unknown)
    material = await _material(s, run)
    return await asyncio.to_thread(
        analyze, material, frozenset(suspect), frozenset(suspect_unknown)
    )


def _carry(findings: list[Finding], suspect: set[str], suspect_unknown: set[str]) -> None:
    """Dopisuje dane niepotwierdzone w tym kroku, a zdejmuje te, które krok znalazł w źródle."""
    for f in findings:
        key = atom_key(f.atom)
        if f.state == "grounded":
            suspect.discard(key)
            suspect_unknown.discard(key)
        elif f.state == "naked":
            suspect.add(key)
        elif f.reason != "too_small":
            suspect_unknown.add(key)


async def process_report(s: AsyncSession, process_run_id: str) -> dict[str, Any]:
    """Raport przebiegu procesu: kroki z agentem po kolei. Dana niepotwierdzona we wcześniejszym kroku zostaje
    niepotwierdzona w następnym, choć tam przychodzi już w danych wejściowych. Kroki unieważnione są w raporcie, ale nie
    w podsumowaniu. Gałęzie rozgałęzienia mają własne raporty (``branches``)."""
    if (
        await s.scalar(select(_process_runs.c.id).where(_process_runs.c.id == process_run_id))
        is None
    ):
        raise NotFound("przebieg procesu", process_run_id)
    rows = (
        await s.execute(
            select(_steps)
            .where(_steps.c.run_id == process_run_id, _steps.c.agent_run_id.is_not(None))
            .order_by(_steps.c.seq)
        )
    ).all()
    branches = await s.scalars(
        select(_process_runs.c.id)
        .where(_process_runs.c.parent_run_id == process_run_id)
        .order_by(_process_runs.c.branch_index)
    )
    steps: list[dict[str, Any]] = []
    all_findings: list[Finding] = []
    all_verdicts: list[Verdict] = []
    suspect: set[str] = set()
    suspect_unknown: set[str] = set()
    for row in rows:
        run = await s.get(AgentRun, row.agent_run_id)
        step = {
            "step_id": row.step_id,
            "title": row.title,
            "status": row.status,
            "voided": bool(row.voided),
        }
        if run is None:  # agent usunięty razem ze swoimi uruchomieniami
            steps.append({**step, "report": None})
            continue
        material = await _material(s, run)
        result = await asyncio.to_thread(
            analyze, material, frozenset(suspect), frozenset(suspect_unknown)
        )
        steps.append({**step, "report": _report(run, material, result)})
        if not row.voided:
            all_findings += result.findings
            all_verdicts += result.verdicts
        _carry(result.findings, suspect, suspect_unknown)
    return {
        "process_run_id": process_run_id,
        "steps": steps,
        "branches": list(branches),
        "summary": _summary(all_findings, all_verdicts),
    }


__all__ = [
    "Analysis",
    "Material",
    "analyze",
    "check_run",
    "process_report",
    "run_report",
    "tool_outputs",
]
