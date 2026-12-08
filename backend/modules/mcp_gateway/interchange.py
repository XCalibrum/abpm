# SPDX-License-Identifier: LicenseRef-ABPM
"""Wymiana serwerów MCP w formacie ``mcpServers`` (Claude Desktop, Claude Code ``.mcp.json``, Cursor, VS Code).

``parse`` rozpoznaje warianty wejścia (``mcpServers``, ``servers``, pojedynczy serwer) i zwraca szkice
bez zapisu i bez uruchamiania czegokolwiek. ``render`` buduje plik bez sekretów: wartości ``env`` i nagłówków
są zastępowane placeholderami ``${NAZWA}``, więc plik można bezpiecznie przekazać dalej.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any

from app.core.errors import Issue, ValidationFailed
from modules.mcp_gateway.models import McpServer

MAX_SERVERS = 50
MAX_TEXT = 200_000
PLACEHOLDER = re.compile(r"^\$\{(?:env:)?([A-Za-z_][A-Za-z0-9_]*)\}$")
KNOWN_KEYS = {"type", "command", "args", "env", "url", "headers", "name"}
HTTP_TYPES = {"http", "sse", "streamable-http", "streamableHttp"}


@dataclass
class ServerDraft:
    """Serwer odczytany z pliku. ``env`` z wartością ``None`` = placeholder, wartość do uzupełnienia."""

    name: str
    transport: str
    command: str | None = None
    args: list[str] = field(default_factory=list)
    env: dict[str, str | None] = field(default_factory=dict)
    url: str | None = None
    #: jawny token z nagłówka ``Authorization: Bearer …`` (trafi do nowego poświadczenia, nie do serwera)
    bearer_secret: str | None = None
    #: nazwa z placeholdera ``Bearer ${NAZWA}`` (dopasowywana do istniejących poświadczeń)
    bearer_ref: str | None = None
    warnings: list[str] = field(default_factory=list)

    @property
    def missing_env(self) -> list[str]:
        return sorted(k for k, v in self.env.items() if v is None)


def _bad(message: str, path: str = "") -> ValidationFailed:
    return ValidationFailed("Popraw plik serwerów MCP.", [Issue("mcp.import", message, path)])


def load(text: str) -> Any:
    if len(text) > MAX_TEXT:
        raise _bad("Plik jest zbyt duży.")
    try:
        return json.loads(text)
    except (ValueError, RecursionError):
        raise _bad("To nie jest poprawny JSON.") from None


def _entries(payload: Any) -> list[tuple[str, Any]]:
    if not isinstance(payload, dict):
        raise _bad("Oczekiwano obiektu JSON z kluczem mcpServers.")
    for key in ("mcpServers", "servers"):
        if key in payload:
            servers = payload[key]
            if not isinstance(servers, dict):
                raise _bad(f"Pole {key} musi być obiektem nazwa → serwer.", key)
            return list(servers.items())
    if "command" in payload or "url" in payload:  # pojedynczy serwer (np. ``claude mcp add-json``)
        return [(str(payload.get("name") or "serwer-mcp"), payload)]
    raise _bad("Nie znaleziono serwerów MCP (klucz mcpServers albo servers).")


def placeholder_name(name: str) -> str:
    """Nazwa poświadczenia jako nazwa zmiennej (``Token CRM`` → ``TOKEN_CRM``)."""
    clean = re.sub(r"[^A-Za-z0-9]+", "_", name).strip("_").upper()
    return clean if clean and not clean[0].isdigit() else f"C_{clean}"


def _draft(name: str, raw: Any) -> ServerDraft:
    if not isinstance(raw, dict):
        raise _bad(f"Serwer „{name}” musi być obiektem.", name)
    kind = raw.get("type")
    ignored = sorted(set(raw) - KNOWN_KEYS)
    if raw.get("url") and (kind in HTTP_TYPES or kind is None):
        url = raw["url"]
        if not isinstance(url, str):
            raise _bad(f"Serwer „{name}”: adres musi być tekstem.", f"{name}.url")
        draft = ServerDraft(name=name, transport="http", url=url.strip())
        if kind == "sse":
            draft.warnings.append("Serwer SSE dodany jako HTTP.")
        headers = raw.get("headers") or {}
        if not isinstance(headers, dict):
            raise _bad(f"Serwer „{name}”: nagłówki muszą być obiektem.", f"{name}.headers")
        for key, value in headers.items():
            scheme, _, token = str(value).partition(" ")
            if key.lower() == "authorization" and scheme.lower() == "bearer" and token.strip():
                ref = PLACEHOLDER.match(token.strip())
                if ref:
                    draft.bearer_ref = ref.group(1)
                else:
                    draft.bearer_secret = token.strip()
            else:
                draft.warnings.append(
                    f"Nagłówek {key} pominięty (XBPM dodaje tylko Authorization z poświadczenia)."
                )
    elif raw.get("command") and kind in (None, "stdio"):
        command, args, env = raw["command"], raw.get("args") or [], raw.get("env") or {}
        if not isinstance(command, str):
            raise _bad(f"Serwer „{name}”: polecenie musi być tekstem.", f"{name}.command")
        if not isinstance(args, list) or not all(isinstance(a, (str, int, float)) for a in args):
            raise _bad(f"Serwer „{name}”: args musi być listą tekstów.", f"{name}.args")
        if not isinstance(env, dict):
            raise _bad(f"Serwer „{name}”: env musi być obiektem.", f"{name}.env")
        draft = ServerDraft(
            name=name, transport="stdio", command=command.strip(), args=[str(a) for a in args]
        )
        for key, value in env.items():
            text = "" if value is None else str(value)
            draft.env[str(key)] = None if PLACEHOLDER.match(text.strip()) or not text else text
    else:
        raise _bad(f"Serwer „{name}”: podaj command (stdio) albo url (http).", name)
    if ignored:
        draft.warnings.append("Pominięte pola: " + ", ".join(ignored) + ".")
    return draft


def parse(payload: Any) -> tuple[list[ServerDraft], list[str]]:
    """Szkice serwerów i ostrzeżenia ogólne (np. pominięte ``inputs`` z VS Code)."""
    entries = _entries(payload)
    if len(entries) > MAX_SERVERS:
        raise _bad(f"Za dużo serwerów w pliku (najwięcej {MAX_SERVERS}).")
    notes: list[str] = []
    if isinstance(payload, dict):
        extra = sorted(set(payload) - {"mcpServers", "servers", *KNOWN_KEYS})
        if extra and ("mcpServers" in payload or "servers" in payload):
            notes.append("Pominięte pola pliku: " + ", ".join(extra) + ".")
    drafts: list[ServerDraft] = []
    seen: set[str] = set()
    for name, raw in entries:
        clean = " ".join(str(name).split())
        if clean.lower() in seen:
            raise _bad(f"Nazwa „{clean}” powtarza się w pliku.", clean)
        seen.add(clean.lower())
        drafts.append(_draft(clean, raw))
    return drafts, notes


def render(servers: list[McpServer], credential_names: dict[str, str]) -> dict[str, Any]:
    """Plik ``mcpServers`` bez sekretów. ``credential_names``: id poświadczenia → nazwa."""
    out: dict[str, Any] = {}
    for srv in servers:
        if srv.transport == "http":
            entry: dict[str, Any] = {"type": "http", "url": srv.url}
            cred = credential_names.get(srv.credential_id or "")
            if cred:
                entry["headers"] = {"Authorization": f"Bearer ${{{placeholder_name(cred)}}}"}
        else:
            entry = {"command": srv.command, "args": list(srv.args)}
            if srv.env_sealed:
                entry["env"] = {k: f"${{{k}}}" for k in sorted(srv.env_sealed)}
        out[srv.name] = entry
    return {"mcpServers": out}
