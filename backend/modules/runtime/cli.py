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
import os
import signal
import subprocess
import sys
import threading
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal, Protocol

from modules.runtime.stream import RuntimeEvent, parse_line

STDERR_TAIL = 2000
Outcome = Literal["succeeded", "failed", "cancelled", "timeout"]
EventSink = Callable[[RuntimeEvent], Awaitable[None]]


@dataclass
class RunSpec:
    prompt: str
    workdir: Path
    session_id: str
    resume: bool = False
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
    if spec.system_prompt:
        argv += ["--append-system-prompt", spec.system_prompt]
    if spec.mcp_config_file is not None:
        argv += ["--mcp-config", str(spec.mcp_config_file)]
    if spec.allowed_tools:
        argv += ["--allowedTools", ",".join(spec.allowed_tools)]
    for directory in spec.add_dirs:
        argv += ["--add-dir", directory]
    argv += ["--resume", spec.session_id] if spec.resume else ["--session-id", spec.session_id]
    return argv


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

    def __init__(self, executable: list[str], env: dict[str, str] | None = None) -> None:
        self.executable = executable
        self.env = env

    def argv(self, spec: RunSpec) -> list[str]:
        return build_argv(self.executable, spec)

    def parser(self, spec: RunSpec) -> LineParser:
        return LineParser()

    def stdin_text(self, spec: RunSpec) -> str:
        return spec.prompt

    async def run(self, spec: RunSpec, on_event: EventSink, cancel: asyncio.Event) -> RunOutcome:
        spec.workdir.mkdir(parents=True, exist_ok=True)
        loop = asyncio.get_running_loop()
        lines: asyncio.Queue[str | None] = asyncio.Queue()
        stderr_chunks: list[str] = []
        argv = self.argv(spec)
        parser = self.parser(spec)
        try:
            proc = await asyncio.to_thread(
                _spawn,
                argv,
                spec.workdir,
                # wywołanie narzędzia MCP (np. delegacja do sub-agenta) może trwać tyle, co całe uruchomienie
                {
                    **os.environ,
                    "MCP_TOOL_TIMEOUT": str(int(spec.timeout_seconds * 1000)),
                    **(self.env or {}),
                },
            )
        except OSError as exc:
            return RunOutcome(
                "failed", None, f"Nie udało się uruchomić {self.label}: {type(exc).__name__}"
            )

        def feed() -> None:
            try:
                assert proc.stdin is not None
                proc.stdin.write(self.stdin_text(spec))
                proc.stdin.close()
            except OSError:
                pass

        def pump() -> None:
            assert proc.stdout is not None
            for line in proc.stdout:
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
                for event in parser.feed(line):
                    if event.kind == "result":
                        result = event.data
                    await on_event(event)
        finally:
            cancel_wait.cancel()
            if status in ("cancelled", "timeout"):
                await asyncio.to_thread(_kill_tree, proc)
        code = await asyncio.to_thread(proc.wait)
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


def write_mcp_config(path: Path, servers: dict[str, Any]) -> Path:
    """Konfiguracja MCP dla CLI — plik tylko dla właściciela, usuwany po uruchomieniu."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump({"mcpServers": servers}, fh)
    return path
