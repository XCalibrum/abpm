# SPDX-License-Identifier: LicenseRef-ABPM
"""Proces roboczy wykonawcy ``openai-compatible``: OpenHands SDK jako pętla agenta.

Uruchamiany Pythonem z ``backend/.venv-openhands`` (nie importuje nic z ``app`` ani ``modules``)::

    python worker.py <plik-zadania.json>   # prompt na stdin

Plik zadania (``<data_dir>/run-secrets/``, poza katalogiem roboczym, usuwany przez XBPM po przebiegu)::

    {"model": "qwen3", "base_url": "http://localhost:11434/v1", "api_key": "...",
     "system_prompt": "...", "workdir": "...", "add_dirs": ["..."],
     "tools": ["terminal", "file_editor", "task_tracker"],
     "mcp_servers": {"abpm": {"type": "http", "url": "...", "headers": {...}},
                     "fs": {"type": "stdio", "command": "...", "args": [], "env": {}}},
     "allowed_tools": ["mcp__abpm__x", ...], "session_id": "<uuid>", "resume": false,
     "sessions_dir": "...", "max_iterations": 50, "stream": true,
     "reasoning_effort": "low|medium|high|xhigh|max" albo null, "context_size": 32768 albo null}

Wyjście: jedna linia JSON na zdarzenie ``{"kind": ..., "data": {...}}`` w kształcie zdarzeń XBPM
(``session``, ``text_delta``, ``text``, ``thinking``, ``tool_use``, ``tool_result``, ``result``).
Logi SDK idą na stderr. Błąd = ``result`` z ``is_error`` i komunikatem po polsku, bez sekretów
i bez śladu stosu. Przerwanie: SIGTERM/SIGBREAK prosi rozmowę o pauzę, twarde zabicie drzewa
procesów (polecenie powłoki w toku) zostaje po stronie XBPM.
"""

from __future__ import annotations

import json
import os
import re
import signal
import sys
import threading
import traceback
import uuid
from collections.abc import Callable
from pathlib import Path
from typing import IO, Any

MAX_TOOL_RESULT_CHARS = 100_000
DEFAULT_MAX_ITERATIONS = 50
DEFAULT_RETRIES = 2
DEFAULT_REQUEST_TIMEOUT = 300
TOOL_NAMES = {"terminal", "file_editor", "glob", "grep", "task_tracker"}
#: narzędzia sterujące SDK, nie pokazujemy ich jako wywołań
CONTROL_TOOLS = {"finish", "think"}


class Emitter:
    """Linie JSON na wskazany strumień (oryginalny stdout procesu), bezpieczne między wątkami."""

    def __init__(self, out: IO[str]) -> None:
        self.out = out
        self.lock = threading.Lock()

    def __call__(self, kind: str, data: dict[str, Any]) -> None:
        line = json.dumps({"kind": kind, "data": data}, ensure_ascii=False, default=str)
        with self.lock:
            self.out.write(line + "\n")
            self.out.flush()


def _clip(text: str) -> str:
    return text if len(text) <= MAX_TOOL_RESULT_CHARS else text[:MAX_TOOL_RESULT_CHARS] + "…"


def sdk_mcp_config(servers: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Serwery z konfiguracji XBPM (``type`` http/stdio) → mapa serwerów SDK (bez ``mcpServers``)."""
    out: dict[str, dict[str, Any]] = {}
    for name, cfg in servers.items():
        if not isinstance(cfg, dict):
            continue
        if cfg.get("url"):
            entry: dict[str, Any] = {"url": str(cfg["url"])}
            if cfg.get("headers"):
                entry["headers"] = {str(k): str(v) for k, v in cfg["headers"].items()}
            out[name] = entry
        elif cfg.get("command"):
            entry = {
                "command": str(cfg["command"]),
                "args": [str(a) for a in cfg.get("args") or []],
            }
            if cfg.get("env"):
                entry["env"] = {str(k): str(v) for k, v in cfg["env"].items()}
            out[name] = entry
    return out


def abpm_tool_name(name: str, servers: list[str], builtin: set[str]) -> str:
    """Nazwa narzędzia SDK → nazwa XBPM (``mcp__<serwer>__<narzędzie>`` jak w Claude CLI).

    SDK przy jednym serwerze MCP daje nazwę narzędzia bez zmian, przy kilku ``<serwer>_<narzędzie>``.
    """
    if name in builtin or not servers:
        return name
    if len(servers) == 1:
        return f"mcp__{servers[0]}__{name}"
    for server in sorted(servers, key=len, reverse=True):
        if name.startswith(f"{server}_"):
            return f"mcp__{server}__{name[len(server) + 1 :]}"
    return name


def _text_of(content: Any) -> str:
    parts = []
    for block in content or []:
        text = getattr(block, "text", None)
        if isinstance(text, str):
            parts.append(text)
    return "\n".join(parts)


def _args(raw: str) -> dict[str, Any]:
    try:
        value = json.loads(raw or "{}")
    except ValueError:
        return {}
    return value if isinstance(value, dict) else {}


class EventMapper:
    """Zdarzenia SDK (po nazwie klasy, bez importu SDK) → zdarzenia XBPM."""

    def __init__(self, emit: Callable[[str, dict[str, Any]], None], servers: list[str]) -> None:
        self.emit = emit
        self.servers = servers
        self.builtin = TOOL_NAMES | CONTROL_TOOLS
        self.last_text = ""
        self.responses: set[str] = set()
        self.error: str | None = None
        self.error_code: str | None = None
        self.streamed = False

    @property
    def turns(self) -> int:
        return len(self.responses)

    def on_token(self, chunk: Any) -> None:
        for choice in getattr(chunk, "choices", None) or []:
            delta = getattr(choice, "delta", None)
            text = getattr(delta, "content", None) if delta is not None else None
            if isinstance(text, str) and text:
                self.streamed = True
                self.emit("text_delta", {"text": text})

    def _thinking(self, text: Any) -> None:
        if isinstance(text, str) and text.strip():
            self.emit("thinking", {"text": text})

    def on_event(self, event: Any) -> None:
        kind = type(event).__name__
        if kind == "MessageEvent" and getattr(event, "source", "") == "agent":
            message = event.llm_message
            self.responses.add(str(getattr(event, "llm_response_id", None) or id(event)))
            self._thinking(getattr(message, "reasoning_content", None))
            text = _text_of(message.content)
            if text:
                self.last_text = text
                self.emit("text", {"text": text})
        elif kind == "ActionEvent":
            self.responses.add(str(event.llm_response_id))
            if event.tool_name == "finish":
                message = getattr(event.action, "message", "") if event.action else ""
                if message:
                    self.last_text = str(message)
                    self.emit("text", {"text": self.last_text})
                return
            if event.tool_name in CONTROL_TOOLS:
                return
            self._thinking(event.reasoning_content)
            self._thinking(_text_of(event.thought))
            self.emit(
                "tool_use",
                {
                    "id": str(event.tool_call_id),
                    "name": abpm_tool_name(event.tool_name, self.servers, self.builtin),
                    "input": _args(event.tool_call.arguments),
                },
            )
        elif kind in ("ObservationEvent", "AgentErrorEvent", "UserRejectObservation"):
            if event.tool_name in CONTROL_TOOLS:
                return
            if kind == "ObservationEvent":
                observation = event.observation
                text = str(getattr(observation, "text", "") or _text_of(observation.content))
                is_error = bool(getattr(observation, "is_error", False))
            elif kind == "AgentErrorEvent":
                text, is_error = str(event.error), True
            else:
                text, is_error = f"Odrzucone: {event.rejection_reason}", True
            self.emit(
                "tool_result",
                {"tool_use_id": str(event.tool_call_id), "is_error": is_error, "text": _clip(text)},
            )
        elif kind == "ConversationErrorEvent":
            self.error_code = str(event.code)
            self.error = friendly_code(self.error_code, str(event.detail))


def friendly_code(code: str, detail: str) -> str:
    if code == "MaxIterationsReached":
        return "Agent przekroczył limit kroków. Zwiększ limit w Ustawieniach albo uprość zadanie."
    if code == "LLMAuthenticationError":
        return "Dostawca odrzucił klucz API. Sprawdź poświadczenie w Ustawieniach."
    if code == "LLMBadRequestError":
        return bad_request_message(detail)
    return f"Rozmowa z modelem zakończyła się błędem ({code})."


def bad_request_message(detail: str) -> str:
    """Odrzucone zapytanie (400): powód od dostawcy, a dla modelu bez narzędzi także wskazówka."""
    match = re.search(r'"message"\s*:\s*"([^"]{1,300})', detail) or re.search(
        r"([^\n:]{0,120}does not support tools[^\n\"]{0,40})", detail
    )
    reason = (match.group(1) if match else "").strip()
    if "does not support tools" in detail:
        return (
            "Ten model nie obsługuje narzędzi, a agent ich potrzebuje. "
            "Wybierz model z obsługą narzędzi albo wyłącz narzędzia agenta."
        )
    return f"Dostawca odrzucił zapytanie. {reason}".strip()


def friendly_error(exc: BaseException) -> str:
    """Wyjątek (także opakowany w ``ConversationRunError``) → komunikat po polsku bez sekretów."""
    original = getattr(exc, "original_exception", None) or exc
    name = type(original).__name__
    if "Authentication" in name:
        return "Dostawca odrzucił klucz API. Sprawdź poświadczenie w Ustawieniach."
    if "NotFound" in name:
        return "Nie znaleziono modelu lub adresu API. Sprawdź adres i nazwę modelu w Ustawieniach."
    if "RateLimit" in name:
        return "Dostawca ogranicza liczbę zapytań albo skończył się limit konta."
    if "Connection" in name or "Timeout" in name:
        return f"Brak połączenia z dostawcą modelu ({name}). Sprawdź adres API w Ustawieniach."
    if "Budget" in name:
        return "Agent przekroczył budżet kosztu przebiegu."
    return f"Wykonawca OpenHands zakończył się błędem ({name})."


def conversation_uuid(session_id: str) -> uuid.UUID:
    try:
        return uuid.UUID(session_id)
    except ValueError:
        return uuid.uuid5(uuid.NAMESPACE_URL, f"abpm:{session_id}")


def result_data(
    mapper: EventMapper,
    session_id: str,
    *,
    error: str | None,
    cost: float | None,
    usage: dict[str, Any],
) -> dict[str, Any]:
    return {
        "subtype": "error" if error else "success",
        "is_error": bool(error),
        "result": error or mapper.last_text,
        "session_id": session_id,
        # LiteLLM bez cennika modelu (lokalne serwery) liczy 0.0: to brak kosztu, nie darmowy przebieg
        "cost_usd": cost if cost else None,
        "num_turns": mapper.turns,
        "usage": usage,
        "permission_denials": [],
    }


def _usage(metrics: Any) -> dict[str, Any]:
    usage = getattr(metrics, "accumulated_token_usage", None)
    if usage is None:
        return {}
    return {
        "input_tokens": int(getattr(usage, "prompt_tokens", 0) or 0),
        "output_tokens": int(getattr(usage, "completion_tokens", 0) or 0),
        "cache_read_input_tokens": int(getattr(usage, "cache_read_tokens", 0) or 0),
    }


def _snapshot(conversation: Any) -> tuple[float, dict[str, int]]:
    """Koszt i tokeny rozmowy w tej chwili (brak metryk = zera)."""
    try:
        metrics = conversation.conversation_stats.get_combined_metrics()
        return float(metrics.accumulated_cost or 0), _usage(metrics)
    except Exception:
        return 0.0, {}


def build_tools(names: list[str], job: dict[str, Any]) -> list[Any]:
    """Narzędzia SDK. Plikowe idą przez straż ścieżek (``guard.py``) pod tymi samymi nazwami."""
    import guard  # rejestruje abpm_file_editor, abpm_glob, abpm_grep
    from openhands.sdk import Tool

    roots = {
        "workdir": str(job["workdir"]),
        "read_dirs": [str(d) for d in job.get("add_dirs") or []],
        "writable": bool(job.get("writable")),
        "write_dirs": [str(d) for d in job.get("write_dirs") or []],
    }
    tools: list[Any] = []
    for registered, name in guard.REGISTERED.items():
        if name in names:
            tools.append(Tool(name=registered, params=roots))
    if "terminal" in names:
        from openhands.tools.terminal import TerminalTool

        tools.append(Tool(name=TerminalTool.name))
    if "task_tracker" in names:
        from openhands.tools.task_tracker import TaskTrackerTool

        tools.append(Tool(name=TaskTrackerTool.name))
    return tools


def tool_filter(allowed: list[str], servers: list[str], builtin: list[str]) -> str | None:
    """Dozwolone narzędzia XBPM (``mcp__<serwer>[__<narzędzie>]``) → ``filter_tools_regex`` SDK.

    Narzędzia spoza listy w ogóle nie trafiają do modelu (jak ``--allowedTools`` w Claude CLI).
    """
    if not servers:
        return None
    patterns = [re.escape(n) for n in [*builtin, *sorted(CONTROL_TOOLS)]]
    for entry in allowed:
        parts = entry.split("__", 2)
        if len(parts) < 2 or parts[0] != "mcp" or parts[1] not in servers:
            continue
        prefix = "" if len(servers) == 1 else re.escape(parts[1]) + "_"
        patterns.append(prefix + (re.escape(parts[2]) if len(parts) == 3 else ".*"))
    return "^(?:" + "|".join(patterns) + ")$"


def system_suffix(job: dict[str, Any]) -> str | None:
    text = str(job.get("system_prompt") or "")
    writable = {str(d) for d in job.get("write_dirs") or []}
    dirs = [str(d) for d in job.get("add_dirs") or [] if str(d) not in writable]
    if dirs:
        lines = "\n".join(f"- {d}" for d in dirs)
        text += f"\n\nKatalogi wiedzy (tylko do odczytu, czytaj je narzędziami plikowymi):\n{lines}"
    return text or None


def llm_options(job: dict[str, Any]) -> dict[str, Any]:
    """Model, adres i wysiłek dla ``LLM``. Rozmiar kontekstu przyjmuje tylko natywne API Ollama,
    więc z nim idziemy przez ``ollama_chat`` zamiast ``/v1``."""
    effort = job.get("reasoning_effort")
    base_url = str(job.get("base_url") or "")
    if job.get("context_size"):
        return {
            "model": f"ollama_chat/{job['model']}",
            "base_url": base_url.rstrip("/").removesuffix("/v1") or None,
            "litellm_extra_body": {"think": effort} if effort else {},
        }
    return {
        "model": f"openai/{job['model']}",
        "base_url": base_url or None,
        "litellm_extra_body": {"reasoning_effort": effort} if effort else {},
    }


def run(job: dict[str, Any], prompt: str, emit: Callable[[str, dict[str, Any]], None]) -> int:
    """Jeden przebieg agenta. Zwraca kod wyjścia (0 = sukces)."""
    from openhands.sdk import LLM, Agent, AgentContext, Conversation

    session_id = str(job["session_id"])
    servers = sdk_mcp_config(job.get("mcp_servers") or {})
    mapper = EventMapper(emit, list(servers))
    tool_names = [t for t in job.get("tools") or [] if t in TOOL_NAMES]
    emit(
        "session",
        {
            "session_id": session_id,
            "model": job.get("model"),
            "tools": tool_names,
            "mcp_servers": [{"name": name, "status": "configured"} for name in servers],
        },
    )
    conversation = None
    error: str | None = None
    before: tuple[float, dict[str, int]] = (0.0, {})
    try:
        if job.get("context_size"):
            import litellm

            # konfiguracja klasy LiteLLM trafia do ``options`` każdego zapytania tego procesu
            litellm.OllamaChatConfig(num_ctx=int(job["context_size"]))
        llm = LLM(
            **llm_options(job),
            api_key=job.get("api_key") or "none",
            extra_headers=job.get("extra_headers") or None,
            stream=bool(job.get("stream", True)),
            usage_id="agent",
            # domyślnie SDK ponawia 5 razy z czekaniem do kilku minut, limit przebiegu pilnuje XBPM
            num_retries=int(job.get("num_retries", DEFAULT_RETRIES)),
            retry_min_wait=2,
            retry_max_wait=15,
            timeout=int(job.get("request_timeout") or DEFAULT_REQUEST_TIMEOUT),
        )
        context = AgentContext(
            system_message_suffix=system_suffix(job),
            load_user_skills=False,
            load_public_skills=False,
            load_project_skills=False,
        )
        agent = Agent(
            llm=llm,
            tools=build_tools(tool_names, job),
            mcp_config=servers,
            filter_tools_regex=tool_filter(
                [str(a) for a in job.get("allowed_tools") or []], list(servers), tool_names
            ),
            agent_context=context,
        )
        sessions_dir = Path(job["sessions_dir"])
        sessions_dir.mkdir(parents=True, exist_ok=True)
        conversation = Conversation(
            agent=agent,
            workspace=str(job["workdir"]),
            persistence_dir=str(sessions_dir),
            conversation_id=conversation_uuid(session_id),
            callbacks=[mapper.on_event],
            token_callbacks=[mapper.on_token],
            max_iteration_per_run=int(job.get("max_iterations") or DEFAULT_MAX_ITERATIONS),
            visualizer=None,
        )
        _on_interrupt(conversation)
        before = _snapshot(conversation)
        conversation.send_message(prompt)
        conversation.run()
        error = mapper.error
    except Exception as exc:
        traceback.print_exc(file=sys.stderr)  # diagnostyka w ogonie stderr, nie w wyniku
        error = mapper.error or friendly_error(exc)
    cost: float | None = None
    usage: dict[str, Any] = {}
    if conversation is not None:
        # metryki SDK sumują całą rozmowę, przebieg XBPM liczy tylko swoją część
        after = _snapshot(conversation)
        cost = (after[0] - before[0]) or None
        usage = {k: max(v - before[1].get(k, 0), 0) for k, v in after[1].items()}
    emit("result", result_data(mapper, session_id, error=error, cost=cost, usage=usage))
    if conversation is not None:
        try:
            conversation.close()  # zamyka sesję powłoki i klientów MCP, inaczej trzymają potoki
        except Exception:  # noqa: S110 — wynik już wysłany
            pass
    return 1 if error else 0


def _on_interrupt(conversation: Any) -> None:
    def handler(signum: int, frame: Any) -> None:
        threading.Thread(target=conversation.pause, daemon=True).start()

    for name in ("SIGTERM", "SIGBREAK", "SIGINT"):
        sig = getattr(signal, name, None)
        if sig is not None and threading.current_thread() is threading.main_thread():
            signal.signal(sig, handler)


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        sys.stderr.write("Użycie: worker.py <plik-zadania.json> (prompt na stdin)\n")
        return 2
    os.environ.setdefault("OPENHANDS_SUPPRESS_BANNER", "1")
    # zdarzenia na oryginalny stdout, wszystko inne (baner, logi, ostrzeżenia SDK) na stderr
    sys.stdout.flush()
    out = os.fdopen(os.dup(1), "w", encoding="utf-8", newline="\n")
    os.dup2(2, 1)
    sys.stdout = sys.stderr
    emit = Emitter(out)
    try:
        job = json.loads(Path(argv[1]).read_text(encoding="utf-8"))
        if not isinstance(job, dict):
            raise ValueError("job")
        prompt = sys.stdin.buffer.read().decode("utf-8", "replace")
    except (OSError, ValueError):
        emit(
            "result",
            {"subtype": "error", "is_error": True, "result": "Nieczytelny plik zadania OpenHands."},
        )
        return 2
    return run(job, prompt, emit)


if __name__ == "__main__":
    sys.exit(main(sys.argv))
