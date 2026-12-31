# SPDX-License-Identifier: LicenseRef-ABPM
"""Serwer MCP XBPM (JSON-RPC 2.0 przez HTTP): narzędzia usług i wbudowane narzędzia XBPM.

Źródło: xbpm ``modules/mcp/server.py`` (``handle``, ``_error``, kody błędów, limity, maskowanie
wyniku). Zmiany: uwierzytelnienie przepustką uruchomienia (nie sesją użytkownika), narzędzia
z katalogu usług (A07), rejestr narzędzi wbudowanych wstrzykiwany z ``app/wiring.py``.

Bezpieczeństwo: agent widzi i woła WYŁĄCZNIE narzędzia z przepustki; sekret usługi dokłada
``ServiceGateway`` po stronie XBPM (agent go nie zna); każde wywołanie jest audytowane.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core import world
from app.core.errors import DomainError
from app.core.redaction import is_truthy_flag, redact
from app.version import VERSION
from modules.mcp_gateway import observe
from modules.mcp_gateway.catalog import ToolInfo, tools_for
from modules.mcp_gateway.grants import Grant
from modules.services import ServiceGateway, held_message

SUPPORTED_VERSIONS = ("2025-06-18", "2025-03-26", "2024-11-05")
MAX_RESULT_CHARS = 100_000
MAX_ARGUMENT_CHARS = 200_000
#: od tej wielkości wynik usługi dostają też odbiorcy pełnej odpowiedzi (CLI bywa ciaśniejsze niż limit bramki)
KEEP_OVER = 20_000
#: ``(grant, nazwa narzędzia, argumenty, pełny tekst)``: rejestrowane w ``app/wiring.py``
RESULT_KEEPERS: list[Callable[[Grant, str, dict[str, Any], str], Awaitable[None]]] = []
log = logging.getLogger(__name__)

PARSE_ERROR, INVALID_REQUEST, METHOD_NOT_FOUND, INVALID_PARAMS = -32700, -32600, -32601, -32602


class McpError(Exception):
    def __init__(self, code: int, message: str) -> None:
        super().__init__(message)
        self.code, self.message = code, message


BuiltinHandler = Callable[[Grant, dict[str, Any]], Awaitable[Any]]


@dataclass(frozen=True)
class RichResult:
    """Wynik narzędzia wbudowanego z obrazem: wartość jak zwykle (tekst/JSON) i obrazy do obejrzenia przez model.

    ``images`` to pary (typ zawartości, dane w base64)."""

    value: Any
    images: tuple[tuple[str, str], ...] = ()


@dataclass(frozen=True)
class BuiltinTool:
    """Narzędzie wbudowane XBPM (np. ``memory_search`` z A12) — rejestrowane w ``app/wiring.py``."""

    name: str
    description: str
    input_schema: dict[str, Any]
    handler: BuiltinHandler
    read_only: bool = True
    #: przyznane przez dostawcę dla tej przepustki (narzędzia serwerów dodatków), a nie nazwą w przepustce
    granted: bool = False
    #: usuwa coś: w przebiegu z obcą treścią nie działa sam, tylko czeka na decyzję człowieka (A46). Każde nowe
    #: narzędzie usuwające musi to ustawić
    destructive: bool = False
    #: ``(przepustka, argumenty)`` → nazwa usuwanej rzeczy dla człowieka i jej wersja. ``DomainError``, gdy usunięcie
    #: i tak by się nie udało
    describe: Callable[[Grant, dict[str, Any]], Awaitable[tuple[str, str]]] | None = None

    def mcp(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "inputSchema": self.input_schema,
            "annotations": {"readOnlyHint": self.read_only},
        }


@dataclass
class Context:
    session: AsyncSession
    grant: Grant
    services: ServiceGateway
    builtins: dict[str, BuiltinTool]


def _check_args(schema: dict[str, Any], args: Any) -> dict[str, Any]:
    if not isinstance(args, dict):
        raise McpError(INVALID_PARAMS, "Argumenty muszą być obiektem.")
    if len(json.dumps(args, default=str)) > MAX_ARGUMENT_CHARS:
        raise McpError(INVALID_PARAMS, "Argumenty są zbyt duże.")
    props = schema.get("properties", {})
    for name in schema.get("required", []):
        if args.get(name) in (None, ""):
            raise McpError(INVALID_PARAMS, f"Brak wymaganego argumentu „{name}”.")
    unknown = [n for n in args if n not in props]
    if unknown and schema.get("additionalProperties") is False:
        raise McpError(INVALID_PARAMS, f"Nieznany argument „{unknown[0]}”.")
    return args


def _full_text(value: Any) -> str:
    return (
        value
        if isinstance(value, str)
        else json.dumps(redact(value), ensure_ascii=False, default=str)
    )


async def _keep(grant: Grant, name: str, arguments: Any, value: Any) -> None:
    """Pełna odpowiedź usługi przed obcięciem dla agenta. Błąd odbiorcy nie zmienia wyniku narzędzia."""
    text = _full_text(value)
    if len(text) <= KEEP_OVER:
        return
    for keep in RESULT_KEEPERS:
        try:
            await keep(grant, name, arguments or {}, text)
        except Exception:
            log.warning("Pełna odpowiedź %s nie została zachowana", name, exc_info=True)


def _text_result(value: Any, *, is_error: bool) -> dict[str, Any]:
    text = _full_text(value)
    if len(text) > MAX_RESULT_CHARS:
        text = text[:MAX_RESULT_CHARS] + "…(obcięto)"
    return {"content": [{"type": "text", "text": text}], "isError": is_error}


async def _service_tools(ctx: Context) -> list[ToolInfo]:
    return await tools_for(
        ctx.session,
        sorted(ctx.grant.tools, key=lambda r: (r.service_id, r.operation, r.environment)),
    )


async def tools_listing(ctx: Context) -> list[dict[str, Any]]:
    out = [t.mcp() for t in await _service_tools(ctx)]
    out += [
        b.mcp()
        for name, b in sorted(ctx.builtins.items())
        if b.granted or name in ctx.grant.builtins
    ]
    return out


async def call_tool(ctx: Context, name: str, arguments: Any) -> dict[str, Any]:
    world.forbid("mcp.call_tool", "Bliźniak nie uruchamia narzędzi agentów.")
    builtin = ctx.builtins.get(name)
    if builtin is not None and (builtin.granted or name in ctx.grant.builtins):
        args = _check_args(builtin.input_schema, arguments or {})
        if refusal := await observe.before(ctx, builtin, args):
            return _text_result(refusal, is_error=True)
        try:
            value = await builtin.handler(ctx.grant, args)
            if withheld := await observe.after(ctx, builtin, value, args):
                return _text_result(withheld, is_error=True)
            if isinstance(value, RichResult):
                result = _text_result(value.value, is_error=False)
                result["content"] += [
                    {"type": "image", "data": data, "mimeType": mime} for mime, data in value.images
                ]
                return result
            return _text_result(value, is_error=False)
        except DomainError as exc:
            return _text_result(exc.message, is_error=True)
    tool = next((t for t in await _service_tools(ctx) if t.name == name), None)
    if tool is None:
        raise McpError(INVALID_PARAMS, f"Nieznane narzędzie: {name}.")
    args = _check_args(tool.input_schema, arguments or {})
    who: dict[str, Any] = {
        "actor_type": "agent",
        "actor_id": ctx.grant.agent_id,
        "run_id": ctx.grant.run_id,
    }
    ref = tool.ref
    if refusal := await observe.before(ctx, tool, args):
        return _text_result(refusal, is_error=True)
    try:
        if tool.fresh_arg is None:
            result = await ctx.services.call(
                ref.service_id, ref.operation, args, environment=ref.environment, **who
            )
        else:  # operacja z czasem ważności (A44)
            args = dict(args)
            fresh = is_truthy_flag(args.pop(tool.fresh_arg, None))
            result = await ctx.services.read(
                ref.service_id,
                ref.operation,
                args,
                fresh=fresh,
                environment=ref.environment,
                **who,
            )
    except DomainError as exc:
        # komunikat ludzki trafia do agenta, by mógł poprawić argumenty albo zgłosić problem
        return _text_result(exc.message, is_error=True)
    if held := result.get("held"):  # poczekalnia (A41): nic jeszcze nie wyszło
        return _text_result(
            {"status": "held", "held": held, "message": held_message(held)}, is_error=False
        )
    if withheld := await observe.after(ctx, tool, result):
        return _text_result(withheld, is_error=True)
    flag = {"mock": True, "mock_example": result.get("mock_example")} if result.get("mock") else {}
    if "trace" in result:  # wynik ze śladu, a nie z wywołania usługi
        flag["trace"] = result["trace"]
    if not result["ok"]:
        return _text_result(
            {"status": result["status"], **flag, "error": result["body"]}, is_error=True
        )
    payload = {"status": result["status"], **flag, "data": result["body"]}
    await _keep(ctx.grant, name, arguments, payload)
    return _text_result(payload, is_error=False)


def negotiate(requested: Any) -> str:
    return requested if requested in SUPPORTED_VERSIONS else SUPPORTED_VERSIONS[0]


async def handle(ctx: Context, message: Any) -> dict[str, Any] | None:
    """Obsługa jednej wiadomości JSON-RPC. Powiadomienia (bez ``id``) nie dają odpowiedzi."""
    if not isinstance(message, dict) or message.get("jsonrpc") != "2.0" or "method" not in message:
        return error(None, INVALID_REQUEST, "Niepoprawne żądanie JSON-RPC.")
    if "id" not in message:
        return None
    msg_id = message.get("id")
    method = message["method"]
    params = message.get("params") or {}
    try:
        if method == "initialize":
            result: Any = {
                "protocolVersion": negotiate(
                    params.get("protocolVersion") if isinstance(params, dict) else None
                ),
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": {"name": "abpm", "version": VERSION},
            }
        elif method == "ping":
            result = {}
        elif method == "tools/list":
            result = {"tools": await tools_listing(ctx)}
        elif method == "tools/call":
            if not isinstance(params, dict) or not isinstance(params.get("name"), str):
                raise McpError(INVALID_PARAMS, "Brak nazwy narzędzia.")
            result = await call_tool(ctx, params["name"], params.get("arguments"))
        else:
            raise McpError(METHOD_NOT_FOUND, f"Nieobsługiwana metoda: {method}.")
        return {"jsonrpc": "2.0", "id": msg_id, "result": result}
    except McpError as exc:
        return error(msg_id, exc.code, exc.message)


def error(msg_id: Any, code: int, message: str) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": msg_id, "error": {"code": code, "message": message}}
