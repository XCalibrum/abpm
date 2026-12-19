# SPDX-License-Identifier: LicenseRef-ABPM
"""Wykonawca ``cursor-cli``: Cursor CLI (``cursor-agent -p``, strumień ``stream-json``).

Izolacja (słabsza niż w ``claude-cli``, zbliżona do ``copilot-cli``):
- ``--force`` (wymagane w ``-p``), ale grupy narzędzi spoza wyboru agenta są odrzucane regułami ``deny``
  w ``.cursor/cli.json`` katalogu roboczego (``Shell``, ``Write``, ``Read``, ``WebFetch``), a ``deny`` ma
  pierwszeństwo przed ``--force``; ``.cursor`` jest zamknięty dla odczytu i zapisu;
- serwery MCP z pliku ``.cursor/mcp.json`` katalogu roboczego (zawiera przepustkę, więc jest kasowany po
  przebiegu i zamknięty regułą ``Read``) oraz ``--approve-mcps``; globalne ``~/.cursor/mcp.json`` użytkownika
  serwera nadal się ładuje (CLI nie ma flagi ``--strict-mcp-config``);
- katalog roboczy uruchomienia, bez ``--yolo`` poza ``--force``, katalogi wiedzy z zakazem zapisu;
- środowisko tylko z listy dozwolonych (``app.core.child_env``), bez sekretów XBPM.
Rozmowa: CLI nadaje własny identyfikator czatu, więc zapamiętujemy go pod identyfikatorem sesji XBPM
(``<home>/chats``) i wznawiamy przez ``--resume``. Prompt systemowy agenta dopisujemy na początku wiadomości.
"""

from __future__ import annotations

import asyncio
import json
import re
import shutil
from collections.abc import Callable
from pathlib import Path
from typing import Any

from app.core.child_env import CURSOR_PREFIXES
from modules.runtime.cli import ClaudeCliRuntime, EventSink, LineParser, RunOutcome, RunSpec
from modules.runtime.stream import MAX_TOOL_RESULT_CHARS, RuntimeEvent

NAME = "cursor-cli"
#: powyżej tej długości prompt idzie przez plik w katalogu roboczym (limit wiersza poleceń Windows)
MAX_ARG_PROMPT = 20_000
#: pliki, które Cursor czyta z katalogu roboczego jako instrukcje albo haki: podłożone przez agenta znikają
PLANTED = (".cursor", ".cursorrules", "AGENTS.md", "CLAUDE.md")
GROUP_RULES = {
    "read": ({"Read", "Glob", "Grep"}, "Read(**)"),
    "write": ({"Write", "Edit"}, "Write(**)"),
    "shell": ({"Bash"}, "Shell(*)"),
    "url": ({"WebFetch", "WebSearch"}, "WebFetch(*)"),
}
SAFE_ID = re.compile(r"^[A-Za-z0-9-]{8,64}$")
#: nazwa wywołania w zdarzeniu ``tool_call`` (``readToolCall``) → nazwa narzędzia XBPM
TOOL_NAMES = {
    "read": "Read",
    "write": "Write",
    "edit": "Edit",
    "delete": "Write",
    "glob": "Glob",
    "grep": "Grep",
    "ls": "Glob",
    "shell": "Bash",
    "webfetch": "WebFetch",
    "websearch": "WebSearch",
}


def _message(spec: RunSpec) -> str:
    if not spec.system_prompt:
        return spec.prompt
    return f"<instrukcje_agenta>\n{spec.system_prompt}\n</instrukcje_agenta>\n\n{spec.prompt}"


def _clip(text: str) -> str:
    return text if len(text) <= MAX_TOOL_RESULT_CHARS else text[:MAX_TOOL_RESULT_CHARS] + "…"


def _tool_call(call: dict[str, Any]) -> tuple[str, dict[str, Any], dict[str, Any] | None]:
    """Nazwa, argumenty i wynik (jeśli jest) z obiektu ``tool_call`` (jedyny klucz ``<nazwa>ToolCall``)."""
    for key, body in call.items():
        if not isinstance(body, dict):
            continue
        raw_args, raw_result = body.get("args"), body.get("result")
        args: dict[str, Any] = raw_args if isinstance(raw_args, dict) else {}
        result: dict[str, Any] | None = raw_result if isinstance(raw_result, dict) else None
        kind = key[: -len("ToolCall")] if key.endswith("ToolCall") else key
        if kind == "mcp":
            server = args.get("providerIdentifier") or args.get("server")
            tool = args.get("toolName") or args.get("name")
            inner = args.get("args")
            name = f"mcp__{server}__{tool}" if server and tool else "mcp"
            return name, inner if isinstance(inner, dict) else {}, result
        if kind == "function":
            return str(body.get("name") or "function"), args, result
        return TOOL_NAMES.get(kind.lower(), kind), args, result
    return "", {}, None


def _result_text(result: dict[str, Any] | None) -> tuple[str, bool]:
    if not result:
        return "", False
    failed = any(k in result for k in ("error", "rejected", "failure"))
    body = next((v for v in result.values() if v is not None), None)
    if isinstance(body, str):
        return body, failed
    if isinstance(body, dict):
        for key in ("content", "output", "stdout", "message", "error", "result"):
            if isinstance(body.get(key), str) and body[key]:
                return body[key], failed
        return json.dumps(body, ensure_ascii=False), failed
    return "", failed


class CursorParser(LineParser):
    """``stream-json`` Cursor CLI (``system``, ``assistant``, ``tool_call``, ``result``) → zdarzenia XBPM."""

    def __init__(self, spec: RunSpec, on_chat: Callable[[str], None] | None = None) -> None:
        self.spec = spec
        self.on_chat = on_chat
        self.last_text = ""
        self.started = False
        self.finished = False
        self.turns = 0
        self.deltas = False

    def _session(self, obj: dict[str, Any]) -> RuntimeEvent:
        self.started = True
        chat = obj.get("session_id")
        if isinstance(chat, str) and self.on_chat is not None:
            self.on_chat(chat)
        return RuntimeEvent(
            "session",
            {
                "session_id": self.spec.session_id,
                "model": obj.get("model") or self.spec.model,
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
        out: list[RuntimeEvent] = []
        if not self.started:
            out.append(self._session(obj if kind == "system" else {}))
            if kind == "system":
                return out
        if kind == "assistant":
            message = obj.get("message")
            parts = message.get("content") if isinstance(message, dict) else None
            text = "".join(
                str(p.get("text") or "")
                for p in (parts if isinstance(parts, list) else [])
                if isinstance(p, dict) and p.get("type") == "text"
            )
            if not text:
                return out
            if "timestamp_ms" in obj:
                # przyrost: pełna wiadomość przychodzi osobno, bez znacznika czasu
                self.deltas = True
                out.append(RuntimeEvent("text_delta", {"text": text}))
            else:
                self.turns += 1
                self.last_text = text
                out.append(RuntimeEvent("text", {"text": text}))
        elif kind == "thinking":
            text = str(obj.get("text") or "")
            if text and obj.get("subtype") != "completed":
                out.append(RuntimeEvent("thinking", {"text": text}))
        elif kind == "tool_call":
            call = obj.get("tool_call")
            name, args, result = _tool_call(call if isinstance(call, dict) else {})
            call_id = str(obj.get("call_id", ""))
            if obj.get("subtype") == "started":
                out.append(RuntimeEvent("tool_use", {"id": call_id, "name": name, "input": args}))
            elif obj.get("subtype") == "completed":
                text, failed = _result_text(result)
                out.append(
                    RuntimeEvent(
                        "tool_result",
                        {"tool_use_id": call_id, "is_error": failed, "text": _clip(text)},
                    )
                )
        elif kind == "result":
            self.finished = True
            failed = bool(obj.get("is_error")) or obj.get("subtype") not in (None, "success")
            usage = obj.get("usage")
            out.append(
                RuntimeEvent(
                    "result",
                    {
                        "subtype": "error" if failed else "success",
                        "is_error": failed,
                        "result": str(obj.get("result") or self.last_text),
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


def permissions(spec: RunSpec) -> dict[str, list[str]]:
    """Reguły ``deny`` ``.cursor/cli.json``: grupy narzędzi spoza wyboru agenta, katalogi wiedzy, ``.cursor``."""
    granted = set(spec.builtin_tools)
    deny = [rule for names, rule in GROUP_RULES.values() if not granted & names]
    deny += ["Read(.cursor/**)", "Write(.cursor/**)", "Write(AGENTS.md)", "Write(.cursorrules)"]
    for directory in spec.readonly_dirs:
        deny.append(f"Write({directory.replace(chr(92), '/').rstrip('/')}/**)")
    return {"allow": [], "deny": list(dict.fromkeys(deny))}


def build_argv(executable: list[str], spec: RunSpec, prompt: str, chat_id: str | None) -> list[str]:
    argv = [
        *executable,
        "--print",
        "--output-format",
        "stream-json",
        "--stream-partial-output",
        "--force",
        "--trust",
        "--approve-mcps",
    ]
    if spec.model:
        argv += ["--model", spec.model]
    if chat_id:
        argv += ["--resume", chat_id]
    for directory in spec.add_dirs:
        argv += ["--add-dir", directory]
    # po „--” prompt zaczynający się od „-” nie zostanie wzięty za opcję
    return [*argv, "--", prompt]


def clean_workdir(workdir: Path) -> None:
    for name in PLANTED:
        path = workdir / name
        if path.is_symlink() or path.is_file():
            path.unlink(missing_ok=True)
        elif path.is_dir():
            shutil.rmtree(path, ignore_errors=True)


def write_config(workdir: Path, spec: RunSpec) -> Path | None:
    """``.cursor/cli.json`` z regułami i, gdy są serwery MCP, ``.cursor/mcp.json`` (zwraca jego ścieżkę)."""
    folder = workdir / ".cursor"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "cli.json").write_text(
        json.dumps({"permissions": permissions(spec)}), encoding="utf-8"
    )
    if spec.mcp_config_file is None:
        return None
    target = folder / "mcp.json"
    target.write_text(spec.mcp_config_file.read_text(encoding="utf-8"), encoding="utf-8")
    return target


class CursorCliRuntime(ClaudeCliRuntime):
    name = NAME
    label = "Cursor CLI"
    env_prefixes = CURSOR_PREFIXES

    def __init__(
        self,
        executable: list[str],
        env: dict[str, str] | None = None,
        *,
        home: Path | None = None,
    ) -> None:
        super().__init__(executable, env)
        self.home = home
        self._chat: dict[str, str | None] = {}

    def _chat_file(self, session_id: str) -> Path | None:
        if self.home is None or not SAFE_ID.match(session_id):
            return None
        return self.home / "chats" / session_id

    def _remember(self, session_id: str, chat: str) -> None:
        path = self._chat_file(session_id)
        if path is None or not SAFE_ID.match(chat):
            return
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(chat, encoding="utf-8")
        except OSError:
            pass

    def _recall(self, session_id: str) -> str | None:
        path = self._chat_file(session_id)
        try:
            chat = path.read_text(encoding="utf-8").strip() if path else ""
        except OSError:
            return None
        return chat if SAFE_ID.match(chat) else None

    async def run(self, spec: RunSpec, on_event: EventSink, cancel: asyncio.Event) -> RunOutcome:
        spec.workdir.mkdir(parents=True, exist_ok=True)
        await asyncio.to_thread(clean_workdir, spec.workdir)
        self._chat[spec.session_id] = self._recall(spec.session_id) if spec.resume else None
        secret = await asyncio.to_thread(write_config, spec.workdir, spec)
        try:
            return await super().run(spec, on_event, cancel)
        finally:
            if secret is not None:
                secret.unlink(missing_ok=True)
            self._chat.pop(spec.session_id, None)

    def _prompt(self, spec: RunSpec) -> str:
        text = _message(spec)
        if len(text) <= MAX_ARG_PROMPT:
            return text
        (spec.workdir / "zadanie.md").write_text(text, encoding="utf-8")
        return (
            "Wykonaj zadanie opisane w pliku zadanie.md (w katalogu roboczym) i odpowiedz wynikiem."
        )

    def argv(self, spec: RunSpec) -> list[str]:
        return build_argv(
            self.executable, spec, self._prompt(spec), self._chat.get(spec.session_id)
        )

    def parser(self, spec: RunSpec) -> LineParser:
        return CursorParser(spec, lambda chat: self._remember(spec.session_id, chat))

    def stdin_text(self, spec: RunSpec) -> str:
        return ""
