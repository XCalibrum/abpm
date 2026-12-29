# SPDX-License-Identifier: LicenseRef-ABPM
"""Cała aplikacja mostu: kilka publicznych adresów, każdy przekazywany na ``/api/bridge/…`` w XBPM.

Most nie zna usług, tokenów ani sekretów i niczego nie zapisuje. O tym, czy usługa jest dostępna z zewnątrz,
i o uwierzytelnieniu (token w adresie, Bearer, podpis HMAC) decyduje XBPM, więc nagłówki i treść żądania idą
dalej bez zmian. Poza listą ``ROUTES`` nie da się przez most sięgnąć do żadnego adresu XBPM.
"""

from __future__ import annotations

import logging
import mimetypes
import re
import ssl
import time
from collections import deque
from collections.abc import AsyncIterator, Mapping
from contextlib import asynccontextmanager
from dataclasses import dataclass
from http.cookiejar import DefaultCookiePolicy
from pathlib import Path
from urllib.parse import urlsplit

import httpx
from starlette.applications import Starlette
from starlette.background import BackgroundTask
from starlette.exceptions import HTTPException
from starlette.requests import ClientDisconnect, Request
from starlette.responses import JSONResponse, RedirectResponse, Response, StreamingResponse
from starlette.routing import Route

log = logging.getLogger("abpm.bridge")

#: publiczny adres (ten sam kształt co w XBPM, więc zmienia się tylko host) i dozwolone metody
ROUTES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("/api/hooks/{token}", ("GET", "POST")),
    ("/api/soap/{token}", ("GET", "POST")),
    ("/api/oauth/token", ("POST",)),
    ("/api/oauth/jwks", ("GET",)),
    # publiczne strony dodatków: czy wolno z zewnątrz, decyduje dodatek (XBPM)
    ("/api/public-x/{addon}/public.js", ("GET",)),
    ("/api/public-x/{addon}/{token}", ("GET", "POST")),
    ("/api/public-x/{addon}/{token}/{p1}", ("GET", "POST")),
    ("/api/public-x/{addon}/{token}/{p1}/{p2}", ("GET", "POST")),
    ("/api/public-x/{addon}/{token}/{p1}/{p2}/{p3}", ("GET", "POST")),
    ("/api/public-forms/{token}", ("GET", "POST")),
    # gość z kodem: prośba o kod, logowanie i wylogowanie (sesja idzie w nagłówku X-XBPM-Guest)
    ("/api/public-forms/{token}/guest/code", ("POST",)),
    ("/api/public-forms/{token}/guest/login", ("POST",)),
    ("/api/public-forms/{token}/guest/logout", ("POST",)),
    # rozmowa w formularzu: odpowiedź na pytanie (odpytywanie) i plik z wyniku procesu
    ("/api/public-forms/{token}/answers/{event_id}", ("GET",)),
    ("/api/public-forms/{token}/answers/{event_id}/files/{artifact_id}", ("GET",)),
    # strony publiczne: dane i działania, które właściciel udostępnił gościom (dostępne z zewnątrz).
    # ``OPTIONS`` to pytanie CORS paczki strony wgranej na serwer właściciela, o zgodzie decyduje XBPM
    ("/api/public-pages/{token}", ("GET", "OPTIONS")),
    ("/api/public-pages/{token}/guest/code", ("POST", "OPTIONS")),
    ("/api/public-pages/{token}/guest/login", ("POST", "OPTIONS")),
    ("/api/public-pages/{token}/guest/logout", ("POST", "OPTIONS")),
    ("/api/public-pages/{token}/pages/{page_id}", ("GET", "OPTIONS")),
    ("/api/public-pages/{token}/pages/{page_id}/images/{image_id}", ("GET", "OPTIONS")),
    (
        "/api/public-pages/{token}/pages/{page_id}/components/{component_id}/data",
        ("GET", "OPTIONS"),
    ),
    (
        "/api/public-pages/{token}/pages/{page_id}/components/{component_id}/records/{record_id}",
        ("GET", "OPTIONS"),
    ),
    (
        "/api/public-pages/{token}/pages/{page_id}/components/{component_id}/media/{record_id}",
        ("GET", "OPTIONS"),
    ),
    (
        "/api/public-pages/{token}/pages/{page_id}/components/{component_id}/form",
        ("GET", "POST", "OPTIONS"),
    ),
    (
        "/api/public-pages/{token}/pages/{page_id}/components/{component_id}/form/{record_id}",
        ("PUT", "OPTIONS"),
    ),
    (
        "/api/public-pages/{token}/pages/{page_id}/components/{component_id}/cards/{record_id}",
        ("PUT", "OPTIONS"),
    ),
    ("/api/form-api/{token}", ("POST", "OPTIONS")),
    ("/api/form-api/{token}/openapi.json", ("GET", "OPTIONS")),
    # API zewnętrzne dla aplikacji (Gmail, Salesforce): token, wylogowanie, API v1, metadane OAuth. Ekranu zgody
    # tu nie ma (otwiera się w przeglądarce osoby, w sieci firmy). Strumień SSE nie przechodzi (most buforuje).
    ("/api/ext/oauth/token", ("POST", "OPTIONS")),
    ("/api/ext/oauth/revoke", ("POST", "OPTIONS")),
    ("/api/ext/v1/me", ("GET", "OPTIONS")),
    ("/api/ext/v1/processes", ("GET", "OPTIONS")),
    ("/api/ext/v1/runs", ("GET", "POST", "OPTIONS")),
    ("/api/ext/v1/runs/{token}", ("GET", "OPTIONS")),
    ("/api/ext/v1/runs/{run_id}/artifacts/{artifact_id}", ("GET", "OPTIONS")),
    ("/api/ext/v1/runs/{run_id}/knowledge", ("GET", "OPTIONS")),
    ("/api/ext/v1/tasks", ("GET", "OPTIONS")),
    # reszta API aplikacji XBPM Desktop (PWA pod adresem mostu): zadania, pliki, agenci, rozmowy i powiadomienia.
    # Strumienie zdarzeń (``.../events``) most przekazuje na bieżąco, a XBPM dopuszcza je tylko po włączeniu
    # w Ustawieniach (przełącznik „przez most”).
    ("/api/ext/v1/push", ("PUT", "DELETE")),
    ("/api/ext/v1/runs/{run_id}/events", ("GET",)),
    ("/api/ext/v1/tasks/events", ("GET",)),
    ("/api/ext/v1/tasks/{task_id}", ("GET",)),
    ("/api/ext/v1/tasks/{task_id}/decision", ("POST",)),
    ("/api/ext/v1/tasks/{task_id}/claim", ("POST", "DELETE")),
    ("/api/ext/v1/tasks/{task_id}/claim/renew", ("POST",)),
    ("/api/ext/v1/files", ("POST",)),
    ("/api/ext/v1/files/{file_id}", ("GET",)),
    ("/api/ext/v1/agents", ("GET",)),
    ("/api/ext/v1/agents/{agent_id}/conversations", ("POST",)),
    ("/api/ext/v1/conversations", ("GET",)),
    ("/api/ext/v1/conversations/{conv_id}", ("GET", "PATCH", "DELETE")),
    ("/api/ext/v1/conversations/{conv_id}/messages", ("POST",)),
    ("/api/ext/v1/conversations/{conv_id}/cancel", ("POST",)),
    ("/api/ext/v1/conversations/{conv_id}/messages/{run_id}/events", ("GET",)),
    # API danych: klient API (client credentials, token z /api/ext/oauth/token) pobiera rekordy obiektów
    ("/api/ext/v1/objects", ("GET", "OPTIONS")),
    ("/api/ext/v1/objects/{object_id}/records", ("GET", "OPTIONS")),
    ("/api/ext/v1/objects/{object_id}/records/{token}", ("GET", "OPTIONS")),
    ("/api/ext/v1/data/openapi.json", ("GET", "OPTIONS")),
    ("/api/ext/v1/openapi.json", ("GET",)),
    ("/.well-known/oauth-authorization-server", ("GET",)),
)
_TOKEN = re.compile(r"[A-Za-z0-9_-]{1,200}")
#: nagłówki, które nie przechodzą dalej: dotyczą jednego połączenia, niosą sesję przeglądarki albo udają
#: informacje o nadawcy (``X-Forwarded-*`` most ustawia sam)
_DROP_REQUEST = frozenset(
    {
        "accept-encoding",
        "connection",
        "content-length",
        "cookie",
        "expect",
        "forwarded",
        "host",
        "keep-alive",
        "proxy-authorization",
        "proxy-connection",
        "te",
        "trailer",
        "transfer-encoding",
        "upgrade",
        "x-real-ip",
    }
)
#: z odpowiedzi XBPM przechodzi też zgoda CORS: o stronach, które mogą wołać API formularza, decyduje usługa
_KEEP_RESPONSE = (
    "content-type",
    "content-disposition",
    "content-range",
    "accept-ranges",
    "www-authenticate",
    "retry-after",
    "cache-control",
    "access-control-allow-origin",
    "access-control-allow-methods",
    "access-control-allow-headers",
    "access-control-max-age",
    "vary",
)
#: strumienie zdarzeń (SSE): przekazywane na bieżąco, nie buforowane
_STREAM_SUFFIX = "/events"
#: jak długo most czeka na kolejną porcję strumienia (XBPM trzyma strumień do 10 minut)
_STREAM_READ_TIMEOUT = 660.0
#: jak długo most pamięta odpowiedź XBPM na pytanie, czy wolno udostępniać XBPM Desktop
_DESKTOP_TTL = 30.0
_DESKTOP_DIR = Path(__file__).parent / "static" / "desktop"
_SAFE_HEADERS = {"X-Content-Type-Options": "nosniff", "Cache-Control": "no-store"}


_STATIC = Path(__file__).parent / "static"
_ASSETS = {
    name: ((_STATIC / name).read_bytes(), media)
    for name, media in (
        ("form.html", "text/html"),
        ("form.js", "text/javascript"),
        ("form.css", "text/css"),
        ("x.html", "text/html"),
        ("x.js", "text/javascript"),
    )
}
#: strona formularza ładuje tylko własne pliki (obrazki motywu są wpisane w CSS), a adres z tokenem nie wycieka w ``Referer``
_PAGE_HEADERS = {
    **_SAFE_HEADERS,
    "Content-Security-Policy": "default-src 'self'; img-src 'self' data:; base-uri 'none'; frame-ancestors 'none'; form-action 'self'",
    "Referrer-Policy": "no-referrer",
}


#: strona dodatku jak w XBPM: style może ustawiać z kodu
_ADDON_HEADERS = {
    **_PAGE_HEADERS,
    "Content-Security-Policy": "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; "
    "base-uri 'none'; frame-ancestors 'none'; form-action 'self'",
}


@dataclass(frozen=True)
class Config:
    #: adres XBPM widziany z mostu, np. ``http://api:8000`` albo ``https://xbpm.firma.lan``
    target: str
    host: str = "127.0.0.1"
    port: int = 8190
    #: własny certyfikat CA (PEM), gdy XBPM ma certyfikat firmowy
    ca_file: str = ""
    timeout: float = 30.0
    #: największe przyjmowane żądanie (webhook z plikami)
    max_body: int = 10 * 1024 * 1024
    #: żądania na minutę z jednego adresu IP
    rate_limit: int = 600
    #: adresy serwerów pośredniczących przed mostem, których ``X-Forwarded-For`` jest wiarygodny
    forwarded_allow_ips: str = "127.0.0.1"

    @classmethod
    def from_env(cls, env: Mapping[str, str]) -> Config:
        def get(name: str, default: str = "") -> str:
            return env.get(f"ABPM_BRIDGE_{name}", "").strip() or default

        target = get("TARGET").rstrip("/")
        parts = urlsplit(target)
        if parts.scheme not in ("http", "https") or not parts.netloc or parts.query:
            raise ValueError(
                "Ustaw ABPM_BRIDGE_TARGET na adres XBPM, np. https://xbpm.firma.lan albo http://api:8000."
            )
        return cls(
            target=target,
            host=get("HOST", cls.host),
            port=int(get("PORT", str(cls.port))),
            ca_file=get("CA_FILE"),
            timeout=float(get("TIMEOUT", str(cls.timeout))),
            max_body=int(float(get("MAX_BODY_MB", "10")) * 1024 * 1024),
            rate_limit=int(get("RATE_LIMIT", str(cls.rate_limit))),
            forwarded_allow_ips=get("FORWARDED_ALLOW_IPS", cls.forwarded_allow_ips),
        )


class RateLimiter:
    """Okno przesuwne w pamięci. Liczba śledzonych adresów jest ograniczona, żeby zalanie nie zjadło pamięci."""

    def __init__(self, limit: int, window: float = 60.0, max_keys: int = 10_000) -> None:
        self.limit, self.window, self.max_keys = limit, window, max_keys
        self._hits: dict[str, deque[float]] = {}

    def allow(self, key: str) -> bool:
        now = time.monotonic()
        hits = self._hits.get(key)
        if hits is None:
            if len(self._hits) >= self.max_keys:
                self._hits = {
                    k: v for k, v in self._hits.items() if v and now - v[-1] < self.window
                }
            if len(self._hits) >= self.max_keys:
                return False
            hits = self._hits[key] = deque()
        while hits and now - hits[0] >= self.window:
            hits.popleft()
        if len(hits) >= self.limit:
            return False
        hits.append(now)
        return True


def _error(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(
        {"error": {"code": code, "message": message, "issues": []}},
        status_code=status,
        headers=_SAFE_HEADERS,
    )


async def _read(request: Request, limit: int) -> bytes | None:
    """Treść żądania albo ``None``, gdy przekracza limit (liczony w trakcie, nie tylko z ``Content-Length``)."""
    declared = request.headers.get("content-length", "")
    if declared.isdigit() and int(declared) > limit:
        return None
    body = bytearray()
    async for chunk in request.stream():
        body += chunk
        if len(body) > limit:
            return None
    return bytes(body)


def _forward_headers(request: Request) -> list[tuple[str, str]]:
    listed = {h.strip().lower() for h in request.headers.get("connection", "").split(",")}
    out = [
        (name, value)
        for name, value in request.headers.items()
        if name not in _DROP_REQUEST and name not in listed and not name.startswith("x-forwarded-")
    ]
    if request.client:
        out.append(("x-forwarded-for", request.client.host))
    out.append(("x-forwarded-proto", request.url.scheme))
    out.append(("accept-encoding", "identity"))
    return out


def create_app(config: Config, transport: httpx.AsyncBaseTransport | None = None) -> Starlette:
    limiter = RateLimiter(config.rate_limit)

    @asynccontextmanager
    async def lifespan(app: Starlette) -> AsyncIterator[None]:
        verify = ssl.create_default_context(cafile=config.ca_file) if config.ca_file else True
        async with httpx.AsyncClient(
            transport=transport,
            verify=verify,
            timeout=config.timeout,
            follow_redirects=False,
            # most łączy się z siecią wewnętrzną, ustawienia proxy systemu nie mogą go wyprowadzić na zewnątrz
            trust_env=False,
        ) as client:
            # żadnych ciasteczek między żądaniami różnych nadawców
            client.cookies.jar.set_policy(DefaultCookiePolicy(allowed_domains=[]))
            app.state.client = client
            yield

    async def forward(request: Request) -> Response:
        if not limiter.allow(request.client.host if request.client else ""):
            return _error(429, "bridge.rate_limited", "Zbyt wiele żądań. Zwolnij.")
        token = request.path_params.get("token")
        if not all(_TOKEN.fullmatch(str(v)) for v in request.path_params.values()):
            return _error(404, "bridge.not_found", "Nie ma takiego adresu.")
        try:
            body = await _read(request, config.max_body)
        except ClientDisconnect:
            return Response(status_code=400)
        if body is None:
            return _error(413, "bridge.too_large", "Zbyt duży ładunek.")
        path = request.scope["path"].removeprefix("/api/").lstrip("/")
        url = httpx.URL(f"{config.target}/api/bridge/{path}")
        if query := request.scope["query_string"]:
            url = url.copy_with(query=query)
        client: httpx.AsyncClient = request.app.state.client
        # w logu bez tokena: adres webhooka jest sekretem
        shown = request.scope["path"].replace(token, "***") if token else request.scope["path"]
        stream = request.scope["path"].endswith(_STREAM_SUFFIX)
        try:
            if stream:
                upstream = await client.send(
                    client.build_request(
                        request.method,
                        url,
                        headers=_forward_headers(request),
                        content=body,
                        timeout=httpx.Timeout(config.timeout, read=_STREAM_READ_TIMEOUT),
                    ),
                    stream=True,
                )
            else:
                upstream = await client.request(
                    request.method, url, headers=_forward_headers(request), content=body
                )
        except httpx.TimeoutException:
            log.warning("%s %s: XBPM nie odpowiedział w czasie", request.method, shown)
            return _error(504, "bridge.timeout", "Usługa nie odpowiedziała. Ponów za chwilę.")
        except httpx.HTTPError as exc:
            log.warning(
                "%s %s: brak połączenia z XBPM (%s)", request.method, shown, type(exc).__name__
            )
            return _error(
                502, "bridge.unreachable", "Usługa chwilowo niedostępna. Ponów za chwilę."
            )
        log.info("%s %s -> %s", request.method, shown, upstream.status_code)
        headers = dict(_SAFE_HEADERS)
        for name in _KEEP_RESPONSE:
            if value := upstream.headers.get(name):
                headers[name.title()] = value
        if request.scope["path"].startswith("/api/soap/"):
            # WSDL i XSD to pliki od użytkownika: przeglądarka nie może w nich uruchomić skryptu
            headers["Content-Security-Policy"] = (
                "default-src 'none'; frame-ancestors 'none'; sandbox"
            )
        if stream:
            headers["X-Accel-Buffering"] = "no"
            return StreamingResponse(
                upstream.aiter_raw(),
                status_code=upstream.status_code,
                headers=headers,
                background=BackgroundTask(upstream.aclose),
            )
        return Response(upstream.content, status_code=upstream.status_code, headers=headers)

    # -inf: zegar liczy od startu maszyny, więc zero oznaczałoby „sprawdzone przed chwilą” tuż po jej uruchomieniu
    desktop_seen: list[float | bool] = [float("-inf"), False]

    async def desktop_allowed(request: Request) -> bool:
        """XBPM decyduje (Ustawienia), czy most udostępnia stronę XBPM Desktop. Odpowiedź żyje chwilę w pamięci."""
        now = time.monotonic()
        if now - float(desktop_seen[0]) < _DESKTOP_TTL:
            return bool(desktop_seen[1])
        client: httpx.AsyncClient = request.app.state.client
        try:
            reply = await client.get(f"{config.target}/api/bridge/ext/desktop-web")
            allowed = reply.status_code == 204
        except httpx.HTTPError:
            allowed = False
        desktop_seen[0], desktop_seen[1] = now, allowed
        return allowed

    async def desktop_redirect(_: Request) -> Response:
        return RedirectResponse("/desktop/", status_code=308)

    async def desktop_page(request: Request) -> Response:
        """Kopia XBPM Desktop (PWA). Adres bez pliku daje ``index.html`` (aplikacja sama czyta adres po ``#``)."""
        if not limiter.allow(request.client.host if request.client else ""):
            return _error(429, "bridge.rate_limited", "Zbyt wiele żądań. Zwolnij.")
        if not await desktop_allowed(request):
            return _error(404, "bridge.not_found", "Nie ma takiego adresu.")
        rel = request.path_params.get("path", "")
        root = _DESKTOP_DIR.resolve()
        target = (root / rel).resolve() if rel else root / "index.html"
        if not target.is_relative_to(root):
            return _error(404, "bridge.not_found", "Nie ma takiego adresu.")
        if not target.is_file():
            if "." in rel.rsplit("/", 1)[-1]:
                return _error(404, "bridge.not_found", "Nie ma takiego adresu.")
            target = root / "index.html"
            if not target.is_file():
                return _error(404, "bridge.not_found", "Nie ma takiego adresu.")
        media = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
        if target.suffix == ".webmanifest":
            media = "application/manifest+json"
        headers = {"X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer"}
        immutable = rel.startswith("assets/")
        headers["Cache-Control"] = (
            "public, max-age=31536000, immutable" if immutable else "no-cache"
        )
        if target.name == "sw.js":
            headers["Service-Worker-Allowed"] = "/desktop/"
        return Response(target.read_bytes(), media_type=media, headers=headers)

    async def health(_: Request) -> Response:
        return JSONResponse({"ok": True}, headers=_SAFE_HEADERS)

    async def form_page(request: Request) -> Response:
        # sama strona, bez danych: definicję pól pobiera z /api/public-forms/{token}
        if not _TOKEN.fullmatch(request.path_params["token"]):
            return _error(404, "bridge.not_found", "Nie ma takiego adresu.")
        name = request.path_params.get("asset", "form.html")
        body, media = _ASSETS[name]
        return Response(body, media_type=media, headers=_PAGE_HEADERS)

    async def addon_page(request: Request) -> Response:
        if not all(_TOKEN.fullmatch(str(v)) for v in request.path_params.values()):
            return _error(404, "bridge.not_found", "Nie ma takiego adresu.")
        body, media = _ASSETS["x.html"]
        return Response(body, media_type=media, headers=_ADDON_HEADERS)

    async def asset(request: Request) -> Response:
        found = _ASSETS.get(request.path_params["asset"])
        if found is None:
            return _error(404, "bridge.not_found", "Nie ma takiego adresu.")
        return Response(found[0], media_type=found[1], headers=_PAGE_HEADERS)

    async def http_error(_: Request, exc: Exception) -> Response:
        status = exc.status_code if isinstance(exc, HTTPException) else 500
        if status == 405:
            return _error(405, "bridge.method", "Niedozwolona metoda.")
        return _error(404, "bridge.not_found", "Nie ma takiego adresu.")

    return Starlette(
        routes=[
            Route("/health", health, methods=["GET"]),
            Route("/public/form/{token}", form_page, methods=["GET"]),
            Route("/public/x/{addon}/{token}", addon_page, methods=["GET"]),
            Route("/public/assets/{asset}", asset, methods=["GET"]),
            Route("/desktop", desktop_redirect, methods=["GET"]),
            Route("/desktop/", desktop_page, methods=["GET"]),
            Route("/desktop/{path:path}", desktop_page, methods=["GET"]),
            *(Route(path, forward, methods=list(methods)) for path, methods in ROUTES),
        ],
        exception_handlers={HTTPException: http_error},
        lifespan=lifespan,
    )
