# SPDX-License-Identifier: LicenseRef-ABPM
"""Port ``AgentRuntime`` i implementacja ``claude-cli`` (ADR-001 D2–D4).

Uruchomienie: ``claude -p`` z promptem na stdin, strumień ``stream-json``. Izolacja:
``--restricted`` (narzędzia plikowe tylko w katalogu roboczym, bez ustawień użytkownika),
``--tools`` = wyłącznie narzędzia wbudowane agenta, ``--strict-mcp-config`` (tylko serwery od XBPM),
``--permission-prompts none`` (wszystko poza ``--allowedTools`` jest odrzucane). Bez
``--dangerously-skip-permissions``.

Proces w wątku (``subprocess.Popen``), nie ``asyncio.create_subprocess_exec`` — pętla
selektorowa na Windows nie obsługuje procesów potomnych (zob. A05 ``claude_cli``).
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import shutil
import signal
import subprocess
import sys
import threading
from collections.abc import Awaitable, Callable, Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal, Protocol

from app.core import world
from app.core.child_env import CLAUDE_PREFIXES, child_env
from modules.runtime.jobs import ProcessJob
from modules.runtime.stream import RuntimeEvent, parse_line

log = logging.getLogger(__name__)

STDERR_TAIL = 2000
#: dłuższy wiersz wyjścia CLI (np. wynik narzędzia z ogromnym plikiem) jest pomijany, a nie trzymany w pamięci
MAX_LINE = 8 * 1024 * 1024
#: pliki, które CLI czyta z katalogu roboczego jako instrukcje albo haki: XBPM ich nie tworzy, więc podłożone przez
#: agenta (trwałe wstrzyknięcie poleceń w kolejne przebiegi) znikają przed każdym uruchomieniem
PLANTED = ("CLAUDE.md", "CLAUDE.local.md", ".claude", ".github/hooks")
#: zakaz zapisu tych plików narzędziami Claude (``--settings`` działa też pod ``--restricted``)
PLANTED_DENY = ["Edit(**/CLAUDE.md)", "Edit(**/CLAUDE.local.md)", "Edit(**/.claude/**)"]
Outcome = Literal["succeeded", "failed", "cancelled", "timeout"]
EventSink = Callable[[RuntimeEvent], Awaitable[None]]


@dataclass
class RunSpec:
    prompt: str
    workdir: Path
    session_id: str
    resume: bool = False
    #: sesja rodzica do rozwidlenia: kopia zna całą jego rozmowę i pisze dalej pod ``session_id`` (tylko Claude CLI)
    fork_from: str | None = None
    system_prompt: str = ""
    model: str | None = None
    #: ``--effort`` (Claude CLI) albo ``--reasoning-effort`` (Copilot CLI); ``None`` = domyślny CLI
    effort: str | None = None
    #: rozmiar kontekstu (``num_ctx``) dla ``openai-compatible``; ``None`` = domyślny serwera
    context_size: int | None = None
    #: nazwy narzędzi wbudowanych CLI (``--tools``), np. ``["Read", "Grep"]``
    builtin_tools: list[str] = field(default_factory=list)
    #: ``--allowedTools``: wbudowane + ``mcp__<serwer>__<narzędzie>``
    allowed_tools: list[str] = field(default_factory=list)
    #: plik z ``{"mcpServers": …}`` — POZA katalogiem roboczym (zawiera przepustkę i sekrety)
    mcp_config_file: Path | None = None
    add_dirs: list[str] = field(default_factory=list)
    #: katalogi poza katalogiem przebiegu, do których wolno też zapisywać (tylko ``openai-compatible``, reszta ma ``--add-dir``)
    write_dirs: list[str] = field(default_factory=list)
    #: katalogi z ``add_dirs`` tylko do odczytu (wspólne źródła wiedzy): CLI dostaje regułę zakazu zapisu
    readonly_dirs: list[str] = field(default_factory=list)
    #: prompt systemowy w pliku (``--append-system-prompt-file``), nie w wierszu poleceń
    system_prompt_file: Path | None = None
    #: pliki z sekretami czytane przez CLI tylko przy starcie: kasowane po pierwszym wierszu wyjścia, żeby agent
    #: z dostępem do dysku nie odczytał przepustek (swoich ani cudzych przebiegów)
    startup_files: list[Path] = field(default_factory=list)
    #: hak przed powłoką i źródłami z zewnątrz (A46, tylko Claude CLI): ``(adres XBPM, wzorzec nazw narzędzi)``
    shell_hook: tuple[str, str] | None = None
    timeout_seconds: float = 1800.0
    #: katalog historii rozmów wykonawców bez własnych sesji (``openai-compatible``)
    state_dir: Path | None = None


@dataclass
class RunOutcome:
    status: Outcome
    exit_code: int | None
    stderr_tail: str = ""
    result: dict[str, Any] | None = None


class AgentRuntime(Protocol):
    """Port wykonawcy agenta — silnik i czat znają tylko ten interfejs (D2)."""

    name: str

    async def run(
        self, spec: RunSpec, on_event: EventSink, cancel: asyncio.Event
    ) -> RunOutcome: ...


def build_argv(executable: list[str], spec: RunSpec) -> list[str]:
    argv = [
        *executable,
        "-p",
        "--output-format",
        "stream-json",
        "--verbose",
        "--include-partial-messages",
        "--restricted",
        "--strict-mcp-config",
        "--permission-prompts",
        "none",
        "--disable-slash-commands",
        "--tools",
        ",".join(spec.builtin_tools),
    ]
    if spec.model:
        argv += ["--model", spec.model]
    if spec.effort:
        argv += ["--effort", spec.effort]
    if spec.system_prompt_file is not None:
        argv += ["--append-system-prompt-file", str(spec.system_prompt_file)]
    elif spec.system_prompt:
        argv += ["--append-system-prompt", spec.system_prompt]
    if spec.mcp_config_file is not None:
        argv += ["--mcp-config", str(spec.mcp_config_file)]
    if spec.allowed_tools:
        argv += ["--allowedTools", ",".join(spec.allowed_tools)]
    for directory in spec.add_dirs:
        argv += ["--add-dir", directory]
    # ``--settings`` działa też pod ``--restricted``, reguła Edit obejmuje wszystkie narzędzia zapisu
    deny = [*PLANTED_DENY, *(f"Edit(/{posix_path(d)}/**)" for d in spec.readonly_dirs)]
    settings: dict[str, Any] = {"permissions": {"deny": deny}}
    if spec.shell_hook is not None:
        url, matcher = spec.shell_hook
        script = Path(__file__).with_name("shell_hook.py")
        command = " ".join(f'"{x}"' for x in (_slashes(sys.executable), _slashes(script), url))
        hook = {"type": "command", "command": command, "timeout": 60}
        settings["hooks"] = {"PreToolUse": [{"matcher": matcher, "hooks": [hook]}]}
    argv += ["--settings", json.dumps(settings)]
    if spec.fork_from:
        argv += ["--resume", spec.fork_from, "--fork-session", "--session-id", spec.session_id]
    elif spec.resume:
        argv += ["--resume", spec.session_id]
    else:
        argv += ["--session-id", spec.session_id]
    return argv


def _slashes(path: str | Path) -> str:
    return str(path).replace("\\", "/")


def posix_path(directory: str) -> str:
    """Ścieżka bezwzględna w zapisie reguł CLI: ``C:\\a\\b`` → ``/c/a/b``, ``/srv/a/`` → ``/srv/a``."""
    text = directory.replace("\\", "/").rstrip("/")
    if len(text) >= 2 and text[1] == ":" and text[0].isalpha():
        text = f"/{text[0].lower()}{text[2:]}"
    return text if text.startswith("/") else "/" + text


def remove_files(paths: list[Path]) -> None:
    for path in paths:
        try:
            path.unlink(missing_ok=True)
        except OSError:
            pass


def _kill_tree(proc: subprocess.Popen[str]) -> None:
    if proc.poll() is not None:
        return
    if sys.platform == "win32":
        # systemowe taskkill ze stałymi argumentami — zamyka całe drzewo procesów CLI
        kill = ["taskkill", "/pid", str(proc.pid), "/T", "/F"]
        subprocess.run(kill, capture_output=True, check=False)  # noqa: S603
    else:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass


def bounded_lines(stream: Any, limit: int = MAX_LINE) -> Iterator[str]:
    """Wiersze strumienia najwyżej po ``limit`` znaków: reszta za długiego wiersza jest czytana i odrzucana
    kawałkami, więc pamięć nie rośnie razem z wierszem."""
    while True:
        line = stream.readline(limit)
        if not line:
            return
        if len(line) < limit or line.endswith("\n"):
            yield line
            continue
        while (rest := stream.readline(limit)) and not rest.endswith("\n"):
            pass
        log.warning("Pominięto wiersz wyjścia CLI dłuższy niż %d znaków", limit)


def remove_planted(workdir: Path) -> list[str]:
    """Usuwa z katalogu roboczego instrukcje i haki CLI (``PLANTED``). Zwraca usunięte ścieżki."""
    removed = []
    for name in PLANTED:
        path = workdir / name
        if path.is_symlink() or path.is_file():
            path.unlink(missing_ok=True)  # kopie agenta dzielą katalog i startują naraz
        elif path.is_dir():
            shutil.rmtree(path, ignore_errors=True)
        else:
            continue
        removed.append(name)
    if removed:
        log.warning("Usunięto z katalogu przebiegu %s podłożone pliki CLI: %s", workdir, removed)
    return removed


def _spawn(argv: list[str], cwd: Path, env: dict[str, str]) -> subprocess.Popen[str]:
    return subprocess.Popen(  # noqa: S603 — argv z konfiguracji XBPM, bez powłoki
        argv,
        cwd=cwd,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
        start_new_session=sys.platform != "win32",
    )


class LineParser:
    """Parser strumienia jednego uruchomienia: wiersz → zdarzenia; ``final`` = wynik, gdy CLI go nie podało."""

    def feed(self, line: str) -> list[RuntimeEvent]:
        return parse_line(line)

    def final(self) -> RuntimeEvent | None:
        return None


class ClaudeCliRuntime:
    name = "claude-cli"
    label = "Claude CLI"
    #: zmienne środowiska serwera, które CLI dostaje oprócz systemowych (własne logowanie)
    env_prefixes: tuple[str, ...] = CLAUDE_PREFIXES

    def __init__(self, executable: list[str], env: dict[str, str] | None = None) -> None:
        self.executable = executable
        self.env = env

    def environment(self, spec: RunSpec) -> dict[str, str]:
        return child_env(
            self.env_prefixes,
            {
                # wywołanie narzędzia MCP (np. delegacja do sub-agenta) może trwać tyle, co całe uruchomienie
                "MCP_TOOL_TIMEOUT": str(int(spec.timeout_seconds * 1000)),
                # narzędzie bez postępu (komenda lokalna, np. walidacja sf do 10 min) CLI przerywa domyślnie po 300 s
                "CLAUDE_CODE_MCP_TOOL_IDLE_TIMEOUT": str(int(spec.timeout_seconds * 1000)),
                # Claude CLI usuwa swoje poświadczenia ze środowiska powłoki agenta i serwerów MCP stdio
                "CLAUDE_CODE_SUBPROCESS_ENV_SCRUB": "1",
                **(self.env or {}),
            },
        )

    def argv(self, spec: RunSpec) -> list[str]:
        return build_argv(self.executable, spec)

    def parser(self, spec: RunSpec) -> LineParser:
        return LineParser()

    def stdin_text(self, spec: RunSpec) -> str:
        return spec.prompt

    async def run(self, spec: RunSpec, on_event: EventSink, cancel: asyncio.Event) -> RunOutcome:
        world.forbid("runtime.cli", "Bliźniak nie uruchamia wykonawcy AI.")
        spec.workdir.mkdir(parents=True, exist_ok=True)
        await asyncio.to_thread(remove_planted, spec.workdir)
        loop = asyncio.get_running_loop()
        lines: asyncio.Queue[str | None] = asyncio.Queue()
        stderr_chunks: list[str] = []
        argv = self.argv(spec)
        parser = self.parser(spec)
        try:
            proc = await asyncio.to_thread(_spawn, argv, spec.workdir, self.environment(spec))
        except OSError as exc:
            return RunOutcome(
                "failed", None, f"Nie udało się uruchomić {self.label}: {type(exc).__name__}"
            )
        job = ProcessJob(proc)  # procesy w tle zostawione przez agenta giną razem z przebiegiem

        def feed() -> None:
            try:
                assert proc.stdin is not None
                proc.stdin.write(self.stdin_text(spec))
                proc.stdin.close()
            except OSError:
                pass

        def pump() -> None:
            assert proc.stdout is not None
            for line in bounded_lines(proc.stdout):
                loop.call_soon_threadsafe(lines.put_nowait, line)
            loop.call_soon_threadsafe(lines.put_nowait, None)

        def drain_stderr() -> None:
            assert proc.stderr is not None
            for chunk in proc.stderr:
                stderr_chunks.append(chunk)
                if sum(len(c) for c in stderr_chunks) > STDERR_TAIL * 4:
                    del stderr_chunks[: len(stderr_chunks) // 2]

        for target in (feed, pump, drain_stderr):
            threading.Thread(target=target, daemon=True).start()

        status: Outcome | None = None
        result: dict[str, Any] | None = None
        deadline = loop.time() + spec.timeout_seconds
        pending_files = list(spec.startup_files)
        cancel_wait = asyncio.ensure_future(cancel.wait())
        try:
            while True:
                getter = asyncio.ensure_future(lines.get())
                remaining = deadline - loop.time()
                done, _ = await asyncio.wait(
                    {getter, cancel_wait},
                    timeout=max(remaining, 0),
                    return_when=asyncio.FIRST_COMPLETED,
                )
                if cancel_wait in done:
                    getter.cancel()
                    status = "cancelled"
                    break
                if getter not in done:
                    getter.cancel()
                    status = "timeout"
                    break
                line = getter.result()
                if line is None:
                    break
                if pending_files:
                    # CLI już wczytało konfigurację (MCP, prompt systemowy): sekrety znikają z dysku
                    await asyncio.to_thread(remove_files, pending_files)
                    pending_files = []
                for event in parser.feed(line):
                    if event.kind == "result":
                        result = event.data
                    await on_event(event)
        finally:
            cancel_wait.cancel()
            if status in ("cancelled", "timeout"):
                await asyncio.to_thread(_kill_tree, proc)
        code = await asyncio.to_thread(proc.wait)
        await asyncio.to_thread(job.close)
        tail = "".join(stderr_chunks)[-STDERR_TAIL:]
        if status is None and result is None and code == 0:
            closing = parser.final()
            if closing is not None:
                result = closing.data
                await on_event(closing)
        if status is None:
            ok = code == 0 and result is not None and not result.get("is_error")
            status = "succeeded" if ok else "failed"
        return RunOutcome(status, code, tail, result)


def write_private(path: Path, text: str) -> Path:
    """Plik tylko dla właściciela (poza katalogiem roboczym agenta), kasowany zaraz po starcie CLI."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write(text)
    return path


def write_mcp_config(path: Path, servers: dict[str, Any]) -> Path:
    """Konfiguracja MCP dla CLI (przepustka, sekrety serwerów)."""
    return write_private(path, json.dumps({"mcpServers": servers}))
