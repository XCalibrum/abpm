# SPDX-License-Identifier: LicenseRef-ABPM
"""Parser strumienia ``claude -p --output-format stream-json --verbose --include-partial-messages``.

Wiersz JSON → zdarzenia ABPM (``RuntimeEvent``). Nieznane typy i pola są pomijane — format CLI
może się zmieniać (ryzyko z planu), a wersja CLI jest zapisywana przy każdym uruchomieniu.
Testy: nagrane strumienie w ``tests/fixtures/*.jsonl``.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, Literal

#: odpowiedzi narzędzi usług (np. dużych systemów) mają kilkanaście KB, a obcięty JSON nie da się odczytać po ścieżce (dane strukturalne kroków)
MAX_TOOL_RESULT_CHARS = 100_000

EventKind = Literal[
    "session", "text_delta", "text", "tool_use", "tool_result", "thinking", "result"
]


@dataclass(frozen=True)
class RuntimeEvent:
    kind: EventKind
    data: dict[str, Any] = field(default_factory=dict)

    @property
    def persistent(self) -> bool:
        """Delty tekstu idą tylko na żywo; reszta jest zapisywana (odtworzenie przebiegu)."""
        return self.kind != "text_delta"


def _tool_result_text(content: Any) -> str:
    if isinstance(content, str):
        text = content
    elif isinstance(content, list):
        text = "\n".join(
            str(c.get("text", ""))
            for c in content
            if isinstance(c, dict) and c.get("type") == "text"
        )
    else:
        text = ""
    return text if len(text) <= MAX_TOOL_RESULT_CHARS else text[:MAX_TOOL_RESULT_CHARS] + "…"


def _from_message(kind: str, message: Any) -> list[RuntimeEvent]:
    out: list[RuntimeEvent] = []
    content = message.get("content") if isinstance(message, dict) else None
    if not isinstance(content, list):
        return out
    for block in content:
        if not isinstance(block, dict):
            continue
        btype = block.get("type")
        if kind == "assistant" and btype == "text" and block.get("text"):
            out.append(RuntimeEvent("text", {"text": str(block["text"])}))
        elif kind == "assistant" and btype == "thinking" and block.get("thinking"):
            out.append(RuntimeEvent("thinking", {"text": str(block["thinking"])}))
        elif kind == "assistant" and btype == "tool_use":
            out.append(
                RuntimeEvent(
                    "tool_use",
                    {
                        "id": str(block.get("id", "")),
                        "name": str(block.get("name", "")),
                        "input": block.get("input") if isinstance(block.get("input"), dict) else {},
                    },
                )
            )
        elif kind == "user" and btype == "tool_result":
            out.append(
                RuntimeEvent(
                    "tool_result",
                    {
                        "tool_use_id": str(block.get("tool_use_id", "")),
                        "is_error": bool(block.get("is_error")),
                        "text": _tool_result_text(block.get("content")),
                    },
                )
            )
    return out


def parse(obj: Any) -> list[RuntimeEvent]:
    """Jeden obiekt strumienia → zdarzenia (zwykle 0 albo 1, wiadomość może dać kilka)."""
    if not isinstance(obj, dict):
        return []
    kind = obj.get("type")
    if obj.get("parent_tool_use_id"):
        return []  # wnętrze podagenta — pokazujemy tylko główny przebieg
    if kind == "system" and obj.get("subtype") == "init":
        raw_servers = obj.get("mcp_servers")
        servers: list[Any] = raw_servers if isinstance(raw_servers, list) else []
        return [
            RuntimeEvent(
                "session",
                {
                    "session_id": obj.get("session_id"),
                    "model": obj.get("model"),
                    "tools": [str(t) for t in obj.get("tools") or []],
                    "mcp_servers": [
                        {"name": s.get("name"), "status": s.get("status")}
                        for s in servers
                        if isinstance(s, dict)
                    ],
                },
            )
        ]
    if kind == "stream_event":
        raw_event = obj.get("event")
        event: dict[str, Any] = raw_event if isinstance(raw_event, dict) else {}
        raw_delta = event.get("delta")
        delta: dict[str, Any] = raw_delta if isinstance(raw_delta, dict) else {}
        if event.get("type") == "content_block_delta" and delta.get("type") == "text_delta":
            return [RuntimeEvent("text_delta", {"text": str(delta.get("text", ""))})]
        return []
    if kind in ("assistant", "user"):
        return _from_message(kind, obj.get("message"))
    if kind == "result":
        return [
            RuntimeEvent(
                "result",
                {
                    "subtype": obj.get("subtype"),
                    "is_error": bool(obj.get("is_error")),
                    "result": str(obj.get("result") or ""),
                    "session_id": obj.get("session_id"),
                    "cost_usd": obj.get("total_cost_usd"),
                    "num_turns": obj.get("num_turns"),
                    "duration_ms": obj.get("duration_ms"),
                    "usage": obj.get("usage") if isinstance(obj.get("usage"), dict) else {},
                    "permission_denials": obj.get("permission_denials") or [],
                },
            )
        ]
    return []


def parse_line(line: str) -> list[RuntimeEvent]:
    line = line.strip()
    if not line:
        return []
    try:
        return parse(json.loads(line))
    except (ValueError, RecursionError):
        return []  # nie-JSON (np. ostrzeżenie CLI) — pomijamy
