# SPDX-License-Identifier: LicenseRef-ABPM
"""API bramy MCP: endpoint MCP dla agentów (przepustka), katalog narzędzi, zewnętrzne serwery MCP."""

from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import Issue, NotFound, ValidationFailed
from app.deps import db_session, get_container
from modules import services, settings
from modules.identity import (
    Permission,
    Principal,
    ResourceMeta,
    access,
    audited_route,
    move_to_folder,
)
from modules.identity.deps import current_user, require, resource_guard
from modules.mcp_gateway import (
    catalog,
    external,
    grants,
    importer,
    interchange,
    packages,
    portal,
    relay,
    server,
)
from modules.mcp_gateway.models import McpServer

router = APIRouter(
    tags=["mcp"],
    route_class=audited_route(McpServer),
    dependencies=[Depends(resource_guard(McpServer, "server_id", "serwer MCP"))],
)
manage = require(Permission.MCP_MANAGE)
view = require(Permission.MCP_VIEW)
MAX_BODY = 500_000


def _bearer(request: Request) -> str | None:
    scheme, _, token = request.headers.get("authorization", "").partition(" ")
    return token.strip() if scheme.lower() == "bearer" and token.strip() else None


@router.post("/mcp")
async def mcp_endpoint(request: Request, s: AsyncSession = Depends(db_session)) -> Response:
    """Serwer MCP XBPM (JSON-RPC przez HTTP). Dostęp wyłącznie z przepustką uruchomienia."""
    token = _bearer(request)
    grant = await grants.verify(s, token) if token else None
    if grant is None:
        return JSONResponse(
            server.error(None, server.INVALID_REQUEST, "Brak ważnej przepustki MCP."),
            status_code=401,
            headers={"WWW-Authenticate": "Bearer"},
        )
    raw = await request.body()
    if len(raw) > MAX_BODY:
        return JSONResponse(
            server.error(None, server.INVALID_REQUEST, "Żądanie jest zbyt duże."), 413
        )
    try:
        message = json.loads(raw)
    except (ValueError, RecursionError):
        return JSONResponse(server.error(None, server.PARSE_ERROR, "Niepoprawny JSON."), 400)
    if isinstance(message, list):
        return JSONResponse(
            server.error(None, server.INVALID_REQUEST, "Wsadowe żądania nie są obsługiwane."), 400
        )
    c = get_container(request)
    builtins = dict(c.mcp_builtins)
    for provider in c.mcp_dynamic:
        builtins.update(await provider(s, grant))
    ctx = server.Context(session=s, grant=grant, services=c.services, builtins=builtins)
    reply = await server.handle(ctx, message)
    if reply is None:
        return Response(status_code=202)
    return JSONResponse(reply)


@router.get("/mcp")
async def mcp_stream_not_supported() -> Response:
    """Bez strumienia SSE od serwera — klient używa samych odpowiedzi JSON."""
    return Response(status_code=405, headers={"Allow": "POST"})


@router.api_route("/mcp/relay", methods=["POST", "DELETE"])
async def mcp_relay(request: Request) -> Response:
    """Przekaźnik podpisujący dla agentów CLI (``relay.py``). Dostęp tylko z przepustką uruchomienia."""
    raw = await request.body()
    if len(raw) > MAX_BODY:
        return JSONResponse(
            server.error(None, server.INVALID_REQUEST, "Żądanie jest zbyt duże."), 413
        )
    return await relay.forward(get_container(request), request, _bearer(request), raw)


@router.get("/mcp/relay")
async def mcp_relay_stream_not_supported() -> Response:
    return Response(status_code=405, headers={"Allow": "POST, DELETE"})


@router.get("/mcp/tools/services")
async def tool_services(
    q: str = "",
    folder_id: str | None = None,
    ids: str = "",
    limit: int = 20,
    offset: int = 0,
    p: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Usługi z narzędziami do wyboru przez agenta (strona, folder, nazwa) — bez wczytywania wszystkich narzędzi."""
    limit, offset = max(1, min(limit, 100)), max(0, offset)
    rows, total = await services.search(
        s, q[:100], limit, offset, folder_id, [x for x in ids.split(",") if x][:200], actor=p
    )
    counts = {
        svc.id: sum(1 for op in services.operations_of(svc).values() if op.enabled) for svc in rows
    }
    return {
        "items": [
            {"id": x.id, "name": x.name, "folder_id": x.folder_id, "tool_count": counts[x.id]}
            for x in rows
        ],
        "total": total,
    }


@router.get("/mcp/tools")
async def tools_catalog(
    request: Request,
    service_id: str | None = None,
    p: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Narzędzia XBPM do wyboru przy budowie agenta (z usług) + adres serwera MCP.

    ``service_id`` zawęża do jednej usługi (wybieranie w oknie przy dużej liczbie usług).
    """
    tools = await catalog.list_tools(s)
    visible = access.visible_clause(services.Service, p)
    if visible is not None:
        allowed = set(await s.scalars(select(services.Service.id).where(visible)))
        tools = [t for t in tools if t.ref.service_id in allowed]
    if service_id:
        tools = [t for t in tools if t.ref.service_id == service_id]
    builtins = [
        {"name": b.name, "description": b.description, "read_only": b.read_only}
        for b in get_container(request).mcp_builtins.values()
    ]
    return {
        "items": [t.to_dict() for t in tools],
        "builtins": builtins,
        "server_url": str(request.base_url).rstrip("/") + "/api/mcp",
    }


class ServerIn(BaseModel):
    name: str = Field(max_length=200)
    transport: str = Field(max_length=8)
    command: str | None = Field(default=None, max_length=500)
    args: list[str] = Field(default_factory=list, max_length=40)
    env: dict[str, str] = Field(default_factory=dict, max_length=40)
    url: str | None = Field(default=None, max_length=2000)
    credential_id: str | None = Field(default=None, max_length=36)


@router.get("/mcp/servers")
async def list_servers(
    q: str = "",
    folder_id: str | None = None,
    ids: str = "",
    limit: int = 200,
    offset: int = 0,
    scope: str = "all",
    p: Principal = Depends(view),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    limit, offset = max(1, min(limit, 200)), max(0, offset)
    rows, total = await external.search_servers(
        s,
        q[:100],
        folder_id,
        limit,
        offset,
        [x for x in ids.split(",") if x][:200],
        actor=p,
        scope=scope,
    )
    return {"items": [external.to_dict(x) for x in rows], "total": total}


@router.post("/mcp/servers", status_code=201)
async def create_server(
    body: ServerIn,
    request: Request,
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Zapis i od razu wykrycie narzędzi (błąd wykrycia nie blokuje zapisu — widać go w `last_error`)."""
    srv = await external.create(s, p, **body.model_dump())
    await s.commit()
    await external.discover(s, srv, gateway=get_container(request).services)
    await s.commit()
    return external.to_dict(srv)


class ServerUpdate(ServerIn):
    #: ``None`` = zostaw zapisane zmienne środowiskowe (ich wartości nie wychodzą z API)
    env: dict[str, str] | None = Field(default=None, max_length=40)  # type: ignore[assignment]
    #: nazwy zapisanych zmiennych, które zostają obok tych z ``env``
    env_keep: list[str] = Field(default_factory=list, max_length=40)


@router.put("/mcp/servers/{server_id}")
async def update_server(
    server_id: str,
    body: ServerUpdate,
    request: Request,
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Zmiana serwera (adres, polecenie, poświadczenie…) i od razu ponowne wczytanie narzędzi."""
    srv = await external.update(s, p, server_id, **body.model_dump())
    await s.commit()
    await external.discover(s, srv, gateway=get_container(request).services)
    await s.commit()
    return external.to_dict(srv)


class ImportIn(BaseModel):
    #: treść pliku (``mcpServers``, ``servers`` albo pojedynczy serwer)
    text: str = Field(max_length=interchange.MAX_TEXT)
    choices: list[dict[str, Any]] | None = Field(default=None, max_length=interchange.MAX_SERVERS)
    confirm_commands: bool = False


@router.post("/mcp/servers/import/preview")
async def import_preview(
    body: ImportIn,
    request: Request,
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Podgląd importu: serwery, kolizje nazw, brakujące sekrety. Nic nie zapisuje ani nie uruchamia."""
    policy = get_container(request).services.http.policy
    return await importer.preview(s, p, interchange.load(body.text), policy)


@router.post("/mcp/servers/import", status_code=201)
async def import_servers(
    body: ImportIn,
    request: Request,
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Zapis wybranych serwerów i wykrycie ich narzędzi (stdio tylko po ``confirm_commands``)."""
    gateway = get_container(request).services
    result = await importer.apply(
        s,
        p,
        interchange.load(body.text),
        choices=body.choices,
        confirm_commands=body.confirm_commands,
        policy=gateway.http.policy,
    )
    await s.commit()
    for server_id in result["ids"]:
        await external.discover(s, await external.get(s, server_id), gateway=gateway)
        await s.commit()
    return result


@router.get("/mcp/servers/export")
async def export_servers(
    ids: str = "",
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Plik ``mcpServers`` (domyślnie wszystkie serwery) bez wartości ``env`` i nagłówków."""
    result = await importer.export(s, p, [x for x in ids.split(",") if x][:200] or None)
    await s.commit()
    return result


@router.patch("/mcp/servers/{server_id}/meta")
async def server_meta(
    server_id: str,
    body: ResourceMeta,
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Folder serwera MCP (przeciągnięcie kafelka) i widoczność."""
    srv = await external.get(s, server_id)
    await move_to_folder(s, p, srv, body)
    await s.commit()
    return external.to_dict(srv)


@router.post("/mcp/servers/{server_id}/discover")
async def discover_server(
    server_id: str,
    request: Request,
    _: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    srv = await external.get(s, server_id)
    await external.discover(s, srv, gateway=get_container(request).services)
    await s.commit()
    return external.to_dict(srv)


@router.delete("/mcp/servers/{server_id}", status_code=204)
async def delete_server(
    server_id: str, p: Principal = Depends(manage), s: AsyncSession = Depends(db_session)
) -> None:
    await external.delete(s, server_id, p)
    await s.commit()


# ---------------------------------------------------------------- katalog pakietów MCP


class PackageInstall(BaseModel):
    name: str | None = Field(default=None, max_length=120)
    env: dict[str, str] = Field(default_factory=dict, max_length=40)
    credential_id: str | None = Field(default=None, max_length=36)
    confirm_commands: bool = False
    url: str | None = Field(default=None, max_length=500)


class PackageImport(BaseModel):
    document: dict[str, Any]
    on_conflict: str = Field(default="skip", max_length=8)


@router.get("/mcp/packages")
async def list_packages(
    q: str = "",
    letter: str = "",
    group: str = "",
    provider: str = "",
    credential_kind: str = "",
    readiness: str = "",
    installed: str = "",
    sort: str = "name",
    desc: bool = False,
    limit: int = 24,
    offset: int = 0,
    _: Principal = Depends(view),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Katalog pakietów: wyszukiwanie po nazwie, litera alfabetu, filtry, sortowanie i strony."""
    return await packages.list_packages(
        s,
        q=str(q)[:100],
        letter=letter[:1],
        group=group,
        provider=provider,
        credential_kind=credential_kind,
        readiness=readiness,
        installed=installed,
        sort=sort,
        desc=desc,
        limit=max(1, min(limit, 100)),
        offset=max(0, offset),
    )


@router.get("/mcp/packages/export")
async def export_catalog(
    _: Principal = Depends(manage), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    return await packages.export_catalog(s)


@router.post("/mcp/packages/import/preview")
async def import_packages_preview(
    body: PackageImport,
    request: Request,
    _: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    return await packages.import_preview(
        s, body.document, get_container(request).services.http.policy
    )


@router.post("/mcp/packages/import", status_code=201)
async def import_packages(
    body: PackageImport,
    request: Request,
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    result = await packages.import_apply(
        s,
        p,
        body.document,
        get_container(request).services.http.policy,
        on_conflict=body.on_conflict,
    )
    await s.commit()
    return result


@router.get("/mcp/portal")
async def portal_list(
    request: Request,
    q: str = "",
    kind: str = "",
    letter: str = "",
    lang: str = "pl",
    limit: int = 24,
    offset: int = 0,
    refresh: bool = False,
    _: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Gotowe paczki z portalu Calibrum (bufor, bez internetu zostaje ostatnia kopia). ``refresh`` odświeża ręcznie."""
    online = bool(await settings.get_value(s, settings.PACKS_ONLINE))
    state = await portal.load(get_container(request).services.http, online=online, refresh=refresh)
    return portal.listing(
        state, q=str(q)[:100], kind=kind, letter=letter[:1], lang=lang, limit=limit, offset=offset
    )


async def _portal_item(request: Request, s: AsyncSession, slug: str) -> dict[str, Any]:
    online = bool(await settings.get_value(s, settings.PACKS_ONLINE))
    state = await portal.load(get_container(request).services.http, online=online)
    for item in state["items"]:
        if item["slug"] == slug:
            found: dict[str, Any] = item
            return found
    raise NotFound("paczka z portalu", slug)


@router.get("/mcp/portal/{slug}")
async def portal_detail(
    slug: str,
    request: Request,
    lang: str = "pl",
    _: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Jedna paczka z katalogu portalu (pełny opis), bez pobierania pliku paczki."""
    return portal.view(await _portal_item(request, s, slug), lang)


@router.get("/mcp/portal/{slug}/pack")
async def portal_pack(
    slug: str,
    request: Request,
    _: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
) -> Any:
    """Surowy plik paczki (dowolny rodzaj) do podglądu i importu we Współdzieleniu. Niczego nie zapisuje."""
    item = await _portal_item(request, s, slug)
    return await portal.fetch_pack(get_container(request).services.http, item)


@router.post("/mcp/portal/{slug}/preview")
async def portal_preview(
    slug: str,
    request: Request,
    _: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Podgląd paczki MCP z portalu: pobiera ``pack.json``, niczego nie zapisuje ani nie uruchamia."""
    item = await _portal_item(request, s, slug)
    if item["kind"] != "mcp":
        raise ValidationFailed(
            "Ten rodzaj paczki instaluje się we Współdzieleniu.",
            [Issue("mcp.portal", "Zły rodzaj.")],
        )
    http = get_container(request).services.http
    raw = await portal.fetch_pack(http, item)
    return await packages.import_preview(s, raw, http.policy)


@router.post("/mcp/portal/{slug}/install", status_code=201)
async def portal_install(
    slug: str,
    body: dict[str, Any],
    request: Request,
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Zapis paczki MCP z portalu przez zwykły import (kolizje wg ``on_conflict``), instalacja serwera osobno."""
    item = await _portal_item(request, s, slug)
    if item["kind"] != "mcp":
        raise ValidationFailed(
            "Ten rodzaj paczki instaluje się we Współdzieleniu.",
            [Issue("mcp.portal", "Zły rodzaj.")],
        )
    http = get_container(request).services.http
    raw = await portal.fetch_pack(http, item)
    result = await packages.import_apply(
        s, p, raw, http.policy, on_conflict=str(body.get("on_conflict", "skip"))[:8]
    )
    await s.commit()
    return result


@router.get("/mcp/agent-packages")
async def list_agent_packages(
    _: Principal = Depends(view), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    return {
        "items": [
            await packages.agent_package_view(s, x["slug"]) for x in packages.agent_packages()
        ]
    }


@router.get("/mcp/agent-packages/{slug}")
async def get_agent_package(
    slug: str, _: Principal = Depends(view), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    return await packages.agent_package_view(s, slug)


@router.get("/mcp/packages/{slug}")
async def get_package(
    slug: str, _: Principal = Depends(view), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    return await packages.get_view(s, slug)


@router.get("/mcp/packages/{slug}/export")
async def export_package(
    slug: str, _: Principal = Depends(manage), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    return await packages.export_package(s, slug)


@router.post("/mcp/packages/{slug}/install", status_code=201)
async def install_package(
    slug: str,
    body: PackageInstall,
    request: Request,
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Instalacja z katalogu: serwer zostaje tylko po udanym wykryciu narzędzi."""
    result = await packages.install(
        s, p, slug, gateway=get_container(request).services, **body.model_dump()
    )
    await s.commit()
    return result


@router.delete("/mcp/packages/{slug}/install", status_code=204)
async def uninstall_package(
    slug: str, p: Principal = Depends(manage), s: AsyncSession = Depends(db_session)
) -> None:
    await packages.uninstall(s, p, slug)
    await s.commit()
