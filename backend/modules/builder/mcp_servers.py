# SPDX-License-Identifier: LicenseRef-ABPM
"""Narzędzia Budowniczego dla serwerów MCP: podgląd i import pliku ``mcpServers``, eksport bez sekretów.

Agent importuje sam tylko serwery HTTP bez jawnych sekretów. Polecenia stdio (uruchamiane na serwerze XBPM)
i tokeny z pliku wymagają człowieka: narzędzie zwraca wtedy podgląd i link do importu w UI.
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.errors import DomainError
from app.core.outbound import OutboundDenied
from modules import identity, mcp_gateway, services
from modules.builder.helpers import actor_for, audit_write, ensure_quota, explain, link_for

MCP_TOOLS = (
    "builder_list_mcp_servers",
    "builder_create_mcp_server",
    "builder_update_mcp_server",
    "builder_import_mcp_servers",
    "builder_export_mcp_servers",
)
IMPORT_LINK = "/config/mcp/import"
_PERM = identity.Permission.MCP_MANAGE


def _needs_human(items: list[dict[str, Any]], chosen: set[int]) -> list[str]:
    out = []
    for item in items:
        if item["index"] not in chosen:
            continue
        if item["transport"] == "stdio":
            out.append(f"{item['name']}: polecenie {item['command']} uruchamiane na serwerze XBPM")
        cred = item.get("credential") or {}
        if cred.get("status") == "new":
            out.append(f"{item['name']}: token z pliku (nowe poświadczenie)")
    return out


def mcp_tools(
    sessionmaker: async_sessionmaker[AsyncSession], gateway: services.ServiceGateway
) -> dict[str, mcp_gateway.BuiltinTool]:
    async def import_servers(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        text = args.get("text")
        if not isinstance(text, str) or not text.strip():
            raise DomainError("builder.bad_args", "Podaj „text” (treść pliku mcpServers).")
        choices = args.get("choices")
        if choices is not None and not isinstance(choices, list):
            raise DomainError("builder.bad_args", "choices to lista {index, action, env}.")
        policy = gateway.http.policy
        async with sessionmaker() as s:
            actor = await actor_for(s, grant, _PERM)
            try:
                payload = mcp_gateway.load_servers_file(text)
                preview = await mcp_gateway.preview_import(s, actor, payload, policy)
            except DomainError as exc:
                raise explain(exc) from None
            if args.get("dry_run", True) is not False:
                return {
                    **preview,
                    "nastepny_krok": "Pokaż podgląd człowiekowi. Import: to samo narzędzie z dry_run=false. "
                    f"Serwery stdio i tokeny z pliku importuje człowiek w UI: {IMPORT_LINK}",
                }
            items = preview["items"]
            if choices is None:
                chosen = {i["index"] for i in items if not i["conflict_id"]}
            else:
                chosen = {
                    c["index"]
                    for c in choices
                    if isinstance(c, dict)
                    and isinstance(c.get("index"), int)
                    and c.get("action", "create") != "skip"
                }
            blocked = _needs_human(items, chosen)
            if blocked:
                raise DomainError(
                    "builder.needs_human",
                    "Ten import wymaga zatwierdzenia przez człowieka ("
                    + ", ".join(blocked)
                    + f"). Poproś go o import w {IMPORT_LINK}.",
                )
            await ensure_quota(s, grant)
            try:
                result = await mcp_gateway.import_servers(
                    s, actor, payload, choices=choices, confirm_commands=False, policy=policy
                )
            except DomainError as exc:
                await s.rollback()
                raise explain(exc) from None
            audit_write(
                s,
                grant,
                "builder.mcp.import",
                "mcp_server",
                None,
                created=len(result["created"]),
                replaced=len(result["replaced"]),
            )
            await s.commit()
            for server_id in result["ids"]:
                await mcp_gateway.discover(
                    s, await mcp_gateway.get_server(s, server_id), gateway=gateway
                )
                await s.commit()
            return {**result, "links": [link_for("mcp", x) for x in result["ids"]]}

    async def export_servers(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        ids = args.get("ids")
        if ids is not None and (
            not isinstance(ids, list) or not all(isinstance(x, str) for x in ids)
        ):
            raise DomainError("builder.bad_args", "ids to lista identyfikatorów serwerów.")
        async with sessionmaker() as s:
            actor = await actor_for(s, grant, _PERM)
            result = await mcp_gateway.export_servers(s, actor, ids[:200] if ids else None)
            await s.commit()
            return result

    async def _http_args(args: dict[str, Any]) -> dict[str, Any]:
        if args.get("transport", "http") != "http":
            raise DomainError(
                "builder.needs_human",
                "Serwery stdio (polecenie na serwerze XBPM) dodaje człowiek w UI: /config/mcp. "
                "Agent tworzy tylko serwery HTTP.",
            )
        if args.get("env"):
            raise DomainError(
                "builder.needs_human",
                "Zmienne środowiskowe i tokeny wpisuje człowiek w UI. Dla HTTP użyj credential_id "
                "istniejącego poświadczenia (builder_list_credentials).",
            )
        name, url = args.get("name"), args.get("url")
        if not isinstance(name, str) or not isinstance(url, str):
            raise DomainError("builder.bad_args", "Podaj „name” i „url” serwera MCP.")
        cred = args.get("credential_id")
        if cred is not None and not isinstance(cred, str):
            raise DomainError("builder.bad_args", "credential_id to identyfikator poświadczenia.")
        try:
            replace(gateway.http.policy, allow_loopback=True).precheck(url)
        except OutboundDenied as exc:
            raise DomainError(
                "builder.bad_args", f"Adres jest zablokowany: {exc.message}"
            ) from None
        return {"name": name, "transport": "http", "url": url, "credential_id": cred}

    async def list_servers(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        try:
            limit = max(1, min(int(args.get("limit", 20)), 50))
            offset = max(0, int(args.get("offset", 0)))
        except (TypeError, ValueError):
            raise DomainError("builder.bad_args", "limit i offset muszą być liczbami.") from None
        async with sessionmaker() as s:
            actor = await actor_for(s, grant, _PERM)
            rows, total = await mcp_gateway.search_servers(
                s, q=str(args.get("q", "")), limit=limit, offset=offset, actor=actor
            )
            items = [
                {
                    "id": r.id,
                    "name": r.name,
                    "transport": r.transport,
                    "url": r.url,
                    "tools": [t.get("name") for t in r.tools],
                    "last_error": r.last_error,
                }
                for r in rows
            ]
            return {"items": items, "total": total, "has_more": offset + len(items) < total}

    async def save_server(
        grant: mcp_gateway.Grant, args: dict[str, Any], server_id: str | None
    ) -> Any:
        data = await _http_args(args)
        async with sessionmaker() as s:
            actor = await actor_for(s, grant, _PERM)
            try:
                if server_id is None:
                    await ensure_quota(s, grant)
                    server = await mcp_gateway.create_server(s, actor, **data)
                else:
                    current = await mcp_gateway.get_server(s, server_id)
                    identity.access.ensure_edit(actor, current, "serwer MCP")
                    if current.transport == mcp_gateway.ADDON:
                        raise DomainError("builder.needs_human", mcp_gateway.ADDON_MANAGED)
                    if current.transport != "http":
                        raise DomainError(
                            "builder.needs_human",
                            "Serwer stdio zmienia człowiek w UI: /config/mcp.",
                        )
                    server = await mcp_gateway.update_server(s, actor, server_id, **data)
            except DomainError as exc:
                await s.rollback()
                raise explain(exc) from None
            audit_write(
                s,
                grant,
                "builder.mcp.create" if server_id is None else "builder.mcp.update",
                "mcp_server",
                server.id,
                name=server.name,
            )
            await s.commit()
            server = await mcp_gateway.discover(s, server, gateway=gateway)
            await s.commit()
            return {**mcp_gateway.server_view(server), "link": link_for("mcp", server.id)}

    async def create_server(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        return await save_server(grant, args, None)

    async def update_server(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        server_id = args.get("id")
        if not isinstance(server_id, str) or not server_id:
            raise DomainError("builder.bad_args", "Podaj id serwera MCP.")
        return await save_server(grant, args, server_id)

    text = {"type": "string"}
    server_props = {
        "name": text,
        "url": {"type": "string", "description": "adres serwera MCP (http:// lub https://)"},
        "transport": {"type": "string", "enum": ["http"]},
        "credential_id": {
            "type": "string",
            "description": (
                "poświadczenie (builder_list_credentials), opcjonalne: bearer, a dla usług wymagających podpisu "
                "każdego żądania rodzaj sigv4 (region i nazwę usługi ma w sobie)"
            ),
        },
    }
    return {
        "builder_list_mcp_servers": mcp_gateway.BuiltinTool(
            name="builder_list_mcp_servers",
            description="Lista serwerów MCP (id, nazwa, adres, wykryte narzędzia). Bez sekretów.",
            input_schema={
                "type": "object",
                "properties": {
                    "q": text,
                    "limit": {"type": "integer", "minimum": 1, "maximum": 50},
                    "offset": {"type": "integer", "minimum": 0},
                },
            },
            handler=list_servers,
            read_only=True,
        ),
        "builder_create_mcp_server": mcp_gateway.BuiltinTool(
            name="builder_create_mcp_server",
            description=(
                "Dodaje serwer MCP po HTTP i od razu wykrywa jego narzędzia. Autoryzacja przez credential_id "
                "istniejącego poświadczenia. Serwery stdio i tokeny wpisuje człowiek w UI."
            ),
            input_schema={
                "type": "object",
                "properties": server_props,
                "required": ["name", "url"],
            },
            handler=create_server,
            read_only=False,
        ),
        "builder_update_mcp_server": mcp_gateway.BuiltinTool(
            name="builder_update_mcp_server",
            description="Zmienia serwer MCP po HTTP (nazwa, adres, poświadczenie) i ponownie wykrywa narzędzia.",
            input_schema={
                "type": "object",
                "properties": {"id": text, **server_props},
                "required": ["id", "name", "url"],
            },
            handler=update_server,
            read_only=False,
        ),
        "builder_import_mcp_servers": mcp_gateway.BuiltinTool(
            name="builder_import_mcp_servers",
            description=(
                "Import serwerów MCP z pliku mcpServers (Claude Desktop, Claude Code, Cursor, VS Code), "
                "zob. builder_get_schema(mcp). Domyślnie dry_run: tylko podgląd (kolizje nazw, brakujące wartości). "
                "dry_run=false zapisuje serwery HTTP. Polecenia stdio i tokeny z pliku importuje człowiek w UI."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "text": text,
                    "dry_run": {"type": "boolean"},
                    "choices": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "index": {"type": "integer"},
                                "action": {
                                    "type": "string",
                                    "enum": ["create", "skip", "replace", "rename"],
                                },
                            },
                            "required": ["index"],
                        },
                    },
                },
                "required": ["text"],
            },
            handler=import_servers,
        ),
        "builder_export_mcp_servers": mcp_gateway.BuiltinTool(
            name="builder_export_mcp_servers",
            description=(
                "Eksport serwerów MCP do pliku mcpServers bez sekretów (wartości env i tokeny jako ${NAZWA}). "
                "Bez ids: wszystkie serwery."
            ),
            input_schema={
                "type": "object",
                "properties": {"ids": {"type": "array", "items": text}},
            },
            handler=export_servers,
            read_only=True,
        ),
    }
