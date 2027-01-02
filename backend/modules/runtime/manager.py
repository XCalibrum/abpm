# SPDX-License-Identifier: LicenseRef-ABPM
"""Menedżer uruchomień agentów: przygotowanie, limit równoległości, zdarzenia na żywo, audyt, sprzątanie.

Kolejność jednego uruchomienia:
1. zapis ``AgentRun`` (queued) z przypiętą wersją agenta;
2. miejsce w puli (``runtime.max_parallel_runs`` z Ustawień) → running;
3. przepustka MCP z narzędziami agenta (A08) + konfiguracja MCP w pliku POZA katalogiem roboczym;
4. Claude CLI (port ``AgentRuntime``); zdarzenia → baza (bez delt) + subskrybenci SSE; każde
   wywołanie narzędzia → audyt ``run.tool_call``;
5. zawsze: unieważnienie przepustki, usunięcie pliku konfiguracji, wynik, audyt ``agent.run``,
   haki po uruchomieniu (A17 — artefakty).
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import time
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Literal

from sqlalchemy import column, func, select, table, text, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core import launcher, local_dirs, world
from app.core.config import Settings
from app.core.crypto import shell_hook_key
from app.core.db import utcnow
from app.core.errors import Conflict, DomainError, NotFound
from app.core.nodes import NODE_ID, RENEW_SECONDS, lease_until
from app.core.redaction import redact, redact_message
from app.core.taint import Mark
from modules import agents, audit, mcp_gateway, settings
from modules.runtime import agent_home, delegation, limits, outside, provenance, usage
from modules.runtime.catalog import ModelCatalog
from modules.runtime.cli import (
    AgentRuntime,
    ClaudeCliRuntime,
    RunOutcome,
    RunSpec,
    remove_files,
    write_mcp_config,
    write_private,
)
from modules.runtime.copilot_cli import NAME as COPILOT_RUNTIME
from modules.runtime.copilot_cli import CopilotCliRuntime
from modules.runtime.cursor_cli import NAME as CURSOR_RUNTIME
from modules.runtime.cursor_cli import CursorCliRuntime
from modules.runtime.live import LiveHub
from modules.runtime.models import ACTIVE, AgentRun, AiCall, RunEvent
from modules.runtime.openai_compat import NAME as OPENAI_RUNTIME
from modules.runtime.openai_compat import OpenAiRuntime
from modules.runtime.openhands import OpenHandsRuntime
from modules.runtime.stream import RuntimeEvent
from modules.services import ServiceGateway

log = logging.getLogger("abpm.runtime")
ABPM_SERVER = "abpm"
DETECT_TTL = 60.0
#: przepustka MCP przebiegu wygasa po limicie czasu przebiegu z tym zapasem
GRANT_MARGIN_MINUTES = 10
#: pliki przebiegu w ``run-secrets`` (konfiguracja MCP, prompt systemowy)
SECRET_SUFFIXES = (".json", ".prompt.md")
FINAL = "status"
#: zapisane zdarzenie przebiegu (wynik narzędzia, treść) najwyżej tyle bajtów JSON, dłuższe napisy są ucinane
EVENT_MAX = 64 * 1024
EVENT_TEXT_MAX = 8000

BARRIER_RUNTIME = (
    "Przebieg pracuje na danych spoza firmy, a w trybie blokady XBPM umie odebrać narzędzia tylko Claude CLI i API "
    "zgodnemu z OpenAI. Zmień wykonawcę agenta."
)
STATUS_MESSAGES = {
    "cancelled": "Przerwano na prośbę użytkownika.",
    "timeout": "Przekroczono limit czasu uruchomienia ({minutes} min). Zwiększ limit w Ustawieniach albo podziel zadanie.",
    "failed": "Agent nie zakończył pracy. Sprawdź stan wykonawcy (Claude CLI albo API OpenAI) w Ustawieniach i spróbuj ponownie.",
    "restart": "Przerwane — serwer XBPM został ponownie uruchomiony.",
}


ASSIST_SYSTEM = (
    "Poprawiasz tekst pola formularza według polecenia użytkownika. Zwróć wyłącznie nowy, pełny tekst pola, "
    "bez wstępu, komentarzy i bez bloku kodu. Pisz po polsku, chyba że polecenie mówi inaczej. "
)
ASSIST_MARKDOWN = "Zachowaj format Markdown edytora: nagłówki #, listy -, pogrubienie **, kod w `."
ASSIST_PLAIN = "Zwróć czysty tekst bez formatowania Markdown."


AGENT_IN_WORLD = "Krok agenta nie działa w bliźniaku: nie da się dowieść, że wykonawca AI nie ma wyjścia na zewnątrz."
#: bez importu silnika: jedna kolumna z tabeli przebiegów procesów
_process_runs = table("process_runs", column("id"), column("world_id"))


async def _refuse_world_run(s: AsyncSession, process_run_id: str) -> None:
    here = await s.scalar(
        select(_process_runs.c.world_id).where(_process_runs.c.id == process_run_id)
    )
    if here is not None:
        raise world.WorldClosed(world.CLOSED, AGENT_IN_WORLD)


def _strip_fence(text: str) -> str:
    """Odpowiedź modelu bez otaczającego bloku kodu (```markdown ... ```)."""
    body = text.strip()
    if body.startswith("```") and body.endswith("```"):
        lines = body.split("\n")
        body = "\n".join(lines[1:-1]).strip()
    return body


@dataclass(frozen=True)
class RunContext:
    """Dane dla haków po uruchomieniu (np. artefakty A17)."""

    run_id: str
    workdir: Path
    started_at: datetime
    status: str
    result_text: str
    owner_id: str
    #: kopia z ``fork_self``: pliki w katalogu są też rodzica, a rozmowa jest jego, więc haki ich nie dublują
    fork: bool = False


PostRunHook = Callable[[RunContext], Awaitable[None]]
#: wbudowane narzędzia MCP XBPM dla agenta (np. pamięć — A12), wpinane w ``app/wiring.py``
BuiltinProvider = Callable[[agents.ResolvedAgentSpec], list[str]]
#: dodatkowy fragment promptu systemowego przebiegu (spec, id przebiegu); pusty tekst = brak
PromptProvider = Callable[[AsyncSession, agents.ResolvedAgentSpec, str], Awaitable[str]]
RunToolProvider = Callable[[AsyncSession, AgentRun], Awaitable[list[str]]]
ScopeProvider = Callable[[AsyncSession, AgentRun], Awaitable[agents.ToolScope | None]]


@dataclass(frozen=True)
class Restriction:
    """Uruchomienie tylko do odczytu (np. agent punktu kontrolnego): bez zapisu plików, powłoki, serwerów MCP i
    narzędzi usług, które coś zmieniają. ``model``: inny model niż u agenta (pusty = model agenta)."""

    model: str = ""


RestrictionProvider = Callable[[AsyncSession, AgentRun], Awaitable["Restriction | None"]]
#: narzędzia XBPM i wbudowane, które zostają uruchomieniu tylko do odczytu
READ_ONLY_BUILTINS = frozenset({"Read", "Glob", "Grep"})
READ_ONLY_XBPM = frozenset({"step_read", "memory_search", "element_read"})
MEMORY_HINT = (
    "\n\n# Pamięć\nMasz pamięć z poprzednich zadań. Zanim zaczniesz, wywołaj `memory_search` z najważniejszymi "
    "słowami zadania; ważne wnioski i rozwiązania problemów zapisuj przez `memory_save`."
)


class RunHub:
    """Rozgłaszanie zdarzeń uruchomienia do subskrybentów (SSE) w procesie API."""

    def __init__(self) -> None:
        self._subs: dict[str, set[asyncio.Queue[dict[str, Any] | None]]] = {}

    def subscribe(self, run_id: str) -> asyncio.Queue[dict[str, Any] | None]:
        q: asyncio.Queue[dict[str, Any] | None] = asyncio.Queue()
        self._subs.setdefault(run_id, set()).add(q)
        return q

    def unsubscribe(self, run_id: str, q: asyncio.Queue[dict[str, Any] | None]) -> None:
        subs = self._subs.get(run_id)
        if subs is not None:
            subs.discard(q)
            if not subs:
                self._subs.pop(run_id, None)

    def publish(self, run_id: str, item: dict[str, Any] | None) -> None:
        for q in list(self._subs.get(run_id, ())):
            q.put_nowait(item)


def server_key(name: str) -> str:
    """Nazwa serwera MCP w konfiguracji CLI (``mcp__<klucz>__<narzędzie>``)."""
    key = mcp_gateway.slug(name, 30)
    return key if key != ABPM_SERVER else f"{key}_ext"


def to_dict(run: AgentRun) -> dict[str, Any]:
    def iso(ts: datetime | None) -> str | None:
        return ts.isoformat() if ts else None

    return {
        "id": run.id,
        "agent_id": run.agent_id,
        "agent_version": run.agent_version,
        "conversation_id": run.conversation_id,
        "parent_run_id": run.parent_run_id,
        "depth": run.depth,
        "delegation_task": run.delegation_task,
        "status": run.status,
        "prompt": run.prompt,
        "result_text": run.result_text,
        "error": run.error,
        "model": run.model,
        "runtime": run.runtime,
        "runtime_version": run.runtime_version,
        "cost_usd": run.cost_usd,
        "num_turns": run.num_turns,
        "duration_ms": (
            int((run.finished_at - run.started_at).total_seconds() * 1000)
            if run.started_at and run.finished_at
            else None
        ),
        "created_at": iso(run.created_at),
        "started_at": iso(run.started_at),
        "finished_at": iso(run.finished_at),
    }


def _cut(value: Any, size: int) -> Any:
    if isinstance(value, str) and len(value) > size:
        return value[:size] + f"\n[ucięto {len(value) - size} znaków]"
    if isinstance(value, dict):
        return {k: _cut(v, size) for k, v in value.items()}
    if isinstance(value, list):
        return [_cut(v, size) for v in value]
    return value


def bounded_event(data: dict[str, Any]) -> dict[str, Any]:
    """Dane zdarzenia do zapisu w bazie bez wielomegabajtowych wyników narzędzi: najpierw ucina długie napisy,
    a gdy to nie wystarcza, zostawia tylko informację o rozmiarze."""
    size = len(json.dumps(data, default=str, ensure_ascii=False))
    if size <= EVENT_MAX:
        return data
    cut: dict[str, Any] = _cut(data, EVENT_TEXT_MAX)
    if len(json.dumps(cut, default=str, ensure_ascii=False)) <= EVENT_MAX:
        return cut
    return {"truncated": True, "size": size}


#: prace AI z własnym ustawieniem (wykonawca, model, wysiłek), a bez niego jak „Asystent AI”
_OWN_AI = {
    "process": (settings.PROCESS_RUNTIME, settings.PROCESS_MODEL, settings.PROCESS_EFFORT),
    "style": (settings.STYLE_RUNTIME, settings.STYLE_MODEL, settings.STYLE_EFFORT),
    "page": (
        settings.PAGE_HELPER_RUNTIME,
        settings.PAGE_HELPER_MODEL,
        settings.PAGE_HELPER_EFFORT,
    ),
}


class RunManager:
    def __init__(
        self,
        sessionmaker: async_sessionmaker[AsyncSession],
        settings_: Settings,
        services: ServiceGateway,
        runtime: AgentRuntime | None = None,
    ) -> None:
        self.sessionmaker = sessionmaker
        self.settings = settings_
        self.services = services
        self.catalog = ModelCatalog(services)
        #: ``None`` = Claude CLI wskazane w Ustawieniach (wykrywane przy uruchomieniu)
        self.runtime = runtime
        self.hub = RunHub()
        #: globalny strumień metadanych dla Zatoki (``/api/live``)
        self.live = LiveHub(sessionmaker)
        self.post_run: list[PostRunHook] = []
        self.builtin_providers: list[BuiltinProvider] = []
        self.prompt_providers: list[PromptProvider] = []
        #: zawężenie narzędzi zależne od uruchomienia (zakres kroku procesu)
        self.scope_providers: list[ScopeProvider] = []
        #: narzędzia zależne od uruchomienia, nie od agenta (np. asystent zadania manualnego)
        self.run_tool_providers: list[RunToolProvider] = []
        #: uruchomienia tylko do odczytu (punkt kontrolny procesu)
        self.restriction_providers: list[RestrictionProvider] = []
        self._cancel: dict[str, asyncio.Event] = {}
        self._tasks: dict[str, asyncio.Task[None]] = {}
        self._extra: dict[str, list[str]] = {}
        #: klucze zewnętrznych serwerów MCP przebiegu (etykiety pochodzenia: ich odpowiedzi są obce)
        self._external: dict[str, frozenset[str]] = {}
        self._seq: dict[str, int] = {}
        #: żywe przebiegi delegowane przez rodzica (przerwanie rodzica przerywa dzieci)
        self._children: dict[str, set[str]] = {}
        #: dzieci omijają kolejkę: rodzic trzyma slot i czeka na dziecko (inaczej zakleszczenie)
        self._bypass: set[str] = set()
        self._slots = asyncio.Condition()
        self._running = 0
        self._detected: dict[str, tuple[float, settings.CliStatus]] = {}

    @property
    def data_dir(self) -> Path:
        """Zawsze ścieżka bezwzględna — CLI startuje w katalogu roboczym uruchomienia."""
        return Path(self.settings.data_dir).resolve()

    @property
    def runs_dir(self) -> Path:
        return self.data_dir / "runs"

    @property
    def secrets_dir(self) -> Path:
        return self.data_dir / "run-secrets"

    # ---------------------------------------------------------------- API publiczne

    async def start(
        self,
        *,
        agent_id: str,
        prompt: str,
        owner_id: str,
        conversation_id: str | None = None,
        workdir_key: str | None = None,
        session_id: str | None = None,
        resume: bool = False,
        extra_builtin_tools: list[str] | None = None,
        parent_run_id: str | None = None,
        delegation_task: str | None = None,
        kind: str = "agent",
        context_ref: str | None = None,
        source: str | None = None,
        taint: Mark | None = None,
        fork: bool = False,
        depth: int = 0,
    ) -> AgentRun:
        """``depth``: ile uruchomień stoi nad przebiegiem bez rodzica (działanie zlecone przez agenta z dodatku).
        ``taint``: pochodzenie danych w poleceniu (brak = napisał je człowiek z firmy).
        ``fork``: kopia przebiegu ``parent_run_id`` z jego rozmową, wersją agenta i katalogiem roboczym."""
        world.forbid("runtime.agent", AGENT_IN_WORLD)
        if not prompt.strip():
            raise DomainError("runs.empty_prompt", "Napisz, co agent ma zrobić.", status_code=422)
        async with self.sessionmaker() as s:
            if (
                kind == "process" and context_ref
            ):  # wołający zgubił kontekst świata: rozstrzyga baza
                await _refuse_world_run(s, context_ref)
            agent = await agents.get(s, agent_id)
            parent: AgentRun | None = None
            if parent_run_id:
                parent = await self.get(s, parent_run_id)
                depth = parent.depth + 1
            else:  # delegacja dziedziczy zgodę rodzica, nowy przebieg musi się mieścić w limitach tokenów
                await limits.ensure_within(
                    s,
                    owner_id=owner_id,
                    kind=kind,
                    runtime=str(agent.spec.get("runtime") or "claude-cli"),
                )
            version, forked_from = agent.version, None
            if fork:
                assert parent is not None
                # CLI szuka sesji rodzica w katalogu, w którym powstała, a ta sama wersja daje ten sam początek
                version, forked_from = parent.agent_version, parent.session_id
                workdir_key, session_id, resume = parent.workdir, None, False
                extra_builtin_tools = list(self._extra.get(parent.id, []))
            mark = await provenance.at_start(
                s,
                taint,
                parent=parent,
                conversation_id=conversation_id,
                session_id=session_id if resume else None,
            )
            run = AgentRun(
                agent_id=agent.id,
                agent_version=version,
                forked_from=forked_from,
                conversation_id=conversation_id,
                prompt=prompt,
                session_id=session_id or str(uuid.uuid4()),
                resumed=resume,
                owner_id=owner_id,
                workdir="",
                parent_run_id=parent_run_id,
                depth=depth,
                delegation_task=delegation_task,
                kind="delegation" if parent_run_id else kind,
                context_ref=context_ref,
                owner_node=NODE_ID,
                lease_until=lease_until(),
                **provenance.values(mark),
            )
            s.add(run)
            await s.flush()
            run.workdir = workdir_key or run.id
            if source is None and kind == "chat" and not parent_run_id:
                source = await self._chat_source(s, agent.id, agent.version)
            await usage.start_run(s, run, source)
            await s.commit()
            avatar = dict(agent.spec.get("avatar") or {})
        self._live(
            self.live.track,
            run.id,
            agent_id=agent.id,
            agent_name=agent.name,
            avatar=avatar,
            owner_id=owner_id,
            parent_run_id=parent_run_id,
            conversation_id=conversation_id,
        )
        self._cancel[run.id] = asyncio.Event()
        if parent_run_id:
            self._bypass.add(run.id)
            self._children.setdefault(parent_run_id, set()).add(run.id)
        # np. Read dla załączników rozmowy — tylko w obrębie katalogu roboczego (--restricted)
        self._extra[run.id] = list(extra_builtin_tools or [])
        self._tasks[run.id] = asyncio.create_task(self._execute(run.id))
        return run

    async def complete(
        self,
        prompt: str,
        system: str = "",
        timeout: float = 90.0,
        purpose: Literal["assist", "process", "style", "page"] = "assist",
        *,
        kind: str = "process_ai",
        owner_id: str | None = None,
        context_ref: str | None = None,
        choice: tuple[str, str | None] | None = None,
        effort: str | None = None,
        problems: list[str] | None = None,
    ) -> str:
        """Jednorazowe krótkie zapytanie do AI (bez narzędzi). Zostawia wiersz w dzienniku (``ai_calls``).
        Pusty tekst przy porażce. Po przekroczeniu limitu tokenów zgłasza ``limits.LimitExceeded`` i nie pyta modelu,
        żeby wołający pokazał powód zamiast pracować na pustej odpowiedzi. Bez ``owner_id`` obowiązuje limit systemowy.
        ``process``: praca poola systemowego w przebiegu, wykonawca i model z ustawienia „AI poola systemowego”,
        a gdy wykonawca jest pusty, z „Asystenta AI”. ``problems`` zbiera powód porażki dla człowieka. ``style``: agent od stylów stron, tak samo z zapasem na Asystenta."""
        world.forbid("runtime.complete", "Bliźniak nie pyta modelu AI.")
        started = time.monotonic()
        runtime, model = "", None
        status = "failed"
        try:
            async with self.sessionmaker() as s:
                runtime, model = choice or await self.assist_choice(s, purpose)
                if choice and not model:
                    model = await self._default_model(s, runtime)
                await limits.ensure_within(s, owner_id=owner_id, kind=kind, runtime=runtime)
                effort = effort or await self.assist_effort(s, purpose)
                context_size = await self._context_size(s, runtime)
                runner = await self._assist_runner(s, runtime)
            session = str(uuid.uuid4())
            spec = RunSpec(
                prompt=prompt,
                workdir=self.runs_dir / "_complete" / session,
                session_id=session,
                system_prompt=system,
                model=model,
                effort=effort,
                context_size=context_size,
                timeout_seconds=timeout,
            )

            async def ignore(_: RuntimeEvent) -> None:
                return None

            outcome = await runner.run(spec, ignore, asyncio.Event())
        except limits.LimitExceeded:
            raise
        except Exception:
            log.warning("Jednorazowe zapytanie do AI nie powiodło się", exc_info=True)
            await self._record_call(
                kind, owner_id, context_ref, status, runtime, model, started, None
            )
            return ""
        text = ""
        if outcome.status == "succeeded" and outcome.result:
            text = str(outcome.result.get("result") or "").strip()
        elif problems is not None and outcome.result and outcome.result.get("result"):
            problems.append(redact_message(str(outcome.result["result"]), limit=300))
        status = (
            "succeeded" if text else ("cancelled" if outcome.status == "cancelled" else "failed")
        )
        await self._record_call(
            kind, owner_id, context_ref, status, runtime, model, started, outcome.result
        )
        return text

    async def ensure_can_ask(
        self,
        *,
        kind: str,
        owner_id: str | None,
        purpose: Literal["assist", "process", "style", "page"] = "assist",
    ) -> None:
        """Czy krótkie zapytanie zmieści się w limitach tokenów. Dla zleceń w tle: odmowa trafia od razu do człowieka."""
        async with self.sessionmaker() as s:
            runtime, _ = await self.assist_choice(s, purpose)
            await limits.ensure_within(s, owner_id=owner_id, kind=kind, runtime=runtime)

    async def _record_call(
        self,
        kind: str,
        owner_id: str | None,
        context_ref: str | None,
        status: str,
        runtime: str,
        model: str | None,
        started: float,
        result: dict[str, Any] | None,
    ) -> None:
        """Ślad krótkiego wywołania AI do dziennika i statystyk zużycia. Błąd zapisu nie psuje pracy, tylko trafia
        do logu."""
        took = int((time.monotonic() - started) * 1000)
        try:
            async with self.sessionmaker() as s:
                await usage.record_call(
                    s,
                    kind=kind,
                    owner_id=owner_id,
                    context_ref=context_ref,
                    status=status,
                    runtime=runtime or None,
                    model=model,
                    duration_ms=took,
                    result=result,
                    now=utcnow(),
                )
                s.add(
                    AiCall(
                        kind=kind,
                        owner_id=owner_id,
                        context_ref=context_ref,
                        status=status,
                        runtime=runtime or None,
                        model=model,
                        duration_ms=took,
                    )
                )
                await s.commit()
        except Exception:
            log.warning("Nie zapisano wywołania AI w dzienniku", exc_info=True)

    @staticmethod
    async def _chat_source(s: AsyncSession, agent_id: str, version: int) -> str:
        """Rozmowa z agentem, który ma zakres budowania w XBPM, to praca Budowniczego."""
        try:
            spec = await agents.resolve(s, await agents.get_version(s, agent_id, version))
        except DomainError:
            return "chat"
        return "builder" if spec.builder else "chat"

    @staticmethod
    async def assist_choice(
        s: AsyncSession, purpose: Literal["assist", "process", "style", "page"] = "assist"
    ) -> tuple[str, str | None]:
        """Wykonawca i model krótkich zapytań do AI według Ustawień. Pusty model = domyślny model wykonawcy."""
        runtime, model = "", ""
        if own := _OWN_AI.get(purpose):
            runtime = str(await settings.get_value(s, own[0]))
            model = str(await settings.get_value(s, own[1])).strip()
        if not runtime:
            runtime = str(await settings.get_value(s, settings.ASSIST_RUNTIME))
            model = str(await settings.get_value(s, settings.ASSIST_MODEL)).strip()
        if runtime != "claude-cli" and model in settings.MODELS:
            model = ""  # alias Claude zostawiony po zmianie wykonawcy: bierzemy domyślny model wykonawcy
        return runtime, model or await RunManager._default_model(s, runtime)

    @staticmethod
    async def _default_model(s: AsyncSession, runtime: str) -> str | None:
        key = {
            OPENAI_RUNTIME: settings.OPENAI_DEFAULT_MODEL,
            COPILOT_RUNTIME: settings.COPILOT_DEFAULT_MODEL,
            CURSOR_RUNTIME: settings.CURSOR_DEFAULT_MODEL,
        }.get(runtime, settings.DEFAULT_MODEL)
        return str(await settings.get_value(s, key)).strip() or None

    @staticmethod
    async def assist_effort(
        s: AsyncSession, purpose: Literal["assist", "process", "style", "page"]
    ) -> str | None:
        """Wysiłek krótkich zapytań według Ustawień. Poola systemowego bez własnego wykonawcy dziedziczy po Asystencie."""
        effort = ""
        own = _OWN_AI.get(purpose)
        if own and str(await settings.get_value(s, own[0])):
            effort = str(await settings.get_value(s, own[2]))
        else:
            effort = str(await settings.get_value(s, settings.ASSIST_EFFORT))
        return effort or None

    @staticmethod
    async def _context_size(s: AsyncSession, runtime: str) -> int | None:
        """Jeden rozmiar dla wszystkich zapytań: inny w jednym miejscu przeładowałby model na serwerze."""
        if runtime != OPENAI_RUNTIME:
            return None
        return int(await settings.get_value(s, settings.OPENAI_CONTEXT_SIZE)) or None

    async def _assist_runner(self, s: AsyncSession, runtime: str) -> AgentRuntime:
        if runtime == OPENAI_RUNTIME:
            # krótkie zapytanie bez narzędzi: lekka pętla API zamiast OpenHands
            return await self._api_runtime(s)
        return (await self._runtime(s, runtime))[0]

    async def complete_tracked(
        self,
        prompt: str,
        owner_id: str | None,
        name: str,
        *,
        system: str = "",
        kind: str = "repair",
        timeout: float = 120.0,
        purpose: Literal["assist", "process"] = "process",
    ) -> str:
        """``complete`` widoczne na zatoce jako krótka praca o podanej nazwie (np. „Asystent napraw”)."""
        run_id = f"assist-{uuid.uuid4()}"
        # bez właściciela (praca systemowa) wpis na żywo widzą administratorzy
        self.live.track_ephemeral(run_id, owner_id or "", name)
        self.live.started(run_id, None, None)
        start = time.monotonic()
        result = ""
        try:
            result = await self.complete(
                prompt, system, timeout=timeout, purpose=purpose, kind=kind, owner_id=owner_id
            )
        finally:
            self.live.finished(
                run_id,
                "succeeded" if result else "failed",
                int((time.monotonic() - start) * 1000),
                None,
            )
        return result

    async def assist_text(
        self,
        instruction: str,
        text: str,
        fmt: str,
        owner_id: str,
        context: str = "",
        system: str = "",
    ) -> str:
        """Asystent pola tekstowego: poprawia tekst według polecenia (domyślny model z Ustawień). Widoczny na zatoce
        jako krótki przebieg agenta „Asystent tekstu”. Odpowiedź w formacie pola: Markdown edytora albo czysty tekst.
        ``system`` zastępuje zwykłe zasady (np. pisanie zapytań)."""
        run_id = f"assist-{uuid.uuid4()}"
        self.live.track_ephemeral(run_id, owner_id)
        self.live.started(run_id, None, None)
        start = time.monotonic()
        system = system or ASSIST_SYSTEM + (ASSIST_MARKDOWN if fmt == "markdown" else ASSIST_PLAIN)
        background = ""
        if context.strip():
            background = f"Kontekst (tylko do wykorzystania, nie przepisuj go):\n<<<\n{context.strip()}\n>>>\n\n"
        prompt = f"{background}Polecenie:\n{instruction.strip()}\n\nObecny tekst:\n<<<\n{text}\n>>>"
        cleaned = ""
        problems: list[str] = []
        try:
            result = await self.complete(
                prompt,
                system=system,
                timeout=120.0,
                kind="text_assist",
                owner_id=owner_id,
                problems=problems,
            )
            cleaned = _strip_fence(result)
        finally:
            self.live.finished(
                run_id,
                "succeeded" if cleaned else "failed",
                int((time.monotonic() - start) * 1000),
                None,
            )
        if not cleaned:
            raise DomainError(
                "runs.assist_failed",
                f"AI nie odpowiedziała. {problems[0]}"
                if problems
                else "AI nie zwróciła tekstu. Spróbuj ponownie albo zmień polecenie.",
                status_code=422,
            )
        return cleaned

    async def cancel(self, run_id: str) -> None:
        event = self._cancel.get(run_id)
        if event is None:
            # przebieg może prowadzić inny węzeł: zostawiamy mu prośbę w bazie (odczyta ją przy odnawianiu dzierżawy)
            async with self.sessionmaker() as s:
                res = await s.execute(
                    update(AgentRun)
                    .where(AgentRun.id == run_id, AgentRun.status.in_(ACTIVE))
                    .values(cancel_requested=True)
                )
                await s.commit()
            if not res.rowcount:  # type: ignore[attr-defined]
                raise Conflict("runs.not_active", "To uruchomienie już się zakończyło.")
            return
        event.set()
        for child in list(self._children.get(run_id, ())):
            with contextlib.suppress(Conflict):
                await self.cancel(child)

    async def stopping(self, run_id: str) -> bool:
        """Czy przebieg się kończy (przerwany albo zakończony): nie wolno już startować mu kopii."""
        event = self._cancel.get(run_id)
        if event is not None and event.is_set():
            return True
        async with self.sessionmaker() as s:
            run = await self.get(s, run_id)
            return run.status not in ACTIVE or bool(run.cancel_requested)

    async def wait(self, run_id: str) -> None:
        """Testy i wołający synchroniczni: poczekaj na koniec uruchomienia."""
        task = self._tasks.get(run_id)
        if task is not None:
            await task

    async def recover(self) -> int:
        """Uruchomienia w toku, których dzierżawa wygasła (węzeł zginął albo został zrestartowany), nie mają już
        procesu, więc są przerwane. Ich przepustki MCP tracą ważność, a pliki z sekretami (konfiguracja MCP,
        prompt) znikają z dysku. Przebiegi prowadzone przez żywe węzły mają ważną dzierżawę i zostają."""
        now = utcnow()
        async with self.sessionmaker() as s:
            ids = list(
                await s.scalars(
                    select(AgentRun.id).where(
                        AgentRun.status.in_(ACTIVE),
                        (AgentRun.lease_until.is_(None)) | (AgentRun.lease_until < now),
                    )
                )
            )
            if not ids:
                return 0
            res = await s.execute(
                update(AgentRun)
                .where(
                    AgentRun.id.in_(ids),
                    AgentRun.status.in_(ACTIVE),
                    (AgentRun.lease_until.is_(None)) | (AgentRun.lease_until < now),
                )
                .values(status="failed", error=STATUS_MESSAGES["restart"], finished_at=now)
            )
            if not res.rowcount:  # type: ignore[attr-defined]
                return 0
            for run_id in ids:
                await mcp_gateway.revoke_run(s, run_id)
            await usage.mark_failed(s, ids, "failed", now)
            await s.commit()
        files = [self.secrets_dir / f"{i}{suffix}" for i in ids for suffix in SECRET_SUFFIXES]
        await asyncio.to_thread(remove_files, files)
        return len(ids)

    async def recover_loop(self) -> None:
        """Tylko lider pracy w tle: co chwilę kończy przebiegi węzłów, które zginęły w trakcie (ADR-005).
        Samo ``recover`` przy objęciu pracy w tle nie wystarcza, gdy zginie węzeł niebędący liderem."""
        while True:
            await asyncio.sleep(RENEW_SECONDS)
            try:
                n = await self.recover()
                if n:
                    log.warning(
                        "Zakończono %d porzuconych uruchomień agentów (wygasła dzierżawa)", n
                    )
            except Exception:
                log.exception("Przejęcie porzuconych uruchomień agentów zawiodło")

    async def renew_leases(self) -> None:
        """Odnawia dzierżawy przebiegów prowadzonych tutaj i wykonuje prośby o przerwanie złożone na innych węzłach."""
        mine = [i for i, task in self._tasks.items() if not task.done()]
        if not mine:
            return
        async with self.sessionmaker() as s:
            await s.execute(
                update(AgentRun)
                .where(AgentRun.id.in_(mine), AgentRun.status.in_(ACTIVE))
                .values(owner_node=NODE_ID, lease_until=lease_until())
            )
            asked = list(
                await s.scalars(
                    select(AgentRun.id).where(
                        AgentRun.id.in_(mine), AgentRun.cancel_requested.is_(True)
                    )
                )
            )
            await s.commit()
        for run_id in asked:
            event = self._cancel.get(run_id)
            if event is not None:
                event.set()

    async def lease_loop(self) -> None:
        """Działa na każdym węźle (nie tylko liderze): bez odnowień przebieg uznany byłby za porzucony."""
        while True:
            await asyncio.sleep(RENEW_SECONDS)
            try:
                await self.renew_leases()
            except Exception:
                log.exception("Odnowienie dzierżaw przebiegów zawiodło")

    async def get(self, s: AsyncSession, run_id: str) -> AgentRun:
        run = await s.get(AgentRun, run_id)
        if run is None:
            raise NotFound("uruchomienie", run_id)
        return run

    async def events(
        self, s: AsyncSession, run_id: str, after: int = 0, limit: int | None = None
    ) -> list[RunEvent]:
        stmt = (
            select(RunEvent)
            .where(RunEvent.run_id == run_id, RunEvent.seq > after)
            .order_by(RunEvent.seq)
        )
        rows = await s.scalars(stmt.limit(limit) if limit else stmt)
        return list(rows)

    async def stream(self, run_id: str) -> AsyncIterator[dict[str, Any]]:
        """Zapisane zdarzenia, potem na żywo (z deltami tekstu), na końcu ``status``."""
        q = self.hub.subscribe(run_id)
        try:
            async with self.sessionmaker() as s:
                run = await self.get(s, run_id)
                past = await self.events(s, run_id)
                finished = run.status not in ACTIVE
                final = {"kind": FINAL, "data": {"status": run.status, "error": run.error}}
            last = 0
            for e in past:
                last = e.seq
                yield {"seq": e.seq, "kind": e.kind, "data": e.data}
            if finished:
                yield final
                return
            while True:
                remote = (
                    run_id not in self._tasks
                )  # przebieg prowadzi inny węzeł: zdarzeń nie ma w RunHub
                try:
                    item = await asyncio.wait_for(q.get(), timeout=1 if remote else 15)
                except TimeoutError:
                    if not remote:
                        yield {"kind": "ping"}
                        continue
                    async with self.sessionmaker() as s:
                        run = await self.get(s, run_id)
                        fresh = await self.events(s, run_id, after=last)
                        done = run.status not in ACTIVE
                        final = {"kind": FINAL, "data": {"status": run.status, "error": run.error}}
                    for e in fresh:
                        last = e.seq
                        yield {"seq": e.seq, "kind": e.kind, "data": e.data}
                    if done:
                        yield final
                        return
                    continue
                if item is None:
                    return
                seq = item.get("seq")
                if isinstance(seq, int) and seq <= last:
                    continue
                yield item
                if item.get("kind") == FINAL:
                    return
        finally:
            self.hub.unsubscribe(run_id, q)

    # ---------------------------------------------------------------- wykonanie

    @contextlib.asynccontextmanager
    async def _slot(self, run_id: str) -> AsyncIterator[None]:
        async with self.sessionmaker() as s:
            limit = int(await settings.get_value(s, settings.MAX_PARALLEL_RUNS))
        async with self._slots:
            await self._slots.wait_for(lambda: self._running < limit)
            self._running += 1
        try:
            await self._reserve_global(run_id, limit)
            yield
        finally:
            async with self._slots:
                self._running -= 1
                self._slots.notify_all()

    async def _reserve_global(self, run_id: str, limit: int) -> None:
        """Limit równoległości dla całego klastra: liczą się przebiegi główne ze statusem „running” i ważną
        dzierżawą na wszystkich węzłach. Zajęcie miejsca (status „running”) jest atomowe dzięki blokadzie
        doradczej PostgreSQL, więc dwa węzły nie wezmą ostatniego miejsca naraz."""
        while True:
            async with self.sessionmaker() as s:
                if s.get_bind().dialect.name == "postgresql":
                    await s.execute(text("SELECT pg_advisory_xact_lock(7301)"))
                now = utcnow()
                busy = int(
                    await s.scalar(
                        select(func.count())
                        .select_from(AgentRun)
                        .where(
                            AgentRun.status == "running",
                            AgentRun.parent_run_id.is_(None),
                            AgentRun.lease_until > now,
                            AgentRun.id != run_id,
                        )
                    )
                    or 0
                )
                if busy < limit:
                    await s.execute(
                        update(AgentRun)
                        .where(AgentRun.id == run_id, AgentRun.status == "queued")
                        .values(status="running", owner_node=NODE_ID, lease_until=lease_until(now))
                    )
                    await s.commit()
                    return
            await asyncio.sleep(2)

    async def _openai_endpoint(self, s: AsyncSession) -> tuple[str, dict[str, str]]:
        base_url = str(await settings.get_value(s, settings.OPENAI_BASE_URL)).strip()
        if not base_url:
            raise DomainError(
                "runs.openai_not_configured",
                "Agent używa API zgodnego z OpenAI, ale nie podano adresu API. Uzupełnij go w Ustawieniach.",
            )
        credential_id = str(await settings.get_value(s, settings.OPENAI_CREDENTIAL)).strip()
        headers = await self.services.credential_headers(credential_id) if credential_id else {}
        return base_url, headers

    async def embedding_model(self) -> str:
        """Bieżący model osadzeń z Ustawień, pusty bez modelu albo bez adresu serwera."""
        async with self.sessionmaker() as s:
            model = str(await settings.get_value(s, settings.EMBEDDING_MODEL)).strip()
            if not model or not str(await settings.get_value(s, settings.OPENAI_BASE_URL)).strip():
                return ""
        return model

    async def embed(self, texts: list[str]) -> tuple[list[list[float]] | None, str]:
        """Osadzenia z ``/embeddings`` serwera API zgodnego z OpenAI (model z Ustawień, D5). Brak modelu albo
        adresu: ``(None, "")``. Błąd serwera: wyjątek (indeks zostaje przy tekście i ponowi później)."""
        world.forbid("runtime.embed", "Bliźniak nie pyta modelu AI.")
        async with self.sessionmaker() as s:
            model = str(await settings.get_value(s, settings.EMBEDDING_MODEL)).strip()
            if not model or not str(await settings.get_value(s, settings.OPENAI_BASE_URL)).strip():
                return None, ""
            base_url, headers = await self._openai_endpoint(s)
        async with self.services.http.client(timeout=60.0, allow_local=True) as client:
            r = await client.post(
                base_url.rstrip("/") + "/embeddings",
                json={"model": model, "input": texts},
                headers=headers,
            )
            r.raise_for_status()
            data = sorted(r.json().get("data") or [], key=lambda d: d.get("index", 0))
        vectors = [[float(x) for x in d.get("embedding") or []] for d in data]
        if len(vectors) != len(texts):
            raise RuntimeError("Serwer osadzeń zwrócił inną liczbę wektorów niż tekstów.")
        return vectors, model

    async def _api_runtime(self, s: AsyncSession) -> OpenAiRuntime:
        """Lekka pętla ``/chat/completions`` bez narzędzi: tylko ``complete()``."""
        # adres serwera modelu ustawia administrator (może być lokalny), metadane chmury zostają zablokowane
        return OpenAiRuntime(
            *await self._openai_endpoint(s),
            transport=self.services.http.transport(allow_local=True, max_seconds=900),
        )

    async def _detect(self, s: AsyncSession, kind: str) -> settings.CliStatus:
        now = time.monotonic()
        cached = self._detected.get(kind)
        if cached is None or now - cached[0] > DETECT_TTL:
            if kind == COPILOT_RUNTIME:
                configured = str(await settings.get_value(s, settings.COPILOT_CLI_PATH))
                cached = (now, await settings.detect_copilot(configured))
            elif kind == CURSOR_RUNTIME:
                configured = str(await settings.get_value(s, settings.CURSOR_CLI_PATH))
                cached = (now, await settings.detect_cursor(configured))
            elif kind == OPENAI_RUNTIME:
                configured = str(await settings.get_value(s, settings.OPENHANDS_PYTHON))
                cached = (now, await settings.detect_openhands(configured))
            else:
                configured = str(await settings.get_value(s, settings.CLAUDE_CLI_PATH))
                cached = (now, await settings.detect(configured))
            self._detected[kind] = cached
        status = cached[1]
        if not status.ready or status.path is None:
            self._detected.pop(kind, None)  # po naprawie (np. claude login) sprawdź od razu
            code = "runs.openhands_not_ready" if kind == OPENAI_RUNTIME else "runs.cli_not_ready"
            raise DomainError(code, status.problem or STATUS_MESSAGES["failed"])
        return status

    async def _runtime(self, s: AsyncSession, kind: str = "claude-cli") -> tuple[AgentRuntime, str]:
        if self.runtime is not None:
            return self.runtime, "wstrzyknięty"
        if kind == OPENAI_RUNTIME:
            # serwer modelu daje tylko adres API, działania wykonuje OpenHands (osobny proces)
            base_url, headers = await self._openai_endpoint(s)
            status = await self._detect(s, kind)
            assert status.path is not None
            return OpenHandsRuntime(
                status.path,
                settings.OPENHANDS_WORKER,
                base_url=base_url,
                headers=headers,
                secrets_dir=self.secrets_dir,
                sessions_dir=self.data_dir / "sessions" / "openhands",
                max_iterations=int(await settings.get_value(s, settings.OPENHANDS_MAX_ITERATIONS)),
            ), f"OpenHands {status.version or '?'}"
        status = await self._detect(s, kind)
        assert status.path is not None
        try:
            # nakładka npm ``.cmd`` przepuściłaby prompt przez cmd.exe: uruchamiamy node ze skryptem CLI
            executable = (
                settings.cursor_executable(status.path)
                if kind == CURSOR_RUNTIME
                else launcher.resolve(status.path)
            )
        except launcher.LauncherError as exc:
            raise DomainError("runs.cli_launcher", str(exc)) from exc
        if kind == COPILOT_RUNTIME:
            return CopilotCliRuntime(
                executable, home=self.data_dir / "copilot", user_home=settings.copilot_home()
            ), status.version or "?"
        if kind == CURSOR_RUNTIME:
            return CursorCliRuntime(
                executable, home=self.data_dir / "cursor"
            ), status.version or "?"
        return ClaudeCliRuntime(executable), status.version or "?"

    async def can_use_tools(
        self, s: AsyncSession, agent_id: str, scope: agents.ToolScope | None = None
    ) -> bool:
        """Czy przebieg tego agenta dostanie narzędzia. ``False`` tylko dla agenta API bez narzędzi: taki
        rozmawia zwykłym czatem (``_execute``) i dołożenie narzędzia zmieniłoby sposób uruchomienia."""
        try:
            agent = await agents.get(s, agent_id)
            if agent.spec.get("runtime") != OPENAI_RUNTIME:
                return True
            spec = await agents.resolve(s, await agents.get_version(s, agent.id, agent.version))
        except DomainError:  # brak agenta zgłosi start przebiegu
            return True
        tools = await agents.effective_tools(s, spec)
        servers = await agents.effective_mcp_servers(s, spec)
        if scope is not None:
            tools, servers = scope.narrow(tools, servers)
        return bool(
            tools
            or servers
            or spec.allowed_builtin_tools()
            or any(p(spec) for p in self.builtin_providers)
        )

    async def _prepare(self, s: AsyncSession, run: AgentRun) -> tuple[RunSpec, str, list[str]]:
        """Specyfikacja uruchomienia; zwraca też token przepustki i nazwy narzędzi (do audytu)."""
        # narzędzia wbudowane i zakresy budowania agent dostaje ze skilli (stan skilli w chwili startu)
        spec = await agents.resolve(s, await agents.get_version(s, run.agent_id, run.agent_version))
        openai = spec.runtime == OPENAI_RUNTIME
        if openai:
            model = spec.model or str(await settings.get_value(s, settings.OPENAI_DEFAULT_MODEL))
            if not model:
                raise DomainError(
                    "runs.openai_no_model",
                    "Wybierz model agenta albo ustaw domyślny model API w Ustawieniach.",
                )
        elif spec.runtime == COPILOT_RUNTIME:
            model = spec.model or str(await settings.get_value(s, settings.COPILOT_DEFAULT_MODEL))
            if not model:
                raise DomainError(
                    "runs.copilot_no_model",
                    "Wybierz model agenta albo ustaw domyślny model Copilot CLI w Ustawieniach.",
                )
        elif spec.runtime == CURSOR_RUNTIME:
            model = spec.model or str(await settings.get_value(s, settings.CURSOR_DEFAULT_MODEL))
            if not model:
                raise DomainError(
                    "runs.cursor_no_model",
                    "Wybierz model agenta albo ustaw domyślny model Cursor CLI w Ustawieniach.",
                )
        else:
            model = spec.model or str(await settings.get_value(s, settings.DEFAULT_MODEL))
        limit: Restriction | None = None
        for limit_of in self.restriction_providers:
            limit = await limit_of(s, run) or limit
        if limit is not None and limit.model:
            model = limit.model
        minutes = int(await settings.get_value(s, settings.RUN_TIMEOUT_MINUTES))
        service_refs = await agents.effective_tools(s, spec)
        mcp_refs = await agents.effective_mcp_servers(s, spec)
        for scope_of in self.scope_providers:
            if (scope := await scope_of(s, run)) is not None:
                service_refs, mcp_refs = scope.narrow(service_refs, mcp_refs)
        builtin = list(dict.fromkeys([*spec.allowed_builtin_tools(), *self._extra.get(run.id, [])]))
        if limit is not None:  # ograniczony przebieg (punkt kontrolny): tylko narzędzia odczytu
            builtin = [n for n in builtin if n in READ_ONLY_BUILTINS]
        # bariera (A46): przebieg z obcymi danymi nie dostaje narzędzi, których brama XBPM nie widzi
        closed, removed, servers_off = "", [], 0
        if (watch := self.services.watch) is not None:
            try:
                closed = await watch.seal(
                    s, run.id, builtin, bool(mcp_refs), [t.service_id for t in service_refs]
                )
            except Exception:
                if await watch.blocking():  # w blokadzie przebieg bez sprawdzenia nie startuje
                    raise
                log.warning("Bariera przebiegu %s pominięta", run.id, exc_info=True)
        if closed == "sealed":
            if spec.runtime in (COPILOT_RUNTIME, CURSOR_RUNTIME):
                raise DomainError("runs.barrier_runtime", BARRIER_RUNTIME)
            removed = [x for x in builtin if x not in outside.SEALED_BUILTINS]
            builtin = [x for x in builtin if x in outside.SEALED_BUILTINS]
            servers_off, mcp_refs = len(mcp_refs), []
        # powłoka przy obcej treści (A46): niezależnie od bariery, chyba że autor procesu pozwoli
        shell = ""
        if (watch := self.services.watch) is not None and "Bash" in builtin:
            try:
                shell = await watch.shell_policy(s, run.id, builtin)
            except Exception:
                # nie da się sprawdzić, czy przebieg czytał obcą treść: bez powłoki
                log.warning("Powłoka przebiegu %s: nie sprawdzona", run.id, exc_info=True)
                shell = "removed"
            if shell == "guard" and spec.runtime != "claude-cli":
                # bez haka wynik z bramy da się wstrzymać, ale stron WWW i zewnętrznych serwerów MCP nie
                if mcp_refs or outside.SOURCE_BUILTINS & set(builtin):
                    shell = "removed"
                else:
                    closed = closed or "guard"
            if shell == "removed":
                builtin = [x for x in builtin if x != "Bash"]
        refs = [mcp_gateway.ToolRef(*t.key) for t in service_refs]
        tools = await mcp_gateway.tools_for(s, refs)
        mcp_builtins = list(dict.fromkeys(n for p in self.builtin_providers for n in p(spec)))
        if limit is not None:
            mcp_refs, tools = [], [t for t in tools if t.read_only]
        for run_tools in self.run_tool_providers:
            mcp_builtins += [n for n in await run_tools(s, run) if n not in mcp_builtins]
        if limit is not None:
            mcp_builtins = [n for n in mcp_builtins if n in READ_ONLY_XBPM]
        # serwery zewnętrzne przed przepustką: pobranie poświadczenia zapisuje audyt we własnej sesji, a przepustka
        # blokuje zapis do bazy (SQLite), więc w odwrotnej kolejności uruchomienie czekałoby samo na siebie
        external: list[tuple[str, dict[str, Any], list[str] | None]] = []
        relayed: list[tuple[str, str, list[str] | None]] = []
        # serwery dodatków obsługuje brama XBPM: wpis w przepustce i nazwy narzędzi, bez procesu i bez adresu
        addon_pins: list[str] = []
        addon_names: list[str] = []
        addon_keys: set[str] = set()
        if mcp_refs:
            rows = {m.id: m for m in await s.scalars(select(mcp_gateway.McpServer))}
            for ref in mcp_refs:
                server = rows.get(ref.server_id)
                if server is None or self.services.mcp_blocked(server):
                    continue  # także serwer wyłączonego dodatku
                if server.transport == mcp_gateway.ADDON:
                    if self.services.addon_mcp is not None:
                        key = server_key(server.name)[:24]
                        if key in addon_keys:
                            key = f"{key[:19]}_{server.id[:4]}"
                        pinned = await self.services.addon_mcp.pin(
                            s, server, run.owner_id, ref.tools, key
                        )
                        if pinned is not None:
                            addon_keys.add(key)
                            addon_pins.append(pinned[0])
                            addon_names += pinned[1]
                    continue
                if await mcp_gateway.needs_relay(s, server):
                    # wpis powstaje po wydaniu przepustki, bo przekaźnik jest z nią związany
                    relayed.append((server_key(server.name), server.id, ref.tools))
                    continue
                config_entry = await mcp_gateway.client_config(server, gateway=self.services)
                external.append((server_key(server.name), config_entry, ref.tools))
        token = await mcp_gateway.issue(
            s,
            tools=[t.ref for t in tools],
            builtins=[*mcp_builtins, *addon_pins],
            run_id=run.id,
            agent_id=run.agent_id,
            user_id=run.owner_id,
            # przepustka żyje tyle, co przebieg (z zapasem), a nie stałe 4 godziny
            ttl=timedelta(minutes=minutes + GRANT_MARGIN_MINUTES),
        )
        self._external[run.id] = frozenset(
            [key for key, _, _ in external] + [key for key, _, _ in relayed]
        )
        servers: dict[str, Any] = {}
        allowed = list(builtin)
        if tools or mcp_builtins or addon_names:
            servers[ABPM_SERVER] = {
                "type": "http",
                "url": self.settings.internal_api_url.rstrip("/") + "/api/mcp",
                "headers": {"Authorization": f"Bearer {token}"},
            }
            allowed += [f"mcp__{ABPM_SERVER}__{t.name}" for t in tools]
            allowed += [f"mcp__{ABPM_SERVER}__{n}" for n in [*mcp_builtins, *addon_names]]
        for key, server_id, only in relayed:
            entry = mcp_gateway.relay.config(self.settings.internal_api_url, token, server_id, only)
            external.append((key, entry, only))
        for key, config_entry, only in external:
            servers[key] = config_entry
            allowed += [f"mcp__{key}__{t}" for t in only] if only is not None else [f"mcp__{key}"]
        workdir = self.runs_dir / run.workdir
        config = None
        if servers and spec.runtime == COPILOT_RUNTIME:
            # Copilot CLI wymaga listy dozwolonych narzędzi serwera (``*`` = wszystkie)
            for key, cfg in servers.items():
                names = [a.split("__", 2)[2] for a in allowed if a.startswith(f"mcp__{key}__")]
                whole = f"mcp__{key}" in allowed
                cfg["tools"] = ["*"] if whole or not names else names
        if servers:
            config = write_mcp_config(self.secrets_dir / f"{run.id}.json", servers)
        # katalog danych (klucz, baza, cudze przebiegi) nie trafia do agenta nawet ze starszego źródła wiedzy
        add_dirs = [
            d for d in await agents.knowledge_dirs(s, spec) if not local_dirs.touches_data_dir(d)
        ]
        # wspólne katalogi wiedzy firmy tylko do odczytu, zapis wolno w domu agenta i w katalogach oznaczonych do zmian
        writable = [d for d in await agents.writable_knowledge_dirs(s, spec) if d in add_dirs]
        if limit is not None:
            writable = []
        readonly_dirs = [d for d in add_dirs if d not in writable]
        home_hint = ""
        write_dirs: list[str] = list(writable)
        if agent_home.applies(builtin):
            home = agent_home.ensure(self.data_dir, run.agent_id)
            add_dirs = [*add_dirs, str(home)]
            if agent_home.WRITE_FILE_TOOLS & set(builtin):
                write_dirs = [*write_dirs, str(home)]
            home_hint = agent_home.prompt_hint(home, builtin)
        system_prompt = await agents.system_prompt(s, spec)
        system_prompt += home_hint
        if closed == "sealed":
            system_prompt += outside.SEALED_HINT
        if "memory_search" in mcp_builtins:
            system_prompt += MEMORY_HINT
        if delegation.DELEGATE in mcp_builtins:
            system_prompt += await delegation.prompt_hint(s, spec)
        for provider in self.prompt_providers:
            system_prompt += await provider(s, spec, run.id)
        if shell == "removed":
            system_prompt += outside.NO_SHELL_HINT
            audit.record(
                s,
                action="immunity.shell_removed",
                actor_type=audit.ActorType.SYSTEM,
                target_type="agent",
                target_id=run.agent_id,
                run_id=run.id,
            )
        shell_hook: tuple[str, str] | None = None
        if shell == "guard" and spec.runtime == "claude-cli":
            key = shell_hook_key(self.settings.resolved_secret_key(), run.id)
            base = self.settings.internal_api_url.rstrip("/")
            names = ["Bash", "PowerShell", *sorted(outside.SOURCE_BUILTINS)]
            names += [f"mcp__{server}__.*" for server, _, _ in external]
            shell_hook = (f"{base}/api/immunity/shell/{run.id}?key={key}", "|".join(names))
        run.barrier = closed or None
        if closed == "sealed":
            audit.record(
                s,
                action="immunity.sealed",
                actor_type=audit.ActorType.SYSTEM,
                target_type="agent",
                target_id=run.agent_id,
                run_id=run.id,
                data={"removed": sorted(removed), "external_servers": servers_off},
            )
        prompt_file = None
        if system_prompt and spec.runtime not in (COPILOT_RUNTIME, CURSOR_RUNTIME, OPENAI_RUNTIME):
            prompt_file = write_private(self.secrets_dir / f"{run.id}.prompt.md", system_prompt)
        run_spec = RunSpec(
            prompt=run.prompt,
            workdir=workdir,
            session_id=run.session_id,
            resume=run.resumed,
            fork_from=run.forked_from,
            system_prompt=system_prompt,
            model=model,
            effort=spec.effort or str(await settings.get_value(s, settings.DEFAULT_EFFORT)) or None,
            context_size=await self._context_size(s, spec.runtime),
            builtin_tools=builtin,
            allowed_tools=allowed,
            mcp_config_file=config,
            add_dirs=add_dirs,
            write_dirs=write_dirs,
            readonly_dirs=readonly_dirs,
            system_prompt_file=prompt_file,
            shell_hook=shell_hook,
            startup_files=[f for f in (config, prompt_file) if f is not None],
            timeout_seconds=minutes * 60,
            state_dir=self.data_dir / "sessions",
        )
        return run_spec, model, [t.name for t in tools]

    @staticmethod
    def _live(fn: Callable[..., Any], *args: Any, **kwargs: Any) -> None:
        """Błąd strumienia na żywo nigdy nie przerywa uruchomienia."""
        try:
            fn(*args, **kwargs)
        except Exception:
            log.warning("Strumień na żywo: zdarzenie pominięte", exc_info=True)

    async def emit(
        self,
        run_id: str,
        kind: str,
        data: dict[str, Any],
        persistent: bool = True,
        agent_id: str | None = None,
    ) -> None:
        """Zdarzenie przebiegu: zapis (z numerem ``seq``) i rozgłoszenie do subskrybentów."""
        if not persistent:
            self.hub.publish(run_id, {"kind": kind, "data": data})
            if kind == "text_delta":
                self._live(self.live.speak, run_id, len(str(data.get("text", ""))))
            return
        seq = self._seq[run_id] = self._seq.get(run_id, 0) + 1
        clean = bounded_event(redact(data, text=True))
        async with self.sessionmaker() as es:
            es.add(RunEvent(run_id=run_id, seq=seq, kind=kind, data=clean))
            if kind == "tool_use" and agent_id:
                audit.record(
                    es,
                    action="run.tool_call",
                    actor_type=audit.ActorType.AGENT,
                    actor_id=agent_id,
                    target_type="tool",
                    target_id=str(data.get("name", ""))[:80],
                    run_id=run_id,
                    data={"input": data.get("input", {})},
                )
            await es.commit()
        if kind == "tool_use" and agent_id:
            external = self._external.get(run_id, frozenset())
            await outside.observe(self.services.watch, run_id, data, external)
        self.hub.publish(run_id, {"seq": seq, "kind": kind, "data": clean})
        self._live(self.live.run_event, run_id, kind, seq, data)

    async def _execute(self, run_id: str) -> None:
        outcome: RunOutcome | None = None
        error: str | None = None
        secret_files: list[Path] = []
        started = utcnow()
        minutes = 0
        try:
            slot = contextlib.nullcontext() if run_id in self._bypass else self._slot(run_id)
            async with slot:
                async with self.sessionmaker() as s:
                    run = await self.get(s, run_id)
                    agent_spec = await agents.get_version(s, run.agent_id, run.agent_version)
                    runtime, version = await self._runtime(s, agent_spec.runtime)
                    spec, model, _ = await self._prepare(s, run)
                    if (
                        self.runtime is None
                        and agent_spec.runtime == OPENAI_RUNTIME
                        and not spec.builtin_tools
                        and spec.mcp_config_file is None
                    ):
                        # agent bez narzędzi (np. tłumacz): zwykły czat, bo część modeli (translategemma)
                        # odrzuca definicje narzędzi, które OpenHands zawsze dokłada
                        runtime, version = await self._api_runtime(s), "API zgodne z OpenAI"
                    secret_files = list(spec.startup_files)
                    minutes = int(spec.timeout_seconds // 60)
                    run.status, run.started_at, run.model = "running", started, model
                    run.runtime, run.runtime_version = runtime.name, version
                    await s.commit()
                    agent_id = run.agent_id
                self.hub.publish(run_id, {"kind": "state", "data": {"status": "running"}})
                self._live(self.live.started, run_id, model, runtime.name)

                async def on_event(event: RuntimeEvent) -> None:
                    await self.emit(run_id, event.kind, event.data, event.persistent, agent_id)

                outcome = await runtime.run(spec, on_event, self._cancel[run_id])
        except DomainError as exc:
            error = exc.message
        except Exception:
            log.exception("Uruchomienie %s zakończyło się błędem", run_id)
            error = STATUS_MESSAGES["failed"]
        finally:
            await self._finish(run_id, outcome, error, minutes, secret_files, started)

    async def _finish(
        self,
        run_id: str,
        outcome: RunOutcome | None,
        error: str | None,
        minutes: int,
        secret_files: list[Path],
        started: datetime,
    ) -> None:
        if secret_files:
            await asyncio.to_thread(remove_files, secret_files)
        result = outcome.result if outcome else None
        status = outcome.status if outcome else "failed"
        if error is None and outcome is not None and status != "succeeded":
            if status == "timeout":
                error = STATUS_MESSAGES["timeout"].format(minutes=minutes)
            elif status == "cancelled":
                error = STATUS_MESSAGES["cancelled"]
            elif result and result.get("result"):
                error = redact_message(result["result"], limit=500)
            else:
                error = STATUS_MESSAGES["failed"]
        async with self.sessionmaker() as s:
            await mcp_gateway.revoke_run(s, run_id)
            run = await self.get(s, run_id)
            run.status = status
            run.finished_at = utcnow()
            run.error = error
            if result:
                run.result_text = str(result.get("result") or "")
                run.cost_usd = result.get("cost_usd")
                run.num_turns = result.get("num_turns")
                run.usage = result.get("usage") or {}
                run.tokens = limits.count_tokens(run.usage)
            await usage.finish_run(s, run)
            agent_row = await s.get(agents.Agent, run.agent_id)
            audit.record(
                s,
                action="agent.run",
                actor_type=audit.ActorType.AGENT,
                actor_id=run.agent_id,
                outcome="success" if run.status == "succeeded" else "failure",
                target_type="agent",
                target_id=run.agent_id,
                run_id=run_id,
                data={
                    "status": run.status,
                    # child agent: rodzic i przypięta wersja konfiguracji efektywnej
                    "parent_id": agent_row.parent_id if agent_row else None,
                    "agent_version": run.agent_version,
                    "exit_code": outcome.exit_code if outcome else None,
                    "stderr": redact_message(outcome.stderr_tail, limit=1000)
                    if outcome and outcome.stderr_tail
                    else None,
                },
            )
            await s.commit()
            ctx = RunContext(
                run_id=run_id,
                workdir=self.runs_dir / run.workdir,
                started_at=started,
                status=run.status,
                result_text=run.result_text or "",
                owner_id=run.owner_id,
                fork=run.forked_from is not None,
            )
            final = {"kind": FINAL, "data": {"status": run.status, "error": run.error}}
            took = (
                int((run.finished_at - run.started_at).total_seconds() * 1000)
                if run.started_at and run.finished_at
                else None
            )
            self._live(self.live.finished, run_id, run.status, took, run.cost_usd)
        for hook in self.post_run:
            try:
                await hook(ctx)
            except Exception:
                log.exception("Hak po uruchomieniu %s zawiódł", run_id)
        self.hub.publish(run_id, final)
        for child in list(self._children.pop(run_id, ())):  # rodzic skończył (też po limicie czasu)
            with contextlib.suppress(Conflict):
                await self.cancel(child)
        for siblings in self._children.values():
            siblings.discard(run_id)
        self._cancel.pop(run_id, None)
        self._tasks.pop(run_id, None)
        self._extra.pop(run_id, None)
        self._external.pop(run_id, None)
        self._seq.pop(run_id, None)
        self._bypass.discard(run_id)
