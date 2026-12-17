# SPDX-License-Identifier: LicenseRef-ABPM
"""Agent ``openai-compatible`` przez OpenHands SDK (proces roboczy ``backend/openhands_worker``).

Serwer modelu (OpenAI, Ollama, vLLM, LM Studio…) daje tylko adres API z Ustawień. Pętlę agenta,
narzędzia wbudowane (pliki, powłoka), wiedzę i serwery MCP (HTTP i stdio) prowadzi OpenHands
w osobnym procesie z własnym venv, rozmawiającym z XBPM linią JSON na stdout (jak Claude CLI).
Plik zadania z kluczem API i przepustką MCP leży w ``<data_dir>/run-secrets`` (poza katalogiem
roboczym) i znika po przebiegu. Przerwanie i limit czasu = zamknięcie drzewa procesów (``cli.py``).

Izolacja SŁABSZA niż w Claude CLI: narzędzia plikowe pilnuje straż ścieżek procesu roboczego,
polecenia powłoki startują w katalogu roboczym bez gwarancji izolacji (zob. karta modułu).
"""

from __future__ import annotations

import asyncio
import json
import os
import uuid
from pathlib import Path
from typing import Any

from modules.runtime.cli import (
    ClaudeCliRuntime,
    EventSink,
    LineParser,
    RunOutcome,
    RunSpec,
)
from modules.runtime.stream import RuntimeEvent

LABEL = "OpenHands"
KINDS = {"session", "text_delta", "text", "thinking", "tool_use", "tool_result", "result"}
#: narzędzia Claude CLI (grupy agenta) → narzędzia OpenHands
TOOL_MAP = {
    "Read": "file_editor",
    "Glob": "glob",
    "Grep": "grep",
    "Write": "file_editor",
    "Edit": "file_editor",
    "Bash": "terminal",
}
WRITE_TOOLS = {"Write", "Edit"}


def sdk_tools(builtin: list[str]) -> list[str]:
    return list(dict.fromkeys(TOOL_MAP[n] for n in builtin if n in TOOL_MAP))


def api_key_and_headers(headers: dict[str, str]) -> tuple[str, dict[str, str]]:
    """Nagłówki poświadczenia → klucz API dla LiteLLM (``Bearer``) i pozostałe nagłówki."""
    rest = dict(headers)
    for name in list(rest):
        if name.lower() == "authorization" and rest[name].lower().startswith("bearer "):
            return rest.pop(name)[7:].strip(), rest
    return "", rest


class OpenHandsParser(LineParser):
    """Linie procesu roboczego ``{"kind", "data"}`` są już w kształcie zdarzeń XBPM."""

    def feed(self, line: str) -> list[RuntimeEvent]:
        line = line.strip()
        if not line:
            return []
        try:
            obj = json.loads(line)
        except (ValueError, RecursionError):
            return []
        if not isinstance(obj, dict) or obj.get("kind") not in KINDS:
            return []
        data = obj.get("data")
        return [RuntimeEvent(obj["kind"], data if isinstance(data, dict) else {})]


class OpenHandsRuntime(ClaudeCliRuntime):
    name = "openai-compatible"
    label = LABEL
    #: klucz modelu idzie w pliku zadania, ze środowiska serwera tylko ustawienia samego OpenHands
    env_prefixes = ("OPENHANDS_", "LITELLM_")

    def __init__(
        self,
        python: str,
        worker: Path,
        *,
        base_url: str,
        headers: dict[str, str] | None,
        secrets_dir: Path,
        sessions_dir: Path,
        max_iterations: int = 50,
    ) -> None:
        super().__init__([python, str(worker)], {"OPENHANDS_SUPPRESS_BANNER": "1"})
        self.base_url = base_url
        self.headers = headers or {}
        self.secrets_dir = secrets_dir
        self.sessions_dir = sessions_dir
        self.max_iterations = max_iterations
        self._jobs: dict[str, Path] = {}

    def job(self, spec: RunSpec) -> dict[str, Any]:
        servers: dict[str, Any] = {}
        if spec.mcp_config_file is not None:
            try:
                data = json.loads(spec.mcp_config_file.read_text(encoding="utf-8"))
                servers = data.get("mcpServers") or {}
            except (OSError, ValueError):
                servers = {}
        api_key, extra = api_key_and_headers(self.headers)
        return {
            "model": spec.model,
            "reasoning_effort": spec.effort,
            "context_size": spec.context_size,
            "base_url": self.base_url,
            "api_key": api_key,
            "extra_headers": extra,
            "system_prompt": spec.system_prompt,
            "workdir": str(spec.workdir),
            "add_dirs": list(spec.add_dirs),
            "write_dirs": list(spec.write_dirs),
            "tools": sdk_tools(spec.builtin_tools),
            "writable": bool(WRITE_TOOLS & set(spec.builtin_tools)),
            "mcp_servers": servers,
            "allowed_tools": list(spec.allowed_tools),
            "session_id": spec.session_id,
            "resume": spec.resume,
            "sessions_dir": str(self.sessions_dir),
            "max_iterations": self.max_iterations,
            "request_timeout": int(min(spec.timeout_seconds, 600)),
        }

    def _write_job(self, spec: RunSpec) -> Path:
        self.secrets_dir.mkdir(parents=True, exist_ok=True)
        path = self.secrets_dir / f"openhands-{uuid.uuid4().hex}.json"
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(self.job(spec), fh, ensure_ascii=False)
        return path

    def argv(self, spec: RunSpec) -> list[str]:
        return [*self.executable, str(self._jobs[spec.session_id])]

    def parser(self, spec: RunSpec) -> LineParser:
        return OpenHandsParser()

    async def run(self, spec: RunSpec, on_event: EventSink, cancel: asyncio.Event) -> RunOutcome:
        path = await asyncio.to_thread(self._write_job, spec)
        self._jobs[spec.session_id] = path
        # klucz API i przepustka w pliku zadania: proces roboczy czyta go przy starcie, potem plik znika
        spec.startup_files = [*spec.startup_files, path]
        try:
            return await super().run(spec, on_event, cancel)
        finally:
            self._jobs.pop(spec.session_id, None)
            await asyncio.to_thread(path.unlink, missing_ok=True)
