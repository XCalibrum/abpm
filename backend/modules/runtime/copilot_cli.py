# SPDX-License-Identifier: LicenseRef-ABPM
"""Wykonawca ``copilot-cli``: GitHub Copilot CLI w trybie nieinteraktywnym (``copilot -p``, strumień JSONL).

Izolacja (słabsza niż w ``claude-cli`` — Copilot CLI nie ma odpowiednika ``--restricted``):
- ``--allow-all-tools`` (wymagane w ``-p``), ale grupy narzędzi spoza wyboru agenta są odrzucane
  przez ``--deny-tool`` (``shell``, ``write``, ``url``, ``read``), a ``--deny-tool`` ma pierwszeństwo;
- serwery MCP wyłącznie z pliku od XBPM (``--additional-mcp-config``) + ``--disable-builtin-mcps``;
  CLI działa z własnym ``COPILOT_HOME`` w katalogu danych XBPM (``prepare_home``), więc
  ``~/.copilot/mcp-config.json``, haki i wtyczki użytkownika serwera się nie ładują;
- katalog roboczy uruchomienia, bez ``--allow-all-paths``, bez katalogu tymczasowego, katalogi wiedzy
  z zakazem zapisu; bez własnych instrukcji (AGENTS.md);
- środowisko tylko z listy dozwolonych (``app.core.child_env``), bez sekretów XBPM.
Rozmowa = ``--session-id`` (to samo polecenie zakłada i wznawia sesję). Prompt systemowy agenta
dopisujemy na początku wiadomości — CLI nie ma flagi ``--append-system-prompt``.
"""

from __future__ import annotations

import asyncio
import json
import os
import shutil
from pathlib import Path
from typing import Any

from app.core.child_env import COPILOT_PREFIXES
from modules.runtime.cli import ClaudeCliRuntime, EventSink, LineParser, RunOutcome, RunSpec
from modules.runtime.stream import MAX_TOOL_RESULT_CHARS, RuntimeEvent

NAME = "copilot-cli"
#: w katalogu Copilota XBPM zostają tylko historia rozmów, dzienniki i blokady
KEEP_IN_HOME = frozenset({"session-state", "logs", "config.json"})
#: z ``config.json`` użytkownika serwera bierzemy tylko zalogowane konto
ACCOUNT_KEYS = ("loggedInUsers", "lastLoggedInUser", "logged_in_users", "last_logged_in_user")
#: powyżej tej długości prompt idzie przez plik w katalogu roboczym (limit wiersza poleceń Windows)
MAX_ARG_PROMPT = 20_000
GROUP_TOOLS = {
    "read": {"Read", "Glob", "Grep"},
    "write": {"Write", "Edit"},
    "shell": {"Bash"},
    "url": {"WebFetch", "WebSearch"},
}


def _message(spec: RunSpec) -> str:
    if not spec.system_prompt:
        return spec.prompt
    return f"<instrukcje_agenta>\n{spec.system_prompt}\n</instrukcje_agenta>\n\n{spec.prompt}"


class CopilotParser(LineParser):
    """JSONL Copilot CLI (``assistant.message``, ``tool.execution_*``, ``result``) → zdarzenia XBPM."""

    def __init__(self, spec: RunSpec) -> None:
        self.spec = spec
        self.last_text = ""
        self.started = False
        self.finished = False
        self.turns = 0

    def _session(self, data: dict[str, Any]) -> RuntimeEvent:
        self.started = True
        return RuntimeEvent(
            "session",
            {
                "session_id": self.spec.session_id,
                "model": data.get("selectedModel") or self.spec.model,
                "tools": [],
            },
        )

    def feed(self, line: str) -> list[RuntimeEvent]:
        line = line.strip()
        if not line:
            return []
        try:
            obj = json.loads(line)
        except (ValueError, RecursionError):
            return []
        if not isinstance(obj, dict):
            return []
        kind = str(obj.get("type", ""))
        raw = obj.get("data")
        data: dict[str, Any] = raw if isinstance(raw, dict) else {}
        out: list[RuntimeEvent] = []
        if not self.started:
            out.append(self._session(data if kind == "session.start" else {}))
            if kind == "session.start":
                return out
        if kind == "assistant.message_delta":
            text = str(data.get("deltaContent") or "")
            if text:
                out.append(RuntimeEvent("text_delta", {"text": text}))
        elif kind == "assistant.message":
            self.turns += 1
            text = str(data.get("content") or "")
            if text:
                self.last_text = text
                out.append(RuntimeEvent("text", {"text": text}))
        elif kind in ("assistant.reasoning", "assistant.thinking"):
            text = str(data.get("content") or "")
            if text:
                out.append(RuntimeEvent("thinking", {"text": text}))
        elif kind == "tool.execution_start":
            server, tool = data.get("mcpServerName"), data.get("mcpToolName")
            name = f"mcp__{server}__{tool}" if server and tool else str(data.get("toolName", ""))
            args = data.get("arguments")
            out.append(
                RuntimeEvent(
                    "tool_use",
                    {
                        "id": str(data.get("toolCallId", "")),
                        "name": name,
                        "input": args if isinstance(args, dict) else {},
                    },
                )
            )
        elif kind == "tool.execution_complete":
            result = data.get("result")
            error = data.get("error")
            text = ""
            if isinstance(result, dict):
                text = str(result.get("content") or result.get("detailedContent") or "")
            elif isinstance(result, str):
                text = result
            if not text and isinstance(error, dict):
                text = str(error.get("message") or "")
            out.append(
                RuntimeEvent(
                    "tool_result",
                    {
                        "tool_use_id": str(data.get("toolCallId", "")),
                        "is_error": data.get("success") is False,
                        "text": text
                        if len(text) <= MAX_TOOL_RESULT_CHARS
                        else text[:MAX_TOOL_RESULT_CHARS] + "…",
                    },
                )
            )
        elif kind == "result":
            self.finished = True
            exit_code = obj.get("exitCode", 0)
            usage = obj.get("usage")
            out.append(
                RuntimeEvent(
                    "result",
                    {
                        "subtype": "success" if exit_code == 0 else "error",
                        "is_error": exit_code != 0,
                        "result": self.last_text,
                        "session_id": self.spec.session_id,
                        "cost_usd": None,
                        "num_turns": self.turns,
                        "usage": usage if isinstance(usage, dict) else {},
                        "permission_denials": [],
                    },
                )
            )
        return out

    def final(self) -> RuntimeEvent | None:
        if self.finished or not self.last_text:
            return None
        return RuntimeEvent(
            "result",
            {
                "subtype": "success",
                "is_error": False,
                "result": self.last_text,
                "session_id": self.spec.session_id,
                "cost_usd": None,
                "num_turns": self.turns,
                "usage": {},
                "permission_denials": [],
            },
        )


def build_argv(executable: list[str], spec: RunSpec, prompt: str) -> list[str]:
    argv = [
        *executable,
        # zapis z „=”: prompt zaczynający się od „-” nie zostanie wzięty za opcję
        f"--prompt={prompt}",
        "--output-format",
        "json",
        "--stream",
        "on",
        "--allow-all-tools",
        "--no-ask-user",
        "--no-auto-update",
        "--no-custom-instructions",
        "--no-color",
        "--disable-builtin-mcps",
        "--disable-client-telemetry",
        "--disallow-temp-dir",
        f"--session-id={spec.session_id}",
    ]
    if spec.model:
        argv += ["--model", spec.model]
    if spec.effort:
        argv += ["--reasoning-effort", spec.effort]
    granted = set(spec.builtin_tools)
    for group, names in GROUP_TOOLS.items():
        if not granted & names:
            argv.append(f"--deny-tool={group}")
    if spec.mcp_config_file is not None:
        argv += ["--additional-mcp-config", f"@{spec.mcp_config_file}"]
    for directory in spec.add_dirs:
        argv += ["--add-dir", directory]
    for directory in spec.readonly_dirs:
        # reguła zakazu wygrywa z --allow-all-tools
        argv.append(f"--deny-tool=write({directory.replace(chr(92), '/').rstrip('/')}/**)")
    return argv


def prepare_home(home: Path, user_home: Path) -> None:
    """Własny katalog Copilot CLI dla XBPM (``COPILOT_HOME``).

    Konto przenosimy z ``config.json`` użytkownika serwera (token jest w magazynie systemu, nie w pliku).
    Wszystko inne, co CLI wczytuje przy starcie (``mcp-config.json``, ustawienia z hakami, wtyczki,
    agenci), jest usuwane przed każdym przebiegiem: agent nie podłoży tam serwera ani haka dla następnych.
    """
    home.mkdir(parents=True, exist_ok=True)
    for entry in home.iterdir():
        name = entry.name
        if name in KEEP_IN_HOME or name.startswith("session-store.db") or name.endswith(".lock"):
            continue
        try:
            if entry.is_dir() and not entry.is_symlink():
                shutil.rmtree(entry)
            else:
                entry.unlink()
        except OSError:
            pass  # plik w użyciu przez równoległy przebieg: zostanie usunięty przy następnym
    account: dict[str, Any] = {}
    try:
        text = (user_home / "config.json").read_text(encoding="utf-8")
        data = json.loads(
            "\n".join(ln for ln in text.splitlines() if not ln.lstrip().startswith("//"))
        )
        if isinstance(data, dict):
            account = {k: data[k] for k in ACCOUNT_KEYS if k in data}
    except (OSError, ValueError):
        pass
    target = home / "config.json"
    fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump(account, fh)


class CopilotCliRuntime(ClaudeCliRuntime):
    name = NAME
    label = "Copilot CLI"
    env_prefixes = COPILOT_PREFIXES

    def __init__(
        self,
        executable: list[str],
        env: dict[str, str] | None = None,
        *,
        home: Path | None = None,
        user_home: Path | None = None,
    ) -> None:
        super().__init__(executable, env)
        self.home = home
        self.user_home = user_home

    def environment(self, spec: RunSpec) -> dict[str, str]:
        env = super().environment(spec)
        if self.home is not None:
            env["COPILOT_HOME"] = str(self.home)
        return env

    async def run(self, spec: RunSpec, on_event: EventSink, cancel: asyncio.Event) -> RunOutcome:
        if self.home is not None:
            user_home = self.user_home or Path.home() / ".copilot"
            await asyncio.to_thread(prepare_home, self.home, user_home)
        return await super().run(spec, on_event, cancel)

    def _prompt(self, spec: RunSpec) -> str:
        text = _message(spec)
        if len(text) <= MAX_ARG_PROMPT:
            return text
        spec.workdir.mkdir(parents=True, exist_ok=True)
        (spec.workdir / "zadanie.md").write_text(text, encoding="utf-8")
        return (
            "Wykonaj zadanie opisane w pliku zadanie.md (w katalogu roboczym) i odpowiedz wynikiem."
        )

    def argv(self, spec: RunSpec) -> list[str]:
        return build_argv(self.executable, spec, self._prompt(spec))

    def parser(self, spec: RunSpec) -> LineParser:
        return CopilotParser(spec)

    def stdin_text(self, spec: RunSpec) -> str:
        return ""
