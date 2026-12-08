# SPDX-License-Identifier: LicenseRef-ABPM
"""Wykonawca ``copilot-cli``: GitHub Copilot CLI w trybie nieinteraktywnym (``copilot -p``, strumień JSONL).

Izolacja (słabsza niż w ``claude-cli`` — Copilot CLI nie ma odpowiednika ``--restricted``):
- ``--allow-all-tools`` (wymagane w ``-p``), ale grupy narzędzi spoza wyboru agenta są odrzucane
  przez ``--deny-tool`` (``shell``, ``write``, ``url``, ``read``), a ``--deny-tool`` ma pierwszeństwo;
- serwery MCP wyłącznie z pliku od ABPM (``--additional-mcp-config``) + ``--disable-builtin-mcps``;
  serwery z ``~/.copilot/mcp-config.json`` użytkownika serwera mogą się jednak załadować;
- katalog roboczy uruchomienia, bez ``--allow-all-paths``; bez własnych instrukcji (AGENTS.md).
Rozmowa = ``--session-id`` (to samo polecenie zakłada i wznawia sesję). Prompt systemowy agenta
dopisujemy na początku wiadomości — CLI nie ma flagi ``--append-system-prompt``.
"""

from __future__ import annotations

import json
from typing import Any

from modules.runtime.cli import ClaudeCliRuntime, LineParser, RunSpec
from modules.runtime.stream import MAX_TOOL_RESULT_CHARS, RuntimeEvent

NAME = "copilot-cli"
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
    """JSONL Copilot CLI (``assistant.message``, ``tool.execution_*``, ``result``) → zdarzenia ABPM."""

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
        "-p",
        prompt,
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
    return argv


class CopilotCliRuntime(ClaudeCliRuntime):
    name = NAME
    label = "Copilot CLI"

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
