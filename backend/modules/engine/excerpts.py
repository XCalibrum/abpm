# SPDX-License-Identifier: LicenseRef-ABPM
"""Doczytywanie treści, które polecenie skróciło (narzędzie ``step_read``).

Zapisujemy dokładnie to, co trafiło do polecenia przed skróceniem, z chwili jego budowy. Pętla, poprawka i gałąź
mają więc własne kopie, a agent nie dosięgnie wyniku, którego jego krok nie dostał. Ten sam tekst w jednym przebiegu
jest zapisany raz. Czytać może tylko przebieg agenta z tej samej sesji kroku (także po wznowieniu), bez delegacji.
"""

from __future__ import annotations

import hashlib
from collections.abc import Callable
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from modules import mcp_gateway
from modules.engine import protocol
from modules.engine.models import ExcerptText, StepExcerpt
from modules.runtime import AgentRun

TOOL = protocol.READ_TOOL
#: najwięcej znaków na jedno wywołanie (wynik narzędzia też kosztuje tokeny i ma limit w CLI)
PAGE = 12_000


async def save(
    s: AsyncSession, run_id: str, step_run_id: str, parts: dict[str, tuple[str, str]]
) -> None:
    """Zapisuje pełne treści skrócone w poleceniu (bez commitu)."""
    stored: set[str] = set()
    for part, (title, text) in parts.items():
        digest = hashlib.sha256(text.encode()).hexdigest()
        if digest not in stored and await s.get(ExcerptText, (run_id, digest)) is None:
            s.add(ExcerptText(run_id=run_id, digest=digest, text=text))
        stored.add(digest)
        if await s.get(StepExcerpt, (step_run_id, part)) is None:
            s.add(
                StepExcerpt(
                    step_run_id=step_run_id,
                    part=part,
                    run_id=run_id,
                    title=title[:160],
                    digest=digest,
                )
            )


async def drop(s: AsyncSession, run_id: str) -> None:
    await s.execute(delete(StepExcerpt).where(StepExcerpt.run_id == run_id))
    await s.execute(delete(ExcerptText).where(ExcerptText.run_id == run_id))


async def _found(
    s: AsyncSession, run_id: str, step_run_ids: list[str]
) -> dict[str, tuple[str, str]]:
    """Część → (tytuł, pełny tekst) dla wskazanych rekordów kroków jednego przebiegu."""
    rows = await s.execute(
        select(StepExcerpt.part, StepExcerpt.title, ExcerptText.text)
        .join(
            ExcerptText,
            (ExcerptText.run_id == StepExcerpt.run_id) & (ExcerptText.digest == StepExcerpt.digest),
        )
        .where(StepExcerpt.run_id == run_id, StepExcerpt.step_run_id.in_(step_run_ids))
    )
    return {part: (title, text) for part, title, text in rows.all()}


async def read(
    s: AsyncSession,
    run_id: str,
    step_run_ids: list[str],
    args: dict[str, Any],
    *,
    clean: Callable[[str], str] | None = None,
) -> str:
    """Porcja jednej części od ``offset``. Bez nazwy części (albo z nieznaną) lista części do czytania.
    ``clean``: to samo przekształcenie, przez które przeszła treść pokazana agentowi (przed cięciem na porcje)."""
    found = await _found(s, run_id, step_run_ids)
    if not found:
        return "Nie ma tu skróconych treści do doczytania."
    if clean is not None:
        found = {part: (title, clean(text)) for part, (title, text) in found.items()}
    part = str(args.get("part") or "")
    if part not in found:
        listing = "\n".join(
            f'- part="{key}": {title}, {len(text)} znaków' for key, (title, text) in found.items()
        )
        return f"Części do czytania:\n{listing}"
    try:
        offset = max(0, int(args.get("offset") or 0))
    except (TypeError, ValueError):
        return "offset musi być liczbą całkowitą od 0."
    title, text = found[part]
    if offset >= len(text):
        return f"Część „{part}” ma {len(text)} znaków. Podaj mniejszy offset."
    end = min(offset + PAGE, len(text))
    more = f"Następna porcja: offset={end}." if end < len(text) else "To koniec tej części."
    return (
        f"Część „{part}” ({title}), znaki od {offset} do {end} z {len(text)}. {more}\n\n"
        f"{text[offset:end]}"
    )


async def _origin(s: AsyncSession, run: AgentRun) -> AgentRun:
    """Kopia z ``fork_self`` zna polecenie rodzica, więc doczytuje to samo co on."""
    if run.forked_from and run.parent_run_id:
        return await s.get(AgentRun, run.parent_run_id) or run
    return run


async def _steps_of(s: AsyncSession, run: AgentRun) -> list[str]:
    """Rekordy kroków, których polecenia zna sesja tego przebiegu agenta. Delegacja i rozmowa: brak."""
    run = await _origin(s, run)
    if run.kind != "process" or not run.context_ref:
        return []
    rows = await s.scalars(
        select(AgentRun.conversation_id).where(
            AgentRun.kind == "process",
            AgentRun.context_ref == run.context_ref,
            AgentRun.session_id == run.session_id,
        )
    )
    return [x for x in rows if x]


async def tools_for_run(s: AsyncSession, run: AgentRun) -> list[str]:
    """``step_read`` tylko dla przebiegu, którego polecenie coś skróciło."""
    run = await _origin(s, run)
    steps = await _steps_of(s, run)
    if not steps:
        return []
    hit = await s.scalar(
        select(StepExcerpt.part)
        .where(StepExcerpt.run_id == run.context_ref, StepExcerpt.step_run_id.in_(steps))
        .limit(1)
    )
    return [TOOL] if hit else []


INPUT_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "part": {
            "type": "string",
            "description": "Nazwa części z oznaczenia „skrócone” (pusta = lista części)",
        },
        "offset": {
            "type": "integer",
            "minimum": 0,
            "description": "Od którego znaku czytać (domyślnie 0)",
        },
    },
}


def builtins(sessionmaker: async_sessionmaker[AsyncSession]) -> dict[str, mcp_gateway.BuiltinTool]:
    """``step_read`` (rejestrowane w ``app/wiring.py``)."""

    async def read_tool(grant: mcp_gateway.Grant, args: dict[str, Any]) -> str:
        async with sessionmaker() as s:
            run = await s.get(AgentRun, grant.run_id) if grant.run_id else None
            run = await _origin(s, run) if run is not None else None
            if run is None or not run.context_ref:
                return "Nie ma tu skróconych treści do doczytania."
            return await read(s, run.context_ref, await _steps_of(s, run), args)

    return {
        TOOL: mcp_gateway.BuiltinTool(
            name=TOOL,
            description=(
                "Doczytuje treść, która w Twoim poleceniu jest oznaczona jako skrócona: dane wejściowe procesu, "
                "wynik wcześniejszego kroku, poprzednią wersję wyniku albo uwagi. Jedno wywołanie zwraca najwyżej "
                f"{PAGE} znaków i podaje offset następnej porcji."
            ),
            input_schema=INPUT_SCHEMA,
            handler=read_tool,
        )
    }
