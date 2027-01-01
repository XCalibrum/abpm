# SPDX-License-Identifier: LicenseRef-ABPM
"""API dodatków. Instaluje i usuwa administrator (``server.execute``), listę i interfejs widzi zalogowany.

Trasy samego dodatku są pod ``/api/x/<id>`` i same sprawdzają uprawnienia zależnościami z ``Host``.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.types import ASGIApp, Receive, Scope, Send

from app.core.errors import DomainError, NotFound, install_error_handlers
from app.deps import db_session
from modules import audit, pages
from modules.addons.agent_servers import AgentServers
from modules.addons.deps import addons_of, get_addons
from modules.addons.public import dispatch_public
from modules.addons.service import CATALOG, MAX_ZIP_BYTES, Addons
from modules.guides import service as guides_service
from modules.identity import Permission, Principal
from modules.identity.deps import current_user, require
from modules.services import connectors as service_connectors

__all__ = ["connect_servers", "connect_triggers", "dispatch", "dispatch_public", "router"]
router = APIRouter(prefix="/addons", tags=["addons"])
admin = require(Permission.SERVER_EXECUTE)


def connect_triggers(state: Any) -> None:
    """Węzeł prowadzący pracę w tle: usługi wyzwalające czytają zdarzenia z dodatków."""
    addons = addons_of(state)
    state.container.triggers.addon_stream = addons.trigger_stream
    state.container.triggers.addon_version = addons.version
    state.container.triggers.addon_enabled = addons.enabled


def connect_servers(state: Any) -> None:
    """Każdy węzeł: serwery MCP wyłączonego dodatku nie są uruchamiane, a serwery obsługiwane przez dodatek
    (``agent_servers.py``) działają w bramie MCP."""
    addons = addons_of(state)
    state.container.services.mcp_blocked = addons.blocked_server
    servers = AgentServers(addons, state.container.db.sessionmaker)
    state.container.services.addon_mcp = servers
    state.container.mcp_dynamic.append(servers.load)
    state.container.credential_usage.append(addons.credential_usage)
    state.container.guest_subjects.addon_subject = addons.guest_subject
    state.container.addon_field_owner = addons.field_owner
    pages.ADDON_BLOCKS[:] = [addons]
    service_connectors.PROVIDERS[:] = [addons]
    guides_service.READ_ALOUD[:] = [addons]


def _public(addons: Addons, manifest: dict[str, Any], enabled: bool = True) -> dict[str, Any]:
    addon_id = manifest["id"]
    has_web = (addons.folder(addon_id) / "web" / "index.js").is_file()
    return {
        "id": addon_id,
        "enabled": enabled,
        #: ma wydania na GitHubie, więc da się go stamtąd zaktualizować
        "catalog": addon_id in CATALOG,
        "name": manifest.get("name", addon_id),
        "version": manifest.get("version", ""),
        "description": manifest.get("description", {}),
        "menu": manifest.get("menu"),
        #: interfejs ma ``Layer``: ładowany od razu, widoczny na każdym ekranie
        "layer": bool(manifest.get("layer")),
        #: nazwa źródła zdarzeń na ekranie nowej usługi wyzwalającej, np. ``{"pl": "Urządzenie"}``
        "triggers": manifest.get("triggers"),
        #: pusty: dodatek bez interfejsu (same narzędzia), przeglądarka niczego nie wczytuje
        "web": f"/api/addons/{addon_id}/web/index.js?v={manifest.get('version', '')}"
        if has_web
        else "",
    }


@router.get("")
async def listing(
    addons: Addons = Depends(get_addons), _: Principal = Depends(current_user)
) -> dict[str, Any]:
    installed = [_public(addons, m, addons.enabled(m["id"])) for m in addons.installed()]
    have = {m["id"] for m in installed}
    available = [
        {"id": k, **{f: v[f] for f in ("name", "description", "homepage")}}
        for k, v in CATALOG.items()
        if k not in have
    ]
    return {"installed": installed, "available": available}


@router.get("/updates")
async def updates(
    addons: Addons = Depends(get_addons), _: Principal = Depends(admin)
) -> dict[str, Any]:
    """Czy są nowsze wydania. Osobno od listy, bo pyta GitHuba i nie może wstrzymywać menu."""
    return {"items": await addons.updates()}


async def _register(s: AsyncSession, actor: Principal, addons: Addons, addon_id: str) -> None:
    """To, co dodatek dokłada do XBPM przy instalacji: serwer MCP z narzędziami i komendy lokalne."""
    if not addons.enabled(addon_id):
        return
    loaded = addons.load(addon_id)
    if name := getattr(loaded.router, "agent_server", ""):
        await loaded.host.ensure_agent_server(s, actor, str(name))
    if declared := getattr(loaded.router, "local_commands", None):
        await loaded.host.ensure_local_commands(s, actor, declared)
    await loaded.host.switch_local_commands(s, True)


async def _audit(
    s: AsyncSession, actor: Principal, action: str, addon_id: str, version: str
) -> None:
    audit.record(
        s,
        action=action,
        actor_type=audit.ActorType.USER,
        actor_id=actor.user_id,
        target_type="addon",
        target_id=addon_id,
        data={"version": version},
    )
    await s.commit()


@router.post("/upload")
async def upload(
    request: Request,
    expected: str | None = None,
    addons: Addons = Depends(get_addons),
    p: Principal = Depends(admin),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Treść żądania to plik ZIP dodatku (instalacja bez Internetu). ``expected``: aktualizacja tego dodatku."""
    data = bytearray()
    async for chunk in request.stream():
        data += chunk
        if len(data) > MAX_ZIP_BYTES:
            raise DomainError("addons.invalid", "Paczka jest za duża.", status_code=413)
    manifest = await addons.install_zip(bytes(data), expected)
    await _register(s, p, addons, manifest["id"])
    await _audit(s, p, "addon.install", manifest["id"], str(manifest.get("version", "")))
    return _public(addons, manifest, addons.enabled(manifest["id"]))


@router.post("/{addon_id}/install")
async def install(
    addon_id: str,
    addons: Addons = Depends(get_addons),
    p: Principal = Depends(admin),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Instalacja albo aktualizacja z najnowszego wydania."""
    manifest = await addons.install_from_catalog(addon_id)
    await _register(s, p, addons, addon_id)
    await _audit(s, p, "addon.install", addon_id, str(manifest.get("version", "")))
    return _public(addons, manifest, addons.enabled(addon_id))


async def _switch(
    addon_id: str, enabled: bool, addons: Addons, p: Principal, s: AsyncSession
) -> dict[str, Any]:
    if not enabled and addons.enabled(addon_id):
        await addons.load(addon_id).host.switch_local_commands(s, False)
    manifest = await addons.set_enabled(addon_id, enabled)
    await _register(s, p, addons, addon_id)
    action = "addon.enable" if enabled else "addon.disable"
    await _audit(s, p, action, addon_id, str(manifest.get("version", "")))
    return _public(addons, manifest, enabled)


@router.post("/{addon_id}/enable")
async def enable(
    addon_id: str,
    addons: Addons = Depends(get_addons),
    p: Principal = Depends(admin),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    return await _switch(addon_id, True, addons, p, s)


@router.post("/{addon_id}/disable")
async def disable(
    addon_id: str,
    addons: Addons = Depends(get_addons),
    p: Principal = Depends(admin),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Zatrzymuje dodatek. Kod, dane, serwery MCP i usługi wyzwalające zostają."""
    return await _switch(addon_id, False, addons, p, s)


@router.delete("/{addon_id}", status_code=204)
async def remove(
    addon_id: str,
    addons: Addons = Depends(get_addons),
    p: Principal = Depends(admin),
    s: AsyncSession = Depends(db_session),
) -> None:
    """Usuwa dodatek razem z tym, co dodał do XBPM (serwery MCP). Jego dane zostają na dysku."""
    loaded = addons.load(addon_id, even_disabled=True)
    cleanup = getattr(loaded.router, "uninstall", None)
    if cleanup is not None:
        await cleanup(s, p)
    await loaded.host.remove_agent_servers(s, p)
    await loaded.host.remove_local_commands(s, p)
    await addons.remove(addon_id)
    await _audit(s, p, "addon.remove", addon_id, str(loaded.manifest.get("version", "")))


@router.get("/{addon_id}/web/{path:path}")
async def web(
    addon_id: str,
    path: str,
    addons: Addons = Depends(get_addons),
    _: Principal = Depends(current_user),
) -> FileResponse:
    root = (addons.folder(addon_id) / "web").resolve()
    file = (root / path).resolve()
    if not file.is_relative_to(root) or not file.is_file():
        raise NotFound("plik dodatku", path)
    media = {
        ".js": "text/javascript",
        ".css": "text/css",
        ".png": "image/png",
        ".svg": "image/svg+xml",
    }
    return FileResponse(file, media_type=media.get(file.suffix, "application/octet-stream"))


def dispatch(main: FastAPI) -> ASGIApp:
    """Aplikacja pod ``/api/x``: kieruje żądanie do tras dodatku, ładując go przy pierwszym użyciu."""
    apps: dict[str, tuple[APIRouter, FastAPI]] = {}

    async def app(scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            return
        path = str(scope["path"]).removeprefix(str(scope.get("root_path", "")))
        addon_id = path.lstrip("/").split("/", 1)[0]
        try:
            loaded = addons_of(main.state).load(addon_id)
        except DomainError as exc:
            apps.pop(addon_id, None)  # wyłączony albo usunięty: zwolnij jego trasy
            body = {"error": {"code": exc.code, "message": exc.message, "issues": []}}
            await JSONResponse(body, status_code=exc.status_code)(scope, receive, send)
            return
        cached = apps.get(addon_id)
        if cached is None or cached[0] is not loaded.router:
            sub = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
            install_error_handlers(sub)
            sub.include_router(loaded.router, prefix=f"/{addon_id}")
            cached = apps[addon_id] = (loaded.router, sub)
        cached[1].state.container = main.state.container
        await cached[1](scope, receive, send)

    return app
