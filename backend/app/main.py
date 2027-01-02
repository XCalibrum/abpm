# SPDX-License-Identifier: LicenseRef-ABPM
"""Aplikacja FastAPI."""

from __future__ import annotations

import asyncio
import contextlib
import logging
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from starlette.types import Receive, Scope, Send

import app.models  # noqa: F401  — rejestruje tabele modułów
from app import database_move, first_admin, seed_dev
from app.api.autostart import router as autostart_router
from app.api.database import router as database_router
from app.api.health import router as health_router
from app.api.internal import router as internal_router
from app.api.internal import start_background, stop_background
from app.api.logs import router as logs_router
from app.api.update import router as update_router
from app.core import access_log, memlog, nodes
from app.core.bodylimit import BodyLimitMiddleware
from app.core.config import Settings, get_settings
from app.core.csrf import CsrfGuardMiddleware
from app.core.errors import install_error_handlers
from app.core.locale import LocaleMiddleware
from app.core.maintenance import MaintenanceMiddleware
from app.core.nulguard import NulGuardMiddleware
from app.element_refs import router as element_refs_router
from app.leader import leader_loop
from app.version import VERSION
from app.web import mount_web
from app.wiring import Container, build_container
from modules import builder
from modules.addons.deps import addons_of
from modules.addons.router import connect_servers as connect_addon_servers
from modules.addons.router import dispatch as addon_dispatch
from modules.addons.router import dispatch_public as addon_public
from modules.addons.router import router as addons_router
from modules.agents.router import router as agents_router
from modules.artifacts.router import router as artifacts_router
from modules.attention.router import router as attention_router
from modules.audit.router import router as audit_router
from modules.autonomy.router import router as autonomy_router
from modules.builder.router import router as builder_router
from modules.chat.router import router as chat_router
from modules.comments.router import router as comments_router
from modules.compiler.router import router as compiler_router
from modules.credentials.router import router as credentials_router
from modules.effects.router import router as effects_router
from modules.engine.router import forms_router
from modules.engine.router import router as engine_router
from modules.external_api.router import ExtCorsMiddleware
from modules.external_api.router import bridge as ext_bridge_router
from modules.external_api.router import public as ext_public_router
from modules.external_api.router import router as ext_router
from modules.external_api.router import well_known as ext_well_known_router
from modules.files.router import icons_router, images_router
from modules.files.router import router as files_router
from modules.form_library.router import router as form_library_router
from modules.guests.router import catalog_router as guest_catalog_router
from modules.guests.router import router as guests_router
from modules.guides.router import router as guides_router
from modules.harvester.router import router as harvester_router
from modules.human.router import results_router as human_results_router
from modules.human.router import router as human_router
from modules.identity.deps import COOKIE
from modules.identity.router import router as identity_router
from modules.immunity.router import router as immunity_router
from modules.knowledge.router import router as knowledge_router
from modules.library.router import router as library_router
from modules.links.router import router as links_router
from modules.local_commands.router import router as local_commands_router
from modules.mcp_gateway.router import router as mcp_router
from modules.objects.router import router as objects_router
from modules.pages import CORS_PREFIXES as PAGE_CORS
from modules.pages import KIOSK_COOKIE, PageCorsMiddleware
from modules.pages.router import bridge_router as pages_bridge_router
from modules.pages.router import kiosk_router as pages_kiosk_router
from modules.pages.router import public_router as pages_public_router
from modules.pages.router import router as pages_router
from modules.presence.router import router as presence_router
from modules.processes.router import router as processes_router
from modules.quick_actions.router import router as quick_actions_router
from modules.repair.router import router as repair_router
from modules.runtime.router import (
    activity_router,
    limits_router,
    live_router,
    models_router,
    usage_router,
)
from modules.runtime.router import router as runs_router
from modules.services.router import router as services_router
from modules.settings.router import router as settings_router
from modules.sharing.router import router as sharing_router
from modules.sources.router import router as sources_router
from modules.traces.router import router as traces_router
from modules.transfer.router import router as transfer_router
from modules.translations.router import router as translations_router
from modules.triggers.router import bridge as bridge_router
from modules.triggers.router import public as hooks_router
from modules.triggers.router import router as triggers_router
from modules.twin.router import router as twin_router
from modules.view_assistant.router import router as view_assistant_router

API_PREFIX = "/api"
#: trasy bez logowania, które same sprawdzają token (webhooki, formularze publiczne, OAuth, most)
PUBLIC_PATHS = (
    "/hooks/",
    "/immunity/shell/",
    "/soap/",
    "/public-forms/",
    "/public-pages/",
    "/public-x/",
    "/form-api/",
    "/oauth/",
    "/bridge/",
    "/ext/oauth/token",
    "/ext/oauth/revoke",
    "/ext/v1/",
)
#: adresy z własną zgodą CORS (lista stron w usłudze wyzwalającej), których ogólne ustawienie nie dotyczy
OWN_CORS = (
    f"{API_PREFIX}/form-api/",
    f"{API_PREFIX}/bridge/form-api/",
    *ExtCorsMiddleware.prefixes(),
    *PAGE_CORS,
)


class _AppCors(CORSMiddleware):
    """CORS aplikacji, z pominięciem API formularzy: o tym, która strona może je wołać, decyduje usługa."""

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and str(scope.get("path", "")).startswith(OWN_CORS):
            await self.app(scope, receive, send)
            return
        await super().__call__(scope, receive, send)


SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "no-store",
    "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'",
    "Cross-Origin-Opener-Policy": "same-origin",
    "Cross-Origin-Resource-Policy": "same-origin",
    "Permissions-Policy": "camera=(), microphone=(self), geolocation=(), payment=(), usb=()",
}
#: tylko w produkcji (za TLS): przeglądarka przez rok nie zejdzie na HTTP
HSTS = "max-age=31536000"


def _settings_of(scope: Scope, fallback: Settings) -> Settings:
    """Ustawienia kontenera aplikacji (testy i przełącznik logowania zmieniają je w trakcie działania)."""
    container = getattr(scope["app"].state, "container", None)
    return container.settings if container is not None else fallback


def create_app(settings: Settings | None = None, container: Container | None = None) -> FastAPI:
    settings = settings or get_settings()
    if settings.database_url.startswith("sqlite"):
        Path(settings.data_dir).mkdir(parents=True, exist_ok=True)
    docs_public = settings.env != "prod" or settings.public_api_docs
    logging.basicConfig(level=logging.INFO)
    memlog.install()
    access_log.install()  # tokeny webhooków i formularzy w ścieżce nie trafiają do logu
    if settings.env == "dev":
        logging.getLogger("abpm").setLevel(logging.DEBUG)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        c = container or build_container(settings)
        app.state.container = c
        c.app_ref[:] = [app]
        connect_addon_servers(app.state)
        # narzędzia agentów z dodatków (A21): przebiegi i brama MCP
        builder.connect_addon_tools(
            c.runs,
            c.mcp_dynamic,
            c.mcp_builtins,
            c.db.sessionmaker,
            lambda: addons_of(app.state).agent_tools(),
        )
        app.state.ticker = None

        async def elected() -> None:
            if settings.auth_enabled and settings.env == "dev":
                await seed_dev.seed(c.db.sessionmaker)  # konta z .secret/logowanie.md (jeśli jest)
            if settings.auth_enabled:
                await first_admin.ensure(c.db.sessionmaker, settings)

        # dzierżawy przebiegów odnawia każdy węzeł (także „standby”), bo prowadzi przebiegi z żądań HTTP
        app.state.lease_tasks = [
            asyncio.create_task(c.runs.lease_loop()),
            asyncio.create_task(c.engine.lease_loop()),
        ]
        # baza wybrana w Ustawieniach: przełączenie na innym węźle i przerwa na przenoszenie
        app.state.lease_tasks.append(asyncio.create_task(database_move.watch_loop(app.state)))
        if settings.node_role == "primary":
            await elected()
            # uruchomienia sprzed restartu nie mają już procesu; zegar budzi przebiegi po czasie oczekiwania
            await start_background(app.state)
        elif settings.node_role == "auto":
            app.state.leader_task = asyncio.create_task(leader_loop(app.state, settings, elected))
        try:
            yield
        finally:
            for task in [*app.state.lease_tasks, getattr(app.state, "leader_task", None)]:
                if task is not None:
                    task.cancel()
            stopped = stop_background(app.state)
            await asyncio.gather(*stopped, return_exceptions=True)
            if settings.node_role == "auto":
                with contextlib.suppress(Exception):
                    await nodes.release(
                        c.db.sessionmaker
                    )  # następca nie czeka na wygaśnięcie dzierżawy
            await c.runs.live.close()  # ramka `bye`: klienci łączą się z nowym węzłem
            await c.engine.shutdown()
            await c.close()

    app = FastAPI(
        title="XBPM API",
        version=VERSION,
        lifespan=lifespan,
        docs_url=f"{API_PREFIX}/docs" if docs_public else None,
        openapi_url=f"{API_PREFIX}/openapi.json" if docs_public else None,
        redoc_url=None,
    )
    install_error_handlers(app)
    if container is not None:
        container.app_ref[:] = [app]
    app.add_middleware(LocaleMiddleware)
    app.add_middleware(NulGuardMiddleware)
    # przenoszenie bazy (app.database_move): odczyt działa, zapis dostaje 503. Przerwanie przenoszenia też.
    app.add_middleware(
        MaintenanceMiddleware, exempt=(f"{API_PREFIX}/database", f"{API_PREFIX}/internal")
    )
    # paczka aktualizacji ma własny limit liczony w trakcie odbioru (app.updates.MAX_UPLOAD_BYTES)
    app.add_middleware(BodyLimitMiddleware, exempt=(f"{API_PREFIX}/update/archive",))
    # bez logowania każde żądanie ma prawa administratora: obca strona ani obca domena wskazująca na ten
    # komputer nie mogą go wysłać (trasy publiczne z tokenem zostają otwarte, lista hostów tylko w ``dev``)
    app.add_middleware(
        CsrfGuardMiddleware,
        cookie=COOKIE,
        also=(KIOSK_COOKIE,),
        trusted_origins=settings.cors_origins,
        open_mode=lambda scope: not _settings_of(scope, settings).auth_enabled,
        public_prefixes=tuple(f"{API_PREFIX}{p}" for p in PUBLIC_PATHS),
        allowed_hosts=(
            [urlsplit(o).netloc for o in settings.cors_origins]
            if settings.env == "dev" and not settings.auth_enabled
            else None
        ),
    )
    app.add_middleware(ExtCorsMiddleware)
    app.add_middleware(PageCorsMiddleware)
    app.add_middleware(
        _AppCors,
        allow_origins=settings.cors_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type", "Accept-Language"],
        expose_headers=["X-Export-Truncated", "Content-Disposition"],
    )

    @app.middleware("http")
    async def security_headers(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        response = await call_next(request)
        if not request.url.path.startswith(f"{API_PREFIX}/docs"):
            # strona publiczna z listą stron do ramki (``app.web``): o ramce decyduje wtedy CSP frame-ancestors
            framed = getattr(request.state, "framed", False)
            for k, v in SECURITY_HEADERS.items():
                if framed and k == "X-Frame-Options":
                    continue
                response.headers.setdefault(k, v)
        if settings.env == "prod" and settings.secure_cookies:
            response.headers.setdefault("Strict-Transport-Security", HSTS)
        return response

    for r in (
        health_router,
        update_router,
        database_router,
        autostart_router,
        logs_router,
        internal_router,
        identity_router,
        audit_router,
        settings_router,
        local_commands_router,
        credentials_router,
        services_router,
        mcp_router,
        agents_router,
        runs_router,
        activity_router,
        limits_router,
        usage_router,
        live_router,
        models_router,
        chat_router,
        view_assistant_router,
        builder_router,
        artifacts_router,
        processes_router,
        repair_router,
        human_router,
        presence_router,
        attention_router,
        human_results_router,
        engine_router,
        effects_router,
        traces_router,
        immunity_router,
        autonomy_router,
        compiler_router,
        harvester_router,
        twin_router,
        forms_router,
        knowledge_router,
        sources_router,
        objects_router,
        quick_actions_router,
        files_router,
        icons_router,
        images_router,
        pages_router,
        pages_public_router,
        pages_bridge_router,
        pages_kiosk_router,
        form_library_router,
        library_router,
        links_router,
        element_refs_router,
        addons_router,
        guests_router,
        guest_catalog_router,
        guides_router,
        translations_router,
        transfer_router,
        sharing_router,
        comments_router,
        triggers_router,
        hooks_router,
        bridge_router,
        ext_router,
        ext_public_router,
        ext_bridge_router,
    ):
        app.include_router(r, prefix=API_PREFIX)
    app.include_router(ext_well_known_router)
    app.mount(f"{API_PREFIX}/x", addon_dispatch(app))
    # publiczne strony dodatków, bez logowania (token sprawdza dodatek), także przez most
    app.mount(f"{API_PREFIX}/public-x", addon_public(app))
    app.mount(f"{API_PREFIX}/bridge/public-x", addon_public(app, via_bridge=True))
    # dodatki z trasami dla aplikacji (A35)
    app.state.client_addons = lambda: addons_of(app.state)
    # rodzaje udostępnianych zasobów z dodatków
    app.state.external_kinds = lambda kind: addons_of(app.state).share_kind(kind)
    if settings.web_dir:
        mount_web(app, Path(settings.web_dir))
    return app
