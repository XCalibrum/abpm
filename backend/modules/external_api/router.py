# SPDX-License-Identifier: LicenseRef-ABPM
"""Trasy API zewnętrznego.

- ``/api/ext/oauth/request`` i ``/authorize``: strona zgody w UI XBPM (sesja zalogowanej osoby),
- ``/api/ext/oauth/token`` i ``/revoke``: wołane przez aplikację (bez sesji, limit prób),
- ``/api/ext/grants``: „Połączone aplikacje” na koncie,
- ``/api/ext/v1/*``: stabilne API dla aplikacji (token Bearer z zakresem),
- ``/.well-known/oauth-authorization-server``: metadane serwera (RFC 8414).
"""

from __future__ import annotations

import asyncio
import base64
import binascii
import json
import logging
from collections.abc import AsyncIterator
from typing import Any, Literal
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, File, Query, Request, Response, UploadFile
from fastapi.openapi.utils import get_openapi
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import Conflict, DomainError, NotFound
from app.core.ratelimit import RateLimiter
from app.deps import db_session, get_container
from app.version import VERSION
from app.wiring import Container
from modules import files, settings
from modules.external_api import (
    addon_api,
    agent_chat,
    api,
    clients,
    data_clients,
    data_router,
    oauth,
    push,
)
from modules.external_api.cors import ExtCorsMiddleware
from modules.external_api.deps import Caller, api_base, ensure_enabled, scope, web_base
from modules.identity import Permission, Principal
from modules.identity.deps import current_user, require
from modules.sources import relations, viewer_of

log = logging.getLogger("abpm.ext")

__all__ = ["ExtCorsMiddleware", "bridge", "public", "router", "well_known"]

#: trasy dla UI XBPM (sesja): ekran zgody i „Połączone aplikacje”. Nigdy przez most.
router = APIRouter(prefix="/ext", tags=["external_api"])
#: trasy wołane przez aplikacje (token, API v1), także przez most, gdy włączony
public = APIRouter(prefix="/ext", tags=["external_api"])
v1 = APIRouter(prefix="/v1", tags=["external_api"])
well_known = APIRouter(tags=["external_api"])

#: próby na punkcie tokenu: z jednego adresu i dla jednego klienta (kod i token odświeżający to 256 bitów, limit
#: chroni bazę i dziennik przed zalewaniem)
_token_by_ip = RateLimiter(60)
_token_by_client = RateLimiter(600)
#: najdłużej trzymany strumień zdarzeń przebiegu (aplikacja łączy się ponownie)
SSE_SECONDS = 600
SSE_POLL = 1.0
#: jak często strumień zadań sprawdza zbiór otwartych zadań osoby (jedno zapytanie na połączenie)
TASK_POLL = 3.0


def _ip(request: Request) -> str | None:
    return request.client.host if request.client else None


async def bridge_public_url(request: Request, s: AsyncSession) -> str:
    """Publiczny adres mostu (Ustawienia, a gdy pusty ``ABPM_BRIDGE_PUBLIC_URL``) albo pusty napis."""
    configured = str(await settings.get_value(s, settings.BRIDGE_URL)).strip().rstrip("/")
    return (configured or get_container(request).settings.bridge_public_url or "").rstrip("/")


async def desktop_web_on_bridge(request: Request, s: AsyncSession) -> bool:
    """Administrator udostępnił XBPM Desktop (PWA) przez most: API, most, kanał pulpitu i sam przełącznik włączone."""
    keys = (
        settings.EXT_ENABLED,
        settings.EXT_BRIDGE,
        settings.BRIDGE_ENABLED,
        settings.EXT_CHANNELS_DESKTOP,
        settings.EXT_DESKTOP_WEB_BRIDGE,
    )
    for key in keys:
        if not await settings.get_value(s, key):
            return False
    return bool(await bridge_public_url(request, s))


class AuthorizeIn(BaseModel):
    client_id: str = Field(default="", max_length=60)
    redirect_uri: str = Field(default="", max_length=500)
    response_type: str = Field(default="", max_length=20)
    scope: str = Field(default="", max_length=200)
    #: Salesforce (Auth Provider) wysyła ok. 800 znaków, RFC 6749 nie ogranicza długości
    state: str = Field(default="", max_length=2048)
    code_challenge: str = Field(default="", max_length=200)
    code_challenge_method: str = Field(default="", max_length=10)
    approve: bool = False


async def own_origins(request: Request, s: AsyncSession) -> frozenset[str]:
    """Źródła samego XBPM: adres z Ustawień, adres żądania i źródło strony, z której przeglądarka woła API."""
    found = {
        await web_base(request, s),
        str(request.base_url).rstrip("/"),
        request.headers.get("origin", ""),
    }
    if await desktop_web_on_bridge(request, s):
        found.add(await bridge_public_url(request, s))
    out: set[str] = set()
    for url in found:
        parts = urlsplit(url.strip())
        if parts.scheme and parts.netloc:
            out.add(f"{parts.scheme}://{parts.netloc}".lower())
    return frozenset(out)


def _query(body: AuthorizeIn) -> dict[str, str]:
    return body.model_dump(exclude={"approve"})


@router.post("/oauth/request")
async def authorize_request(
    body: AuthorizeIn,
    request: Request,
    me: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Co pokazać na ekranie zgody: nazwa aplikacji i zakresy. Błąd, który wolno odesłać aplikacji, wraca jako
    ``redirect`` (strona przekierowuje bez pytania)."""
    await ensure_enabled(request, s)
    try:
        req = await oauth.check_request(s, _query(body), await own_origins(request, s))
    except oauth.RedirectError as exc:
        return {"redirect": exc.redirect}
    return {
        "client": {"id": req.client.id, "name": req.client.name},
        "scopes": [{"key": k, "label": clients.SCOPES[k]} for k in req.scopes],
        "user": {"username": me.username, "display_name": me.display_name},
        # aplikacja na telefon ma adres bez hosta (``pl.calibrum.xbpm:/oauth``), wtedy pokazujemy schemat
        "redirect_host": urlsplit(req.redirect_uri).netloc or urlsplit(req.redirect_uri).scheme,
    }


@router.post("/oauth/authorize")
async def authorize(
    body: AuthorizeIn,
    request: Request,
    me: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
) -> dict[str, str]:
    """Zgoda albo odmowa. Zwraca adres powrotu do aplikacji (z kodem albo z ``error=access_denied``)."""
    await ensure_enabled(request, s)
    try:
        req = await oauth.check_request(s, _query(body), await own_origins(request, s))
    except oauth.RedirectError as exc:
        return {"redirect": exc.redirect}
    if not body.approve:
        return {"redirect": req.back(error="access_denied")}
    return {"redirect": await oauth.approve(s, me.user_id, req, _ip(request))}


def _token_error(error: str, status: int = 400) -> JSONResponse:
    return JSONResponse(
        {"error": error},
        status_code=status,
        headers={"Cache-Control": "no-store", "Pragma": "no-cache"},
    )


def _basic(request: Request) -> tuple[str, str]:
    """Identyfikator i sekret z nagłówka Basic (RFC 6749 §2.3.1). Aplikacje wbudowane są publiczne, więc ich sekret
    (np. Auth Provider w Salesforce) jest pomijany. Klient API danych sekret mieć musi."""
    kind, _, value = (request.headers.get("authorization") or "").partition(" ")
    if kind.lower() != "basic":
        return "", ""
    try:
        raw = base64.b64decode(value.strip(), validate=True).decode()
    except (binascii.Error, UnicodeDecodeError):
        return "", ""
    client_id, _, secret = raw.partition(":")
    return client_id[:500], secret[:500]


@public.post("/oauth/token")
async def token(request: Request, s: AsyncSession = Depends(db_session)) -> JSONResponse:
    """Punkt tokenu (RFC 6749 §3.2): ``authorization_code`` z PKCE i ``refresh_token`` dla aplikacji (klient
    publiczny, bez sekretu) oraz ``client_credentials`` dla klientów API danych. Odpowiedź bez ciasteczek i z
    ``no-store``."""
    await ensure_enabled(request, s)
    form = await request.form()
    field = {k: str(form.get(k) or "")[:500] for k in form.keys()}
    basic_id, basic_secret = _basic(request)
    client_id = field.get("client_id", "") or basic_id
    grant = field.get("grant_type", "")
    if not _token_by_ip.allow(_ip(request) or "?") or not _token_by_client.allow(client_id[:60]):
        return _token_error("slow_down", 429)
    machine = data_clients.is_data_client(client_id)
    if not machine and clients.get(client_id) is None:
        return _token_error("invalid_client", 401)
    if machine != (grant == "client_credentials") and grant in (
        "authorization_code",
        "refresh_token",
        "client_credentials",
    ):
        return _token_error("unauthorized_client")
    try:
        if grant == "client_credentials":
            secret = field.get("client_secret", "") or basic_secret
            result = await data_clients.issue_token(s, client_id, secret)
        elif grant == "authorization_code":
            device = (request.headers.get("user-agent") or "")[:120]
            result = await oauth.exchange_code(
                s,
                client_id,
                field.get("code", ""),
                field.get("redirect_uri", ""),
                field.get("code_verifier", ""),
                {"device": device, "ip": _ip(request) or ""},
            )
        elif grant == "refresh_token":
            result = await oauth.refresh(s, client_id, field.get("refresh_token", ""))
        else:
            return _token_error("unsupported_grant_type")
    except oauth.TokenError as exc:
        log.info("Token aplikacji %s odrzucony: %s", client_id, exc.error)
        return _token_error(exc.error, exc.status)
    return JSONResponse(result, headers={"Cache-Control": "no-store", "Pragma": "no-cache"})


@public.post("/oauth/revoke")
async def revoke(request: Request, s: AsyncSession = Depends(db_session)) -> Response:
    """Odebranie tokenu odświeżającego przez aplikację (wylogowanie, RFC 7009). Zawsze 200."""
    await ensure_enabled(request, s)
    form = await request.form()
    if not _token_by_ip.allow(_ip(request) or "?"):
        return _token_error("slow_down", 429)
    await oauth.revoke(s, str(form.get("client_id") or ""), str(form.get("token") or ""))
    return Response(status_code=200, headers={"Cache-Control": "no-store"})


@router.get("/grants")
async def list_grants(
    me: Principal = Depends(current_user), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    return {"items": await oauth.list_grants(s, me.user_id)}


@router.delete("/grants/{grant_id}", status_code=204)
async def delete_grant(
    grant_id: str, me: Principal = Depends(current_user), s: AsyncSession = Depends(db_session)
) -> None:
    """Odebranie dostępu: aplikacja traci dostęp od razu (także ważny jeszcze token dostępu)."""
    if not await oauth.delete_grant(s, me.user_id, grant_id):
        raise NotFound("połączona aplikacja", grant_id)


@router.get("/users/{user_id}/grants")
async def list_user_grants(
    user_id: str,
    _: Principal = Depends(require(Permission.USER_MANAGE)),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Zgody wskazanego użytkownika (widok administratora)."""
    return {"items": await oauth.list_grants(s, user_id)}


@router.delete("/users/{user_id}/grants/{grant_id}", status_code=204)
async def delete_user_grant(
    user_id: str,
    grant_id: str,
    me: Principal = Depends(require(Permission.USER_MANAGE)),
    s: AsyncSession = Depends(db_session),
) -> None:
    """Administrator odbiera dostęp aplikacji użytkownika: od razu traci dostęp, a aplikacja prosi o nowe logowanie."""
    if not await oauth.delete_grant(s, user_id, grant_id, actor_type="user", actor_id=me.user_id):
        raise NotFound("połączona aplikacja", grant_id)


# --- API v1 -------------------------------------------------------------------------------------


@v1.get("/me")
async def me(
    request: Request,
    caller: Caller = Depends(scope("processes.read")),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    p = caller.principal
    return {
        "username": p.username,
        "display_name": p.display_name,
        "client": caller.client.id,
        "scopes": sorted(caller.access.scopes),
        "features": {
            **await api.features(s, caller.client),
            **addon_api.features(request, caller.client, p),
        },
        # motyw sezonowy systemu (Ustawienia, System, Wygląd): aplikacje pokazują te same dodatki co XBPM
        "season": str(await settings.get_value(s, settings.SEASON) or "none"),
        # styl graficzny (`ui.look`): aplikacje pokazują tę samą maskotkę co XBPM
        "look": str(await settings.get_value(s, settings.LOOK) or "sea"),
    }


@v1.get("/processes")
async def processes(
    caller: Caller = Depends(scope("processes.read")), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    """Procesy kanału aplikacji, które osoba widzi w XBPM (opublikowane, z „Dostępny w”)."""
    return {"items": await api.list_processes(s, caller.principal, caller.client)}


@v1.post("/runs", status_code=201)
async def start_run(
    body: api.StartIn,
    request: Request,
    caller: Caller = Depends(scope("runs.start")),
    s: AsyncSession = Depends(db_session),
    c: Container = Depends(get_container),
) -> dict[str, Any]:
    run = await api.start(s, c.engine, caller.principal, caller.client, body, _ip(request))
    out = api.brief(run, await web_base(request, s))
    await push.watch(s, caller.client, caller.access.grant.id, run.id)
    return out


@v1.put("/push", status_code=204)
async def register_push(
    body: push.DeviceIn,
    caller: Caller = Depends(scope("processes.read")),
    s: AsyncSession = Depends(db_session),
) -> Response:
    """Token Expo telefonu (aplikacja XBPM Mobile, gdy administrator włączył powiadomienia push). Powiadomienia
    o zadaniach wymagają zakresu ``tasks.read``, o przebiegach przychodzą dla procesów uruchomionych z telefonu."""
    await push.register(s, caller.principal.user_id, caller.access.grant.id, caller.client, body)
    return Response(status_code=204)


@v1.delete("/push", status_code=204)
async def unregister_push(
    caller: Caller = Depends(scope("processes.read")), s: AsyncSession = Depends(db_session)
) -> Response:
    """Koniec powiadomień na tym telefonie (wylogowanie albo wyłączenie w aplikacji)."""
    await push.unregister(s, caller.access.grant.id)
    return Response(status_code=204)


@v1.get("/runs")
async def recent_runs(
    request: Request,
    limit: int = 20,
    caller: Caller = Depends(scope("runs.read")),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Ostatnie przebiegi uruchomione przez osobę (z XBPM i z aplikacji)."""
    web = await web_base(request, s)
    return {"items": await api.recent_runs(s, caller.principal, web, limit)}


@v1.get("/runs/{run_id}")
async def get_run(
    run_id: str,
    request: Request,
    caller: Caller = Depends(scope("runs.read")),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    run = await api.get_run(s, caller.principal, run_id)
    return await api.run_detail(s, run, await web_base(request, s))


@v1.get("/runs/{run_id}/knowledge")
async def run_knowledge(
    run_id: str,
    request: Request,
    caller: Caller = Depends(scope("runs.read")),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Z jaką wiedzą powstał wynik i z czym go powiązano. Tylko to, co ta osoba widzi w XBPM."""
    viewer = await viewer_of(s, caller.principal.user_id)
    documents, found = await relations.of_work(s, caller.principal, viewer, run_id)
    items = [relations.to_dict(f, {}) for f in found]
    web = await web_base(request, s)
    source = f"{web}/config/knowledge/"
    return {
        "documents": [
            {
                "title": d["title"],
                "source": d["knowledge_title"],
                "url": f"{source}{d['knowledge_id']}/documents/{d['id']}",
            }
            for d in documents
        ],
        "relations": [
            {
                "kind": r["kind"],
                "title": r["title"] or (r["element"] or {}).get("title") or r["value"],
                "source": r["document_title"] or r["knowledge_title"],
                "note": r["note"],
                "url": f"{web}{r['element']['url']}"
                if r["element"]
                else (r["value"] if r["value"].startswith(("https://", "http://")) else None),
            }
            for r in items
        ],
    }


@v1.get("/runs/{run_id}/artifacts/{artifact_id}")
async def run_file(
    run_id: str,
    artifact_id: str,
    caller: Caller = Depends(scope("runs.read")),
    s: AsyncSession = Depends(db_session),
    c: Container = Depends(get_container),
) -> FileResponse:
    """Plik wyniku przebiegu (``id`` z ``artifacts`` w ``GET /runs/{id}``). Zawsze jako załącznik bez typu,
    więc przeglądarka nie wykona pliku HTML ani SVG z wyniku agenta. Nazwa jest w ``Content-Disposition``."""
    run = await api.get_run(s, caller.principal, run_id)
    path, name = await api.run_file(s, run, artifact_id, c.runs.runs_dir)
    return FileResponse(
        path,
        filename=name,
        media_type="application/octet-stream",
        headers={
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "sandbox",
            "Cache-Control": "private, no-store",
        },
    )


@v1.get("/effects")
async def waiting_effects(
    request: Request,
    state: Literal["waiting"] = "waiting",
    limit: int = 50,
    offset: int = 0,
    caller: Caller = Depends(scope("runs.read")),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Skutki w poczekalni, które osoba może zatrzymać, z godziną wysłania (``send_at``)."""
    web = await web_base(request, s)
    return await api.waiting_effects(s, caller.principal, caller.client, web, limit, offset)


@v1.post("/effects/{effect_id}/stop")
async def stop_effect(
    effect_id: str,
    request: Request,
    caller: Caller = Depends(scope("tasks.decide")),
    s: AsyncSession = Depends(db_session),
    c: Container = Depends(get_container),
) -> dict[str, Any]:
    """Zatrzymuje skutek z poczekalni. 409, gdy zdążył wyjść, 404 dla cudzego."""
    web = await web_base(request, s)
    return await api.stop_effect(s, c.waiting, caller.principal, caller.client, effect_id, web)


def _sse(event: str, data: dict[str, Any]) -> bytes:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n".encode()


@v1.get("/runs/{run_id}/events")
async def run_events(
    run_id: str,
    request: Request,
    caller: Caller = Depends(scope("runs.read")),
    s: AsyncSession = Depends(db_session),
    c: Container = Depends(get_container),
) -> StreamingResponse:
    """Strumień SSE: ``status`` przy każdej zmianie stanu (w tym oczekiwanie na człowieka), na końcu ``done``
    ze szczegółami i wynikiem. Po ``SSE_SECONDS`` strumień się zamyka (aplikacja łączy się ponownie)."""
    await api.get_run(s, caller.principal, run_id)
    web = await web_base(request, s)
    principal, grant_id = caller.principal, caller.access.grant.id
    await s.close()

    async def stream() -> AsyncIterator[bytes]:
        last = ""
        loop = asyncio.get_running_loop()
        until = loop.time() + SSE_SECONDS
        while loop.time() < until:
            if await request.is_disconnected():
                return
            async with c.db.sessionmaker() as ss:
                # odebrany dostęp, zmienione hasło albo wyłączone konto kończą też otwarty strumień
                if not await oauth.grant_alive(ss, grant_id):
                    yield _sse("revoked", {"id": run_id})
                    return
                run = await api.get_run(ss, principal, run_id)
                if run.status in api.TERMINAL:
                    yield _sse("done", await api.run_detail(ss, run, web))
                    return
                if run.status != last:
                    last = run.status
                    yield _sse("status", api.brief(run, web))
            await asyncio.sleep(SSE_POLL)
        yield _sse("timeout", {"id": run_id})

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )


@v1.get("/tasks")
async def open_tasks(
    request: Request,
    q: str = Query(default="", max_length=100),
    limit: int = Query(default=api.TASKS_PAGE, ge=1, le=api.TASKS_PAGE),
    offset: int = Query(default=0, ge=0),
    caller: Caller = Depends(scope("tasks.read")),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Otwarte zadania osoby. Aplikacja odpytuje je co chwilę (działa też przez most, który nie przenosi
    strumieni) i powiadamia o nowych. Każde zadanie ma ``kind`` (``ack`` = do odhaczenia), ``title``,
    ``summary`` (krótka treść bez Markdown) i ``notify`` (pokaż jako powiadomienie systemowe). Strona ma najwyżej
    200 zadań, ``total`` liczy wszystkie, ``q`` szuka w tytule i nazwie procesu."""
    items = await api.open_tasks(
        s, caller.principal, await web_base(request, s), q=q, limit=limit, offset=offset
    )
    return {"items": items, "total": await api.count_open_tasks(s, caller.principal, q)}


@v1.get("/tasks/events")
async def task_events(
    request: Request,
    caller: Caller = Depends(scope("tasks.read")),
    s: AsyncSession = Depends(db_session),
    c: Container = Depends(get_container),
) -> StreamingResponse:
    """Strumień SSE zmian w zadaniach osoby: ``ready`` na początek, ``tasks`` (liczba i identyfikatory) przy każdej
    zmianie zbioru otwartych zadań, ``ping`` co kilkanaście sekund. Od drugiego zdarzenia ``tasks`` ma też ``new``:
    nowe zadania jak w ``GET /v1/tasks`` (``title``, ``summary``, ``notify``), więc aplikacja pokaże powiadomienie
    systemowe od razu. Przez most nie działa (most buforuje odpowiedź), aplikacja wraca wtedy do odpytywania."""
    principal, grant_id = caller.principal, caller.access.grant.id
    web = await web_base(request, s)
    await s.close()

    async def stream() -> AsyncIterator[bytes]:
        loop = asyncio.get_running_loop()
        until = loop.time() + SSE_SECONDS
        last: list[str] | None = None
        ping_at = 0.0
        yield _sse("ready", {})
        while loop.time() < until:
            if await request.is_disconnected():
                return
            async with c.db.sessionmaker() as ss:
                if not await oauth.grant_alive(ss, grant_id):
                    yield _sse("revoked", {})
                    return
                ids = await api.open_task_ids(ss, principal)
                fresh = [] if last is None or ids == last else [i for i in ids if i not in last]
                new = await api.new_tasks(ss, principal, web, fresh)
            if ids != last:
                event: dict[str, Any] = {"count": len(ids), "ids": ids[:50]}
                if last is not None:
                    event["new"] = new
                last = ids
                yield _sse("tasks", event)
            elif loop.time() >= ping_at:
                ping_at = loop.time() + 15
                yield _sse("ping", {})
            await asyncio.sleep(TASK_POLL)
        yield _sse("timeout", {})

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )


@v1.get("/tasks/{task_id}")
async def task_detail(
    task_id: str,
    request: Request,
    caller: Caller = Depends(scope("tasks.read")),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Treść zadania w Markdown (tabele, linki, obrazy) do pokazania w aplikacji. Wymaga włączenia przez
    administratora (Ustawienia, Aplikacje zewnętrzne, Pulpit)."""
    web = await web_base(request, s)
    return await api.task_detail(s, caller.principal, caller.client, web, task_id)


@v1.post("/tasks/{task_id}/decision")
async def decide_task(
    task_id: str,
    body: api.DecisionIn,
    request: Request,
    caller: Caller = Depends(scope("tasks.decide")),
    s: AsyncSession = Depends(db_session),
    c: Container = Depends(get_container),
) -> dict[str, Any]:
    """Odpowiedź na zadanie: ``approve`` albo ``reject`` z ``text``, odpowiedź na pytanie w ``text``, wartości
    formularza w ``values``. Zadanie do odhaczenia (``kind = ack``) zamyka ``{"decision": "approve"}``. Punkt
    kontrolny (``kind = checkpoint``): ``approve`` przyjmuje poprawki (``values.accept`` = wybrane, ``[]`` = bez
    zmian), ``reject`` z ``text`` odrzuca cały proces."""
    try:
        task = await api.decide_task(
            s, caller.principal, caller.client, task_id, body, _ip(request)
        )
    except Conflict as err:
        raise api.task_error(err, request.headers.get("accept-language", "")) from err
    for listener in c.task_listeners:  # silnik wznawia proces (A15), jak po odpowiedzi w UI
        await listener(task)
    return {"id": task.id, "status": task.status}


@v1.post("/tasks/{task_id}/claim")
async def claim_task(
    task_id: str,
    request: Request,
    body: api.ClaimIn | None = None,
    caller: Caller = Depends(scope("tasks.decide")),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """„Biorę to”: zadanie ma odtąd ta osoba i tylko ona może na nie odpowiedzieć. Cudze przejmuje się z
    ``take_from`` (``claim.user_id`` pokazane osobie), inaczej 409 ``human.claimed``."""
    take_from = body.take_from if body else None
    try:
        return await api.claim_task(
            s, caller.principal, caller.client, task_id, take_from, _ip(request)
        )
    except Conflict as err:
        raise api.task_error(err, request.headers.get("accept-language", "")) from err


@v1.post("/tasks/{task_id}/claim/renew")
async def renew_task_claim(
    task_id: str,
    caller: Caller = Depends(scope("tasks.decide")),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Przedłużenie przyjęcia, gdy zadanie jest otwarte na ekranie (przyjęcie wygasa po 30 min). Nie bierze
    zadania, którego ta osoba już nie ma: ``claim`` w odpowiedzi mówi, kto je teraz ma."""
    return await api.renew_claim(s, caller.principal, caller.client, task_id)


@v1.delete("/tasks/{task_id}/claim")
async def release_task(
    task_id: str,
    request: Request,
    caller: Caller = Depends(scope("tasks.decide")),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """„Oddaj”: zadanie jest znów wolne. Cudzego nie zdejmuje (zwraca, kto je ma)."""
    return await api.claim_task(
        s, caller.principal, caller.client, task_id, None, _ip(request), release=True
    )


@v1.get("/files/{file_id}")
async def task_file(
    file_id: str,
    caller: Caller = Depends(scope("tasks.read")),
    s: AsyncSession = Depends(db_session),
) -> Response:
    """Obraz z treści zadania. Zawsze ``nosniff`` i ``sandbox``, SVG i HTML jako załącznik."""
    f, data = await api.task_file(s, caller.principal, caller.client, file_id)
    safe = f.content_type in files.INLINE_TYPES and f.content_type != "application/pdf"
    return Response(
        data,
        media_type=f.content_type if safe else "application/octet-stream",
        headers={
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "sandbox",
            "Cache-Control": "private, max-age=300",
        },
    )


@v1.post("/files", status_code=201)
async def upload_file(
    request: Request,
    file: UploadFile = File(...),
    caller: Caller = Depends(scope("files.write")),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Plik z promptu aplikacji (do 10 MB). Potem jego ``id`` idzie w ``POST /runs`` w polu ``files``."""
    data = await file.read(files.MAX_FILE_BYTES + 1)
    return await api.upload_file(
        s,
        caller.principal,
        caller.client,
        file.filename or "plik",
        file.content_type or "",
        data,
        _ip(request),
    )


# --- rozmowy z agentami (pulpit, funkcja włączana przez administratora) ------------------------------


@v1.get("/agents")
async def list_agents(
    q: str = Query(default="", max_length=100),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=agent_chat.PAGE_MAX),
    caller: Caller = Depends(scope("agents.chat")),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Agenci, z którymi osoba może rozmawiać w aplikacji: widoczni dla niej w XBPM, z prawem ``agent.run``
    i z włączonym „Dostępny w aplikacji desktop”. ``q`` szuka w nazwie, roli i opisie, ``offset`` i ``limit``
    to strona, ``total`` liczba wszystkich pasujących, ``folder`` nazwa folderu osoby (gdy agent w nim leży)."""
    return await agent_chat.list_agents(s, caller.principal, caller.client, q, offset, limit)


@v1.post("/agents/{agent_id}/conversations", status_code=201)
async def start_conversation(
    agent_id: str,
    body: agent_chat.ConversationIn,
    request: Request,
    caller: Caller = Depends(scope("agents.chat")),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Nowa rozmowa z agentem (ta sama co czat w XBPM, widać ją też tam)."""
    return await agent_chat.start(s, caller.principal, caller.client, agent_id, body, _ip(request))


@v1.get("/conversations")
async def list_conversations(
    agent_id: str | None = Query(default=None, max_length=36),
    q: str = Query(default="", max_length=100),
    favorite: bool | None = None,
    tag: list[str] | None = Query(default=None, max_length=50),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=30, ge=1, le=agent_chat.PAGE_MAX),
    caller: Caller = Depends(scope("agents.chat")),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Historia rozmów osoby z agentami dostępnymi w aplikacji, od najnowszej. ``agent_id`` zawęża do jednego
    agenta, ``q`` szuka w tytule, ``favorite`` i ``tag`` (powtarzalny) jak w XBPM."""
    return await agent_chat.list_conversations(
        s,
        caller.principal,
        caller.client,
        agent_id=agent_id,
        q=q,
        favorite=favorite,
        tags=tag,
        offset=offset,
        limit=limit,
    )


@v1.get("/conversations/{conv_id}")
async def get_conversation(
    conv_id: str,
    caller: Caller = Depends(scope("agents.chat")),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Rozmowa z wiadomościami: ``text`` osoby, ``answer`` agenta (Markdown), ``status``, nazwy załączników.
    ``active_run_id`` wskazuje odpowiedź w toku (strumień ``.../messages/{id}/events``)."""
    return await agent_chat.get(s, caller.principal, caller.client, conv_id)


@v1.patch("/conversations/{conv_id}")
async def update_conversation(
    conv_id: str,
    body: agent_chat.ConversationPatch,
    caller: Caller = Depends(scope("agents.chat")),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Tytuł, gwiazdka (``favorite``) albo cała lista tagów rozmowy."""
    return await agent_chat.update(s, caller.principal, caller.client, conv_id, body)


@v1.delete("/conversations/{conv_id}", status_code=204)
async def delete_conversation(
    conv_id: str,
    caller: Caller = Depends(scope("agents.chat")),
    s: AsyncSession = Depends(db_session),
    c: Container = Depends(get_container),
) -> None:
    await agent_chat.delete(s, c.runs, caller.principal, caller.client, conv_id)


@v1.post("/conversations/{conv_id}/messages", status_code=201)
async def send_message(
    conv_id: str,
    body: agent_chat.MessageIn,
    request: Request,
    caller: Caller = Depends(scope("agents.chat")),
    s: AsyncSession = Depends(db_session),
    c: Container = Depends(get_container),
) -> dict[str, Any]:
    """Wiadomość do agenta. ``files``: pliki z ``POST /v1/files`` (gdy włączone są pliki, a agent czyta pliki).
    Zwraca wiadomość w toku, odpowiedź płynie strumieniem ``.../messages/{id}/events``. Druga wiadomość, gdy
    agent jeszcze odpowiada, to 409."""
    return await agent_chat.send(
        s, c.runs, caller.principal, caller.client, conv_id, body, _ip(request)
    )


@v1.post("/conversations/{conv_id}/cancel")
async def cancel_message(
    conv_id: str,
    request: Request,
    caller: Caller = Depends(scope("agents.chat")),
    s: AsyncSession = Depends(db_session),
    c: Container = Depends(get_container),
) -> dict[str, Any]:
    """Przerywa odpowiedź agenta w toku (``cancelled: null``, gdy nic nie trwało)."""
    run_id = await agent_chat.cancel(
        s, c.runs, caller.principal, caller.client, conv_id, _ip(request)
    )
    return {"cancelled": run_id}


@v1.get("/conversations/{conv_id}/messages/{run_id}/events")
async def message_events(
    conv_id: str,
    run_id: str,
    request: Request,
    caller: Caller = Depends(scope("agents.chat")),
    s: AsyncSession = Depends(db_session),
    c: Container = Depends(get_container),
) -> StreamingResponse:
    """Odpowiedź agenta na żywo (SSE): ``text`` z kolejnym kawałkiem tekstu (``{"text": ...}``), ``tool``
    z nazwą użytego narzędzia, na końcu ``done`` z całą wiadomością (jak w ``GET /conversations/{id}``).
    Zakończona odpowiedź od razu daje ``done``. Przez most nie działa: aplikacja odpytuje wtedy rozmowę."""
    await agent_chat.message_run(s, caller.principal, caller.client, conv_id, run_id)
    principal, client, grant_id = caller.principal, caller.client, caller.access.grant.id
    await s.close()

    async def stream() -> AsyncIterator[bytes]:
        yield _sse("ready", {"id": run_id})
        async for item in c.runs.stream(run_id):
            if await request.is_disconnected():
                return
            kind = item.get("kind")
            data = item.get("data") or {}
            if kind == "ping":
                async with c.db.sessionmaker() as ss:
                    if not await oauth.grant_alive(ss, grant_id):
                        yield _sse("revoked", {"id": run_id})
                        return
                yield b": ping\n\n"
            elif kind == "text_delta":
                yield _sse("text", {"text": str(data.get("text") or "")})
            elif kind == "tool_use":
                yield _sse("tool", {"name": str(data.get("name") or "")})
            elif kind == "status":
                break
        async with c.db.sessionmaker() as ss:
            run = await agent_chat.message_run(ss, principal, client, conv_id, run_id)
            yield _sse("done", await agent_chat.message_view(ss, run))

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )


@v1.api_route("/addons/{addon_id}/{path:path}", methods=["GET", "POST"], include_in_schema=False)
async def addon_route(
    addon_id: str, path: str, request: Request, s: AsyncSession = Depends(db_session)
) -> Response:
    """Trasy dodatku dla aplikacji (np. Pilot), patrz ``addon_api``. Zakres zależy od dodatku."""
    return await addon_api.forward(request, s, addon_id, path)


@v1.get("/openapi.json", include_in_schema=False)
async def openapi(request: Request, s: AsyncSession = Depends(db_session)) -> dict[str, Any]:
    """Opis OpenAPI samego API zewnętrznego (stabilne trasy ``v1``)."""
    await ensure_enabled(request, s)
    doc = get_openapi(
        title="XBPM External API",
        version=f"1 ({VERSION})",
        routes=[r for r in v1.routes if getattr(r, "include_in_schema", True)],
        servers=[{"url": f"{await api_base(request, s)}/api/ext"}],
    )
    doc.setdefault("components", {})["securitySchemes"] = {
        "xbpm": {
            "type": "oauth2",
            "flows": {
                "authorizationCode": {
                    "authorizationUrl": f"{await web_base(request, s)}/oauth/authorize",
                    "tokenUrl": f"{await api_base(request, s)}/api/ext/oauth/token",
                    "scopes": clients.SCOPES,
                }
            },
        }
    }
    doc["security"] = [{"xbpm": []}]
    return doc


v1.include_router(data_router.v1)
public.include_router(v1)
router.include_router(data_router.admin)


@well_known.get("/.well-known/oauth-authorization-server", include_in_schema=False)
async def metadata(request: Request, s: AsyncSession = Depends(db_session)) -> dict[str, Any]:
    """Metadane serwera autoryzacji (RFC 8414): aplikacja zna tylko adres XBPM, resztę czyta stąd."""
    await ensure_enabled(request, s)
    base = await api_base(request, s)
    return {
        "issuer": base,
        "authorization_endpoint": f"{await web_base(request, s)}/oauth/authorize",
        "token_endpoint": f"{base}/api/ext/oauth/token",
        "revocation_endpoint": f"{base}/api/ext/oauth/revoke",
        "response_types_supported": ["code"],
        "grant_types_supported": ["authorization_code", "refresh_token", "client_credentials"],
        "code_challenge_methods_supported": ["S256"],
        "token_endpoint_auth_methods_supported": [
            "none",
            "client_secret_basic",
            "client_secret_post",
        ],
        "scopes_supported": list(clients.SCOPES),
        "service_documentation": f"{base}/api/ext/v1/openapi.json",
    }


async def _mark_bridge(request: Request, s: AsyncSession = Depends(db_session)) -> None:
    """Żądanie przyszło przez most: most musi być włączony, a API zewnętrzne dopuszczone do mostu
    (``ensure_enabled``). Inaczej adres nie istnieje."""
    if not await settings.get_value(s, settings.BRIDGE_ENABLED):
        raise DomainError("not_found", "Nie ma takiego adresu.", status_code=404)
    request.state.via_bridge = True


#: te same publiczne trasy przez most (``/api/bridge/ext/...`` i metadane). Strumień SSE przez most nie działa
#: (most buforuje odpowiedź), więc aplikacje z chmury odpytują stan przebiegu.
bridge = APIRouter(prefix="/bridge", dependencies=[Depends(_mark_bridge)])
bridge.include_router(public)


async def desktop_web_status(request: Request, s: AsyncSession = Depends(db_session)) -> Response:
    """Pytanie mostu, czy ma udostępniać stronę XBPM Desktop: 204, gdy tak, inaczej 404 jak nieistniejący adres."""
    if not await desktop_web_on_bridge(request, s):
        raise DomainError("not_found", "Nie ma takiego adresu.", status_code=404)
    return Response(status_code=204)


bridge.add_api_route(
    "/ext/desktop-web", desktop_web_status, methods=["GET"], include_in_schema=False
)
bridge.add_api_route(
    "/.well-known/oauth-authorization-server", metadata, methods=["GET"], include_in_schema=False
)
