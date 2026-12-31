# SPDX-License-Identifier: LicenseRef-ABPM
"""Zewnętrzne serwery MCP: rejestr, wykrywanie narzędzi (HTTP i stdio), konfiguracja dla Claude CLI.

Źródło: xbpm ``modules/mcp/client.py`` (``rpc``, ``discover_tools``, ``parse_tools``, limity).
Nowe: transport stdio (polecenie na serwerze XBPM), zaszyfrowane zmienne środowiskowe,
``client_config`` — wpis ``mcpServers`` do ``claude --mcp-config`` (A09).

Uwaga: serwer stdio to program uruchamiany na serwerze XBPM. Dodaje go i zmienia jego polecenie tylko osoba
z ``server.execute`` (administrator), ``mcp.manage`` wystarcza do serwerów HTTP. Każda zmiana jest audytowana.
"""

from __future__ import annotations

import asyncio
import ipaddress
import json
import queue
import re
import shutil
import subprocess
import threading
from typing import Any
from urllib.parse import urlsplit

import httpx
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import crypto, world
from app.core.child_env import child_env
from app.core.db import utcnow
from app.core.errors import Conflict, DomainError, Forbidden, Issue, NotFound, ValidationFailed
from app.core.outbound import HttpFactory, OutboundDenied
from app.core.redaction import mask_url, redact
from app.version import VERSION
from modules import audit
from modules.credentials import Credential, UsageRef
from modules.identity import Folder, Permission, Principal, access
from modules.identity import library as shared
from modules.mcp_gateway.models import McpServer
from modules.services import SIGV4, ServiceGateway, SigV4Auth

CLIENT_VERSION = "2025-03-26"
#: serwer obsługiwany przez dodatek wewnątrz XBPM: ``command`` to dodatek, ``args`` to element. Zakłada go i zmienia
#: tylko dodatek, a CLI nigdy go nie uruchamia
ADDON = "addon"
ADDON_MANAGED = "Ten serwer należy do dodatku. Zmienisz go w dodatku."
ADDON_ONLY_RUNS = "Narzędzia tego serwera działają tylko w przebiegach agentów XBPM."
MAX_TOOLS = 500
MAX_SCHEMA_BYTES = 64 * 1024
TOOL_NAME = re.compile(r"^[A-Za-z0-9_.-]{1,64}$")
ENV_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,63}$")
DISCOVER_TIMEOUT = 60.0  # pierwsze ``npx`` pobiera pakiet
MAX_ARGS = 40
CALL_TIMEOUT = 60.0
MAX_RESULT_CHARS = 2_000_000


class McpClientError(DomainError):
    status_code = 502

    def __init__(self, message: str, code: str, technical: str | None = None) -> None:
        super().__init__(code, message, technical=technical)


# ---------------------------------------------------------------- odpowiedzi serwerów (dane niezaufane)


def parse_tools(result: Any) -> list[dict[str, Any]]:
    bad = McpClientError("Serwer MCP zwrócił niepoprawną listę narzędzi.", "mcp.bad_response")
    if not isinstance(result, dict) or not isinstance(result.get("tools", []), list):
        raise bad
    out: list[dict[str, Any]] = []
    for t in result.get("tools", [])[:MAX_TOOLS]:
        if not isinstance(t, dict):
            raise bad
        name, description = t.get("name"), t.get("description") or ""
        if (
            not isinstance(name, str)
            or not TOOL_NAME.match(name)
            or not isinstance(description, str)
        ):
            raise bad
        schema = t.get("inputSchema") or {}
        if not isinstance(schema, dict):
            raise bad
        try:
            too_big = len(json.dumps(schema, ensure_ascii=False)) > MAX_SCHEMA_BYTES
        except (TypeError, ValueError, RecursionError):
            raise bad from None
        raw_ann = t.get("annotations")
        annotations: dict[str, Any] = raw_ann if isinstance(raw_ann, dict) else {}
        out.append(
            {
                "name": name,
                "description": description[:500],
                "input_schema": {} if too_big else schema,
                "read_only": bool(annotations.get("readOnlyHint", False)),
            }
        )
    return out


def _rpc_error(data: dict[str, Any]) -> None:
    if "error" in data:
        err = data["error"]
        detail = str(redact(err.get("message", "")))[:300] if isinstance(err, dict) else ""
        raise McpClientError("Serwer MCP zgłosił błąd.", "mcp.rpc_error", technical=detail or None)


def _parse_http(resp: httpx.Response) -> dict[str, Any]:
    """Odpowiedź JSON albo strumień SSE z jednym komunikatem JSON-RPC."""
    if "text/event-stream" in resp.headers.get("content-type", ""):
        for line in resp.text.splitlines():
            if line.startswith("data:"):
                try:
                    return dict(json.loads(line[5:].strip()))
                except ValueError:
                    continue
        raise McpClientError("Serwer MCP zwrócił pusty strumień.", "mcp.bad_response")
    try:
        data = resp.json()
    except ValueError as exc:
        raise McpClientError(
            "Serwer MCP zwrócił niepoprawną odpowiedź.", "mcp.bad_response"
        ) from exc
    return dict(data) if isinstance(data, dict) else {}


def _body_hint(resp: httpx.Response) -> str:
    """Początek odpowiedzi serwera (dane niezaufane, ucięte, bez znaków sterujących)."""
    text = " ".join("".join(ch if ch.isprintable() else " " for ch in resp.text[:300]).split())
    return f" Odpowiedź serwera: {text[:200]}" if text else ""


def _auth_message(resp: httpx.Response, headers: dict[str, str], method: str) -> str:
    """Odmowa dostępu z podpowiedzią: kod, nazwy wysłanych nagłówków (bez wartości) i co może być nie tak."""
    parts = [f"Serwer MCP odrzucił poświadczenia (kod {resp.status_code}) przy wywołaniu {method}."]
    sent = [n for n in headers if n.lower() != "accept"]
    if not sent:
        parts.append("Do serwera nie wysłano żadnego uwierzytelnienia, wybierz poświadczenie.")
    elif "authorization" not in {n.lower() for n in sent}:
        parts.append(
            f"Wysłano tylko nagłówek: {', '.join(sent)}. "
            "Większość serwerów MCP oczekuje tokena w nagłówku Authorization (poświadczenie rodzaju bearer)."
        )
    else:
        parts.append(f"Wysłano nagłówek: {', '.join(sent)}. Sprawdź ważność i uprawnienia tokena.")
    challenge = resp.headers.get("www-authenticate")
    if challenge:
        parts.append(f"Serwer żąda: {' '.join(challenge.split())[:200]}.")
    return " ".join(parts) + _body_hint(resp)


def _signed_message(resp: httpx.Response, auth: SigV4Auth, method: str) -> str:
    return (
        f"Serwer MCP odrzucił podpisane żądanie (kod {resp.status_code}) przy wywołaniu {method}. "
        f"Sprawdź klucze, region ({auth.region}), nazwę usługi ({auth.service}) i uprawnienia."
    ) + _body_hint(resp)


async def _rpc(
    client: httpx.AsyncClient,
    url: str,
    method: str,
    params: dict[str, Any],
    headers: dict[str, str],
    rpc_id: int,
) -> tuple[dict[str, Any], httpx.Response]:
    body = {"jsonrpc": "2.0", "id": rpc_id, "method": method, "params": params}
    try:
        resp = await client.post(
            url, json=body, headers={**headers, "Accept": "application/json, text/event-stream"}
        )
    except OutboundDenied as exc:
        raise McpClientError(f"Połączenie jest zablokowane: {exc.message}", "mcp.denied") from exc
    except httpx.TimeoutException as exc:
        raise McpClientError("Serwer MCP nie odpowiedział na czas.", "mcp.timeout") from exc
    except httpx.HTTPError as exc:
        raise McpClientError(
            f"Nie udało się połączyć z serwerem MCP pod adresem {url[:200]} ({type(exc).__name__}). "
            "Sprawdź adres i dostęp do sieci.",
            "mcp.unreachable",
            type(exc).__name__,
        ) from exc
    if resp.status_code in (401, 403):
        message = (
            _signed_message(resp, client.auth, method)
            if isinstance(client.auth, SigV4Auth)
            else _auth_message(resp, headers, method)
        )
        raise McpClientError(message, "mcp.auth")
    if resp.status_code >= 400:
        raise McpClientError(
            f"Serwer MCP zwrócił błąd (kod {resp.status_code}) przy wywołaniu {method}.{_body_hint(resp)}",
            "mcp.status",
        )
    data = _parse_http(resp)
    _rpc_error(data)
    return data, resp


def _init_params() -> dict[str, Any]:
    return {
        "protocolVersion": CLIENT_VERSION,
        "capabilities": {},
        "clientInfo": {"name": "abpm", "version": VERSION},
    }


CLOSED_IN_WORLD = "Zewnętrzne serwery MCP są w bliźniaku niedostępne."


async def _http_exchange(
    http: HttpFactory,
    url: str,
    headers: dict[str, str],
    method: str,
    params: dict[str, Any],
    timeout: float,
    auth: httpx.Auth | None = None,
) -> Any:
    world.forbid("mcp.external", CLOSED_IN_WORLD)
    async with http.client(timeout=timeout, allow_local=is_local_url(url)) as client:
        if auth is not None:
            client.auth = auth  # podpis każdego żądania osobno (także z ``Mcp-Session-Id``)
        _, init = await _rpc(client, url, "initialize", _init_params(), headers, 1)
        session = init.headers.get("mcp-session-id")
        hdrs = {**headers, "Mcp-Session-Id": session} if session else headers
        try:
            await client.post(
                url, json={"jsonrpc": "2.0", "method": "notifications/initialized"}, headers=hdrs
            )
        except httpx.HTTPError:
            pass  # powiadomienie bez odpowiedzi — serwery bywają tu nieprecyzyjne
        data, _ = await _rpc(client, url, method, params, hdrs, 2)
    return data.get("result")


async def discover_http(
    http: HttpFactory, url: str, headers: dict[str, str], auth: httpx.Auth | None = None
) -> list[dict[str, Any]]:
    return parse_tools(await _http_exchange(http, url, headers, "tools/list", {}, 20, auth))


def _tool_text(result: Any) -> str:
    """Tekst z odpowiedzi ``tools/call``; błąd narzędzia jako wyjątek z jego treścią."""
    if not isinstance(result, dict):
        raise McpClientError("Serwer MCP zwrócił niepoprawny wynik narzędzia.", "mcp.bad_response")
    parts = [
        str(c.get("text", ""))
        for c in result.get("content") or []
        if isinstance(c, dict) and c.get("type") == "text"
    ]
    text = "\n".join(parts)
    if not text and result.get("structuredContent") is not None:
        text = json.dumps(result["structuredContent"], ensure_ascii=False)
    if result.get("isError"):
        raise McpClientError(
            f"Narzędzie serwera MCP zgłosiło błąd: {str(redact(text))[:300]}", "mcp.tool_error"
        )
    if len(text) > MAX_RESULT_CHARS:
        raise McpClientError("Odpowiedź narzędzia jest zbyt duża.", "mcp.too_big")
    return text


async def call_tool(
    server: McpServer, name: str, arguments: dict[str, Any], *, gateway: ServiceGateway
) -> str:
    """Wywołanie narzędzia zewnętrznego serwera przez XBPM (bez udziału CLI). Zwraca tekst wyniku."""
    world.forbid("mcp.external", CLOSED_IN_WORLD)
    if reason := gateway.mcp_blocked(server):
        raise McpClientError(reason, "mcp.blocked")
    if server.transport == ADDON:
        raise McpClientError(ADDON_ONLY_RUNS, "mcp.addon_only")
    params = {"name": name, "arguments": arguments}
    if server.transport == "http":
        headers, auth = await _http_auth(server, gateway)
        result = await _http_exchange(
            gateway.http,
            server.url or "",
            headers,
            "tools/call",
            params,
            CALL_TIMEOUT,
            auth,
        )
    else:
        command = server.command or ""
        result = await asyncio.to_thread(
            _stdio_exchange,
            [shutil.which(command) or command, *server.args],
            child_env(extra=open_env(server)),
            DISCOVER_TIMEOUT,
            "tools/call",
            params,
        )
    return _tool_text(result)


def _stdio_exchange(
    argv: list[str], env: dict[str, str], timeout: float, method: str, params: dict[str, Any]
) -> Any:
    """initialize → initialized → ``method`` przez stdin/stdout procesu; proces kończony po odpowiedzi."""
    try:
        proc = subprocess.Popen(  # noqa: S603 — polecenie z konfiguracji administratora, bez powłoki
            argv,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            env=env,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
    except OSError as exc:
        raise McpClientError(
            "Nie udało się uruchomić serwera MCP. Sprawdź polecenie (np. czy jest zainstalowane na serwerze XBPM).",
            "mcp.spawn_failed",
            technical=type(exc).__name__,
        ) from exc
    lines: queue.Queue[str | None] = queue.Queue()

    def pump() -> None:
        assert proc.stdout is not None
        for line in proc.stdout:
            lines.put(line)
        lines.put(None)

    threading.Thread(target=pump, daemon=True).start()

    def send(msg: dict[str, Any]) -> None:
        assert proc.stdin is not None
        proc.stdin.write(json.dumps(msg) + "\n")
        proc.stdin.flush()

    def wait_for(rpc_id: int) -> dict[str, Any]:
        while True:
            try:
                line = lines.get(timeout=timeout)
            except queue.Empty:
                raise McpClientError(
                    "Serwer MCP nie odpowiedział na czas.", "mcp.timeout"
                ) from None
            if line is None:
                raise McpClientError("Serwer MCP zakończył działanie bez odpowiedzi.", "mcp.exited")
            try:
                data = json.loads(line)
            except ValueError:
                continue  # serwery bywają gadatliwe na stdout — pomijamy nie-JSON
            if isinstance(data, dict) and data.get("id") == rpc_id:
                _rpc_error(data)
                return data

    try:
        send({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": _init_params()})
        wait_for(1)
        send({"jsonrpc": "2.0", "method": "notifications/initialized"})
        send({"jsonrpc": "2.0", "id": 2, "method": method, "params": params})
        return wait_for(2).get("result")
    except (BrokenPipeError, OSError) as exc:
        raise McpClientError(
            "Serwer MCP zakończył działanie bez odpowiedzi.", "mcp.exited"
        ) from exc
    finally:
        proc.kill()
        proc.wait(timeout=5)


async def discover_stdio(
    command: str, args: list[str], env: dict[str, str], timeout: float = DISCOVER_TIMEOUT
) -> list[dict[str, Any]]:
    world.forbid("mcp.external", CLOSED_IN_WORLD)
    exe = shutil.which(command) or command  # Windows: ``npx`` → ``npx.cmd``
    full_env = child_env(extra=env)  # bez sekretów XBPM ze środowiska serwera
    result = await asyncio.to_thread(
        _stdio_exchange, [exe, *args], full_env, timeout, "tools/list", {}
    )
    return parse_tools(result)


# ---------------------------------------------------------------- rejestr


def _seal_env(server_id: str, env: dict[str, str]) -> dict[str, Any]:
    return {k: crypto.seal(v, f"mcp_env:{server_id}:{k}")[crypto.SEALED] for k, v in env.items()}


def open_env(server: McpServer) -> dict[str, str]:
    return {
        k: str(crypto.unseal({crypto.SEALED: v}, f"mcp_env:{server.id}:{k}"))
        for k, v in server.env_sealed.items()
    }


def to_dict(server: McpServer) -> dict[str, Any]:
    return {
        "id": server.id,
        "name": server.name,
        "transport": server.transport,
        "command": server.command,
        "args": server.args,
        "env_names": sorted(server.env_sealed),  # wartości nigdy nie wychodzą z API
        "url": mask_url(server.url),  # klucz w parametrze adresu nie wraca do UI
        "credential_id": server.credential_id,
        "folder_id": server.folder_id,
        **access.sharing(server),
        "tools": server.tools,
        "discovered_at": server.discovered_at.isoformat() if server.discovered_at else None,
        "last_error": server.last_error,
    }


def validate(
    *,
    name: str,
    transport: str,
    command: str | None,
    args: list[str],
    env: dict[str, str],
    url: str | None,
) -> str:
    issues: list[Issue] = []
    clean = " ".join(name.split())
    if not 2 <= len(clean) <= 120:
        issues.append(Issue("mcp.name", "Nazwa: od 2 do 120 znaków.", "name"))
    if transport == "stdio":
        if not command or not command.strip() or len(command) > 500:
            issues.append(
                Issue("mcp.command", "Podaj polecenie uruchamiające serwer (np. npx).", "command")
            )
        if len(args) > MAX_ARGS or any(len(a) > 1000 for a in args):
            issues.append(Issue("mcp.args", "Za dużo lub za długie argumenty.", "args"))
        for key in env:
            if not ENV_NAME.match(key):
                issues.append(Issue("mcp.env", f"Niepoprawna nazwa zmiennej: {key}.", "env"))
    elif transport == "http":
        parts = urlsplit(url or "")
        if parts.scheme not in ("http", "https") or not parts.hostname:
            issues.append(
                Issue("mcp.url", "Podaj adres serwera MCP (http:// lub https://).", "url")
            )
    elif transport == ADDON:
        issues.append(Issue("mcp.transport", ADDON_MANAGED, "transport"))
    else:
        issues.append(Issue("mcp.transport", "Wybierz: polecenie albo adres.", "transport"))
    if issues:
        raise ValidationFailed("Popraw dane serwera MCP.", issues)
    return clean


STDIO_DENIED = (
    "Serwer uruchamiany poleceniem na serwerze XBPM dodaje i zmienia tylko administrator."
)


LOCAL_DENIED = (
    "Serwer MCP pod adresem lokalnym (localhost, 127.0.0.1) dodaje i zmienia tylko administrator."
)


def _ensure_stdio(actor: Principal) -> None:
    if not actor.can(Permission.SERVER_EXECUTE):
        raise Forbidden(STDIO_DENIED)


def is_local_url(url: str | None) -> bool:
    """Adres jawnie lokalny: tylko taki serwer MCP może leżeć na hoście XBPM (inne nazwy przechodzą politykę)."""
    host = (urlsplit(url or "").hostname or "").lower()
    if host == "localhost" or host.endswith(".localhost"):
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def _ensure_local(actor: Principal, url: str | None) -> None:
    if is_local_url(url) and not actor.can(Permission.SERVER_EXECUTE):
        raise Forbidden(LOCAL_DENIED)


async def create(
    s: AsyncSession,
    actor: Principal,
    *,
    name: str,
    transport: str,
    command: str | None = None,
    args: list[str] | None = None,
    env: dict[str, str] | None = None,
    url: str | None = None,
    credential_id: str | None = None,
) -> McpServer:
    args, env = args or [], env or {}
    clean = validate(name=name, transport=transport, command=command, args=args, env=env, url=url)
    if transport == "stdio":
        _ensure_stdio(actor)
    elif transport == "http":
        _ensure_local(actor, url)
    if await s.scalar(select(McpServer.id).where(func.lower(McpServer.name) == clean.lower())):
        raise Conflict("mcp.exists", "Serwer MCP o tej nazwie już istnieje.")
    if credential_id and await s.get(Credential, credential_id) is None:
        raise ValidationFailed(
            "Wybrane poświadczenie nie istnieje.",
            [Issue("mcp.credential", "Wybierz poświadczenie z listy.", "credential_id")],
        )
    await access.ensure_bindable(s, actor, Credential, [credential_id], "credential_id")
    server = McpServer(
        name=clean,
        transport=transport,
        command=command.strip() if transport == "stdio" and command else None,
        args=args if transport == "stdio" else [],
        url=url.strip() if transport == "http" and url else None,
        credential_id=credential_id if transport == "http" else None,
        owner_id=actor.user_id,
    )
    s.add(server)
    await s.flush()
    server.env_sealed = _seal_env(server.id, env) if transport == "stdio" else {}
    audit.record(
        s,
        action="mcp_server.create",
        actor_type=audit.ActorType.USER,
        actor_id=actor.user_id,
        target_type="mcp_server",
        target_id=server.id,
        data={
            "name": clean,
            "transport": transport,
            "command": server.command,
            "args": args,
            "url": mask_url(server.url),
        },
    )
    return server


async def update(
    s: AsyncSession,
    actor: Principal,
    server_id: str,
    *,
    name: str,
    transport: str,
    command: str | None = None,
    args: list[str] | None = None,
    env: dict[str, str] | None = None,
    env_keep: list[str] | None = None,
    url: str | None = None,
    credential_id: str | None = None,
) -> McpServer:
    """Zmiana serwera (wartości zmiennych nie wracają do UI).

    ``env=None`` zostawia zapisane zmienne, inaczej ``env`` je zastępuje poza nazwami z ``env_keep``.
    """
    server = await get(s, server_id)
    if server.transport == ADDON:
        raise Conflict("mcp.addon_managed", ADDON_MANAGED)
    args = args or []
    if url and server.url and url.strip() == mask_url(server.url) != server.url:
        url = server.url  # adres z UI ma zamaskowany klucz: bez zmiany zostaje zapisany
    clean = validate(
        name=name, transport=transport, command=command, args=args, env=env or {}, url=url
    )
    if transport == "stdio" and (
        server.transport != "stdio"
        or (command or "").strip() != (server.command or "")
        or list(args) != list(server.args or [])
        or env is not None
    ):
        _ensure_stdio(actor)
    if transport == "http" and (url or "").strip() != (server.url or ""):
        _ensure_local(actor, url)
    taken = await s.scalar(
        select(McpServer.id).where(
            func.lower(McpServer.name) == clean.lower(), McpServer.id != server_id
        )
    )
    if taken:
        raise Conflict("mcp.exists", "Serwer MCP o tej nazwie już istnieje.")
    if credential_id and await s.get(Credential, credential_id) is None:
        raise ValidationFailed(
            "Wybrane poświadczenie nie istnieje.",
            [Issue("mcp.credential", "Wybierz poświadczenie z listy.", "credential_id")],
        )
    same_place = server.transport == transport and (server.url or "") == (url or "").strip()
    await access.ensure_bindable(
        s,
        actor,
        Credential,
        [credential_id],
        "credential_id",
        [server.credential_id] if same_place else [],
    )
    server.name = clean
    server.transport = transport
    server.command = command.strip() if transport == "stdio" and command else None
    server.args = args if transport == "stdio" else []
    server.url = url.strip() if transport == "http" and url else None
    server.credential_id = credential_id if transport == "http" else None
    if transport != "stdio":
        server.env_sealed = {}
    elif env is not None:
        kept = {k: v for k, v in server.env_sealed.items() if k in (env_keep or [])}
        server.env_sealed = kept | _seal_env(server.id, env)
    audit.record(
        s,
        action="mcp_server.update",
        actor_type=audit.ActorType.USER,
        actor_id=actor.user_id,
        target_type="mcp_server",
        target_id=server.id,
        data={
            "name": clean,
            "transport": transport,
            "command": server.command,
            "args": server.args,
            "url": mask_url(server.url),
            "credential": bool(server.credential_id),
            "env_changed": env is not None,
        },
    )
    return server


async def save_addon(
    s: AsyncSession,
    actor: Principal,
    *,
    server_id: str | None,
    name: str,
    addon_id: str,
    item_id: str,
) -> McpServer:
    """Zakłada serwer dodatku albo zmienia jego nazwę. Zajęta nazwa dostaje numer."""
    server = await s.get(McpServer, server_id) if server_id else None
    if server is not None and (server.transport != ADDON or server.command != addon_id):
        server = None
    base = " ".join(name.split())[:110]
    clean, number = base, 1
    while await s.scalar(
        select(McpServer.id).where(
            func.lower(McpServer.name) == clean.lower(),
            McpServer.id != (server.id if server else ""),
        )
    ):
        number += 1
        clean = f"{base} ({number})"
    if server is None:
        server = McpServer(
            name=clean, transport=ADDON, command=addon_id, args=[item_id], owner_id=actor.user_id
        )
        s.add(server)
        await s.flush()
        server.env_sealed = {}
        audit.record(
            s,
            action="mcp_server.create",
            actor_type=audit.ActorType.USER,
            actor_id=actor.user_id,
            target_type="mcp_server",
            target_id=server.id,
            data={"name": clean, "transport": ADDON, "addon": addon_id},
        )
    server.name = clean
    return server


async def get(s: AsyncSession, server_id: str) -> McpServer:
    server = await s.get(McpServer, server_id)
    if server is None:
        raise NotFound("serwer MCP", server_id)
    return server


async def delete(s: AsyncSession, server_id: str, actor: Principal) -> None:
    server = await get(s, server_id)
    await s.delete(server)
    audit.record(
        s,
        action="mcp_server.delete",
        actor_type=audit.ActorType.USER,
        actor_id=actor.user_id,
        target_type="mcp_server",
        target_id=server_id,
        data={"name": server.name},
    )


async def list_servers(s: AsyncSession) -> list[McpServer]:
    return list(await s.scalars(select(McpServer).order_by(func.lower(McpServer.name))))


async def search_servers(
    s: AsyncSession,
    q: str = "",
    folder_id: str | None = None,
    limit: int = 200,
    offset: int = 0,
    ids: list[str] | None = None,
    actor: Principal | None = None,
    scope: str = "all",
    external_only: bool = False,
) -> tuple[list[McpServer], int]:
    """Serwery MCP: nazwa zawiera ``q``, folder (``root`` = bez folderu), strona wyników."""
    stmt = select(McpServer)
    if actor is not None:
        stmt = shared.apply_filters(stmt, McpServer, actor, scope=scope)
    if ids:
        stmt = stmt.where(McpServer.id.in_(ids))
    if external_only:
        stmt = stmt.where(McpServer.transport != ADDON)
    if q.strip():
        stmt = stmt.where(func.lower(McpServer.name).like(f"%{q.strip().lower()}%"))
    if folder_id == "root":
        stmt = stmt.where(McpServer.folder_id.is_(None))
    elif folder_id:
        stmt = stmt.where(McpServer.folder_id == folder_id)
    total = await s.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = await s.scalars(stmt.order_by(func.lower(McpServer.name)).limit(limit).offset(offset))
    return list(rows), int(total or 0)


async def _http_headers(server: McpServer, gateway: ServiceGateway) -> dict[str, str]:
    return await gateway.credential_headers(server.credential_id) if server.credential_id else {}


async def _http_auth(
    server: McpServer, gateway: ServiceGateway
) -> tuple[dict[str, str], httpx.Auth | None]:
    """Uwierzytelnienie żądań wysyłanych przez XBPM (nagłówki albo podpisywacz SigV4)."""
    return await gateway.http_auth(server.credential_id) if server.credential_id else ({}, None)


async def needs_relay(s: AsyncSession, server: McpServer) -> bool:
    """Czy agent CLI musi łączyć się przez przekaźnik XBPM (żądania trzeba podpisywać, a kluczy nie dostaje)."""
    if server.transport != "http" or not server.credential_id:
        return False
    cred = await s.get(Credential, server.credential_id)
    return cred is not None and cred.kind == SIGV4


async def discover(s: AsyncSession, server: McpServer, *, gateway: ServiceGateway) -> McpServer:
    """Wykrywa narzędzia i zapisuje wynik (także błąd — do pokazania w UI)."""
    try:
        if reason := gateway.mcp_blocked(server):
            raise McpClientError(reason, "mcp.blocked")
        if server.transport == ADDON:
            if gateway.addon_mcp is None:
                raise McpClientError(ADDON_ONLY_RUNS, "mcp.addon_only")
            tools = await gateway.addon_mcp.catalog(server)
        elif server.transport == "http":
            headers, auth = await _http_auth(server, gateway)
            tools = await discover_http(gateway.http, server.url or "", headers, auth)
        else:
            tools = await discover_stdio(server.command or "", list(server.args), open_env(server))
        server.tools, server.last_error = tools, None
    except DomainError as exc:
        server.last_error = exc.message
    server.discovered_at = utcnow()
    audit.record(
        s,
        action="mcp_server.discover",
        actor_type=audit.ActorType.SYSTEM,
        target_type="mcp_server",
        target_id=server.id,
        outcome="failure" if server.last_error else "success",
        data={"name": server.name, "tools": len(server.tools), "error": server.last_error},
    )
    return server


async def client_config(server: McpServer, *, gateway: ServiceGateway) -> dict[str, Any]:
    """Wpis ``mcpServers`` dla ``claude --mcp-config`` (A09): sekrety odszyfrowane tylko tutaj."""
    if server.transport == ADDON:
        raise McpClientError(ADDON_ONLY_RUNS, "mcp.addon_only")
    if server.transport == "http":
        return {"type": "http", "url": server.url, "headers": await _http_headers(server, gateway)}
    return {
        "type": "stdio",
        "command": server.command,
        "args": list(server.args),
        "env": open_env(server),
    }


async def credential_usage(s: AsyncSession, cred_id: str) -> list[str]:
    """Port A06 ``UsageCheck``: serwery MCP korzystające z poświadczenia."""
    rows = await s.scalars(select(McpServer).where(McpServer.credential_id == cred_id))
    return [UsageRef(f"serwer MCP „{r.name}”", f"/config/mcp/{r.id}") for r in rows]


async def export_spec(s: AsyncSession, server: McpServer) -> dict[str, Any]:
    """Konfiguracja serwera do pliku ``abpm.mcp/1`` (A24): bez wartości ``env``, poświadczenie jako id, folder jako nazwa."""
    folder = await s.get(Folder, server.folder_id) if server.folder_id else None
    return {
        "name": server.name,
        "transport": server.transport,
        "command": server.command,
        "args": list(server.args),
        "env_names": sorted(server.env_sealed),
        "url": mask_url(server.url),
        "credential_id": server.credential_id,
        "folder": folder.name if folder else None,
    }


async def import_spec(s: AsyncSession, actor: Principal, spec: dict[str, Any]) -> McpServer:
    """Nowy serwer z pliku ``abpm.mcp/1``: zmienne środowiskowe puste (do uzupełnienia), folder po nazwie, jeśli jest."""
    names = spec.get("env_names") or []
    if not isinstance(names, list):
        raise ValidationFailed(
            "Popraw plik importu.", [Issue("mcp.env", "env_names to lista nazw.", "env_names")]
        )
    server = await create(
        s,
        actor,
        name=str(spec.get("name") or ""),
        transport=str(spec.get("transport") or ""),
        command=spec.get("command"),
        args=[str(a) for a in spec.get("args") or []],
        env={str(n): "" for n in names},
        url=spec.get("url"),
        credential_id=spec.get("credential_id"),
    )
    folder = spec.get("folder")
    if folder:
        server.folder_id = await s.scalar(
            select(Folder.id).where(
                Folder.scope == McpServer.folder_scope,
                Folder.name == str(folder),
                Folder.owner_id == actor.user_id,
            )
        )
    return server
