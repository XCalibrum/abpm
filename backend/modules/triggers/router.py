# SPDX-License-Identifier: LicenseRef-ABPM
"""API usług wyzwalających (zarządzanie) i publiczny odbiornik webhooków."""

from __future__ import annotations

import base64
import hmac
import json
import logging
from dataclasses import replace
from typing import Any, Literal
from urllib.parse import unquote_plus

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import listing
from app.core.errors import DomainError, NotFound
from app.core.ratelimit import RateLimiter
from app.deps import db_session, get_container, page_params
from modules import files, forms, guests, settings, translations
from modules.identity import (
    Permission,
    Principal,
    ResourceMeta,
    audited_route,
    move_to_folder,
)
from modules.identity.deps import current_user, require, resource_guard
from modules.triggers import (
    contract,
    conversation,
    formapi,
    formtrigger,
    inbound,
    oauth_server,
    page_routes,
    service,
    soap,
)
from modules.triggers.models import TriggerEvent, TriggerService
from modules.triggers.oauth import AuthRejected, clean_auth, mode_of

log = logging.getLogger("abpm.triggers")
router = APIRouter(
    prefix="/trigger-services",
    tags=["triggers"],
    route_class=audited_route(TriggerService),
    dependencies=[
        Depends(
            resource_guard(
                TriggerService,
                "service_id",
                "usługa wyzwalająca",
                # adres z tokenem, odebrane dane i klienci OAuth tylko dla właściciela
                owner_only=("token", "events", "clients"),
            )
        )
    ],
)
public = APIRouter(tags=["triggers"])
# trasy usługi „Strona” dziedziczą strażnika zasobu
router.include_router(page_routes.router)
manage = require(Permission.TRIGGER_MANAGE)
view = require(Permission.TRIGGER_VIEW)
#: najwyżej tyle zdarzeń na minutę na jeden odbiornik (ochrona przed zalaniem)
_limiter = RateLimiter(limit=300, window=60.0)
#: odrzucenia ponad limit trafiają do dziennika zdarzeń najwyżej tyle razy na minutę (zalanie nie zapcha bazy)
_reject_log = RateLimiter(limit=20, window=60.0)
#: próby pobrania tokenu na klienta (ochrona przed zgadywaniem sekretu)
_token_limiter = RateLimiter(limit=30, window=60.0)


class TriggerIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    #: ``page`` (Strona): ``config = {page_id}``, wymaga ``object.manage`` zamiast ``trigger.manage``
    kind: Literal["webhook", "soap", "kafka", "rabbitmq", "schedule", "form", "page"]
    #: harmonogram nie publikuje zdarzenia (pusta nazwa), pozostałe rodzaje jej wymagają
    event_name: str = Field(default="", max_length=120)
    enabled: bool = True
    config: dict[str, Any] = Field(default_factory=dict)


class TriggerUpdate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    event_name: str = Field(default="", max_length=120)
    enabled: bool = True
    config: dict[str, Any] = Field(default_factory=dict)


class TestEventIn(BaseModel):
    payload: dict[str, Any]
    #: ten sam klucz dwa razy = to samo zdarzenie (jak nagłówek ``Idempotency-Key`` prawdziwego webhooka)
    idempotency_key: str | None = Field(default=None, max_length=200)


def _hook_path(token: str, kind: str = "webhook") -> str:
    if kind == "form":
        return f"/public/form/{token}"
    return f"/api/soap/{token}" if kind == "soap" else f"/api/hooks/{token}"


async def _bridge_enabled(s: AsyncSession) -> bool:
    return bool(await settings.get_value(s, settings.BRIDGE_ENABLED))


async def _public_base(request: Request, s: AsyncSession) -> str | None:
    """Publiczny adres mostu (z Ustawień, a gdy pusty z ``ABPM_BRIDGE_PUBLIC_URL``), pod nim widać usługi dostępne
    z zewnątrz. ``None`` także wtedy, gdy most jest wyłączony."""
    if not await _bridge_enabled(s):
        return None
    configured = str(await settings.get_value(s, settings.BRIDGE_URL)).strip().rstrip("/")
    return configured or get_container(request).settings.bridge_public_url or None


def _closed_for_bridge(request: Request, svc: TriggerService | None) -> bool:
    """Żądanie przyszło przez most, a usługa nie jest dostępna z zewnątrz."""
    via_bridge = getattr(request.state, "via_bridge", False)
    return via_bridge and (svc is None or svc.config.get("external") is not True)


def _need(p: Principal, kind: str, general: Permission = Permission.TRIGGER_MANAGE) -> None:
    """Usługę „Strona” prowadzi ten, kto edytuje strony (``object.manage``), jak dotąd link publiczny w edytorze.
    Pozostałe rodzaje: uprawnienia usług wyzwalających."""
    p.require(Permission.OBJECT_MANAGE if kind == service.PAGE else general)


def _any_of(general: Permission) -> Any:
    """Odmowa jeszcze przed sprawdzeniem treści żądania dla kogoś bez obu uprawnień. Które z nich wystarcza
    dla danej usługi, rozstrzyga ``_need`` po rodzaju."""

    async def _dep(p: Principal = Depends(current_user)) -> Principal:
        if not p.can(Permission.OBJECT_MANAGE):
            p.require(general)
        return p

    return Depends(_dep)


manage_or_pages = _any_of(Permission.TRIGGER_MANAGE)
view_or_pages = _any_of(Permission.TRIGGER_VIEW)


@router.get("")
async def list_services(
    request: Request,
    scope: str = "all",
    folder_id: str | None = None,
    q: str = "",
    ids: str = "",
    kind: str = Query(default="", max_length=200),
    event: str = Query(default="", max_length=120),
    has_event: bool = False,
    limit: int | None = Query(default=None, ge=0, le=listing.MAX_PAGE),
    offset: int = Query(default=0, ge=0),
    in_folder: str | None = None,
    letter: str = "",
    sort: listing.SortKey = "name",
    direction: listing.SortDir | None = Query(default=None, alias="dir"),
    page: str = Query(default="", max_length=36),
    p: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Usługi widoczne dla użytkownika (``scope`` = all | mine | public). ``kind``, ``event`` (dokładna nazwa
    zdarzenia), ``has_event``, ``q``, ``ids``, foldery, litera, sortowanie, ``limit`` i ``offset`` jak na liście
    agentów. Bez ``limit`` wszystkie. ``kinds`` to rodzaje do filtra."""
    #: bez podglądu usług wyzwalających edytor stron widzi tylko usługi „Strona”
    only_pages = not p.can(Permission.TRIGGER_VIEW) and p.can(Permission.OBJECT_MANAGE)
    if not only_pages:
        p.require(Permission.TRIGGER_VIEW)
    if folder_id == "root" and limit is not None and in_folder is None:
        in_folder, folder_id = "root", None
    result = await service.page_services(
        s,
        p,
        scope=scope,
        folder_id=folder_id,
        ids=listing.id_set(ids) if ids else None,
        kind=kind,
        event=event,
        has_event=has_event,
        in_folder=in_folder,
        q=q,
        letter=letter,
        sort=sort,
        direction=direction,
        limit=limit,
        offset=offset,
        only_kind=service.PAGE if only_pages else "",
        page_id=page,
    )
    found = result.listed
    stats = await service.event_stats(s, [r.id for r in found.items])
    plans = await service.schedule_info(s, found.items, get_container(request).triggers.timezone)
    return {
        "items": await service.describe_pages(
            s,
            [
                {**service.to_dict(r), "events": stats.get(r.id), "schedule": plans.get(r.id)}
                for r in found.items
            ],
        ),
        "total": found.total,
        "letters": found.letters,
        "folder_counts": found.folder_counts,
        "all_total": found.all_total,
        "kinds": result.kinds,
    }


@router.post("", status_code=201)
async def create_service(
    body: TriggerIn,
    request: Request,
    p: Principal = manage_or_pages,
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    _need(p, body.kind)
    if body.kind == service.PAGE:
        page_svc = await service.create_page_service(
            s, p, name=body.name.strip(), page_id=str(body.config.get("page_id") or "")
        )
        await s.commit()
        return {**service.to_dict(page_svc), "token": None, "hook_path": None}
    await service.check_credentials(s, p, body.config)
    svc, token = await service.create(
        s,
        p,
        name=body.name.strip(),
        kind=body.kind,
        event_name=body.event_name.strip(),
        config=body.config,
        enabled=body.enabled,
    )
    await s.commit()
    # token widać tylko tu i po rotacji — w bazie jest jego skrót
    return {
        **service.to_dict(svc),
        "token": token,
        "hook_path": _hook_path(token, svc.kind) if token else None,
        "public_base": await _public_base(request, s),
    }


class ConnectionIn(BaseModel):
    config: dict[str, Any] = Field(default_factory=dict)


@router.post("/check-rabbitmq")
async def check_rabbitmq(
    body: ConnectionIn,
    request: Request,
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Test połączenia z formularza usługi RabbitMQ (adres, poświadczenie, kolejka i powiązanie)."""
    await service.check_credentials(s, p, body.config)
    await get_container(request).triggers.check_rabbit(body.config)
    return {"ok": True}


@router.post("/check-auth")
async def check_auth(
    body: dict[str, Any],
    request: Request,
    _: Principal = Depends(manage),
) -> dict[str, Any]:
    """Test konfiguracji OAuth przed zapisem: pobranie kluczy publicznych od IdP."""
    auth = clean_auth(body)
    if auth["mode"] == "token":
        raise DomainError("triggers.auth_mode", "Wybierz tryb OAuth.", status_code=422)
    keys = await get_container(request).triggers.verifier.check(auth)
    return {"keys": keys}


@router.get("/event-sample")
async def event_sample(
    event: str,
    p: Principal = Depends(require(Permission.PROCESS_MANAGE)),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Ładunek z przykładowego żądania usługi, która publikuje zdarzenie (drzewo pól startu procesu)."""
    return {"payload": await service.sample_for_event(s, event, p)}


class SampleIn(BaseModel):
    #: ``{"kind": "json", "json": …}``, ``{"kind": "file", "file": {name, content_type, size}}``,
    #: ``{"kind": "files", "files": [...]}`` albo ``null`` (usuń przykład)
    sample: dict[str, Any] | None


@router.put("/{service_id}/sample")
async def set_sample(
    service_id: str,
    body: SampleIn,
    _: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    svc = await service.set_sample(s, service_id, body.sample)
    await s.commit()
    return service.to_dict(svc)


@router.post("/{service_id}/sample/from-last")
async def sample_from_last(
    service_id: str,
    _: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """„Zapamiętaj ostatnie żądanie jako przykład”."""
    await service.get(s, service_id)
    payload = await service.last_payload(s, service_id)
    if payload is None:
        raise DomainError(
            "triggers.no_events",
            "Usługa nie dostała jeszcze żadnego żądania. Wyślij je albo wklej przykład.",
            status_code=422,
        )
    svc = await service.set_sample(s, service_id, service.sample_from_payload(payload))
    await s.commit()
    return service.to_dict(svc)


@router.get("/cron-preview")
async def cron_preview(expr: str, request: Request, _: Principal = Depends(view)) -> dict[str, Any]:
    """Najbliższe trzy terminy wyrażenia cron (podgląd w formularzu harmonogramu). Zły cron = pusta lista."""
    tz = get_container(request).triggers.timezone
    return {"timezone": tz, "runs": service.upcoming_runs(" ".join(expr.split()), tz)}


@router.get("/bridge")
async def bridge_status(
    request: Request, _: Principal = Depends(view), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    """Czy jest most (włączany w Ustawieniach) i jego publiczny adres: bez tego UI nie pokazuje opcji „z zewnątrz”."""
    return {"enabled": await _bridge_enabled(s), "public_url": await _public_base(request, s)}


@router.get("/{service_id}")
async def get_service(
    service_id: str,
    request: Request,
    p: Principal = view_or_pages,
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    svc = await service.get(s, service_id)
    if not (svc.kind == service.PAGE and p.can(Permission.OBJECT_MANAGE)):
        p.require(Permission.TRIGGER_VIEW)
    plans = await service.schedule_info(s, [svc], get_container(request).triggers.timezone)
    [out] = await service.describe_pages(s, [service.to_dict(svc, full=True)])
    return {
        **out,
        "processes": await service.listening_processes(s, svc),
        "events": (await service.event_stats(s, [svc.id])).get(svc.id),
        "schedule": plans.get(svc.id),
    }


@router.patch("/{service_id}/meta")
async def trigger_meta(
    service_id: str,
    body: ResourceMeta,
    p: Principal = manage_or_pages,
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Folder usługi wyzwalającej (przeciągnięcie kafelka) i widoczność."""
    item = await service.get(s, service_id)
    _need(p, item.kind)
    await move_to_folder(s, p, item, body)
    await s.commit()
    return service.to_dict(item)


@router.put("/{service_id}")
async def update_service(
    service_id: str,
    body: TriggerUpdate,
    p: Principal = manage_or_pages,
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    current = await service.get(s, service_id)
    _need(p, current.kind)
    await service.check_credentials(s, p, body.config, current.config)
    svc = await service.update_service(
        s,
        service_id,
        name=body.name.strip(),
        event_name=body.event_name.strip(),
        config=body.config,
        enabled=body.enabled,
    )
    await s.commit()
    return service.to_dict(svc)


@router.post("/reconnect")
async def reconnect(
    _: Principal = Depends(manage), s: AsyncSession = Depends(db_session)
) -> dict[str, int]:
    """Prosi niepołączonych słuchaczy o natychmiastową próbę połączenia (ekran usług woła to co jakiś czas)."""
    count = await service.request_reconnect(s)
    await s.commit()
    return {"woken": count}


@router.post("/{service_id}/start")
async def start_service(
    service_id: str, _: Principal = Depends(manage), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    """Włącza usługę. Słuchacz kolejki lub tematu łączy się w najbliższym cyklu (kilka sekund)."""
    svc = await service.set_enabled(s, service_id, True)
    await s.commit()
    return service.to_dict(svc)


@router.post("/{service_id}/stop")
async def stop_service(
    service_id: str, _: Principal = Depends(manage), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    """Wyłącza usługę i zatrzymuje jej słuchacza."""
    svc = await service.set_enabled(s, service_id, False)
    await s.commit()
    return service.to_dict(svc)


@router.delete("/{service_id}", status_code=204)
async def delete_service(
    service_id: str,
    p: Principal = manage_or_pages,
    s: AsyncSession = Depends(db_session),
) -> None:
    _need(p, (await service.get(s, service_id)).kind)
    await service.delete_service(s, service_id, p)
    await s.commit()


@router.post("/{service_id}/run-now", status_code=202)
async def run_now(
    service_id: str,
    request: Request,
    _: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Harmonogram: uruchomienie od razu, poza terminem (następny termin bez zmian). Wynik w dzienniku usługi."""
    await service.get(s, service_id)
    await s.close()
    event_id = await get_container(request).triggers.run_now(service_id)
    async with get_container(request).triggers.sessionmaker() as s2:
        row = await s2.get(TriggerEvent, event_id)
        return {
            "event_id": event_id,
            "status": row.status if row else None,
            "error": row.error if row else None,
            "runs": list(row.runs.values()) if row else [],
        }


@router.get("/{service_id}/token")
async def show_token(
    service_id: str,
    request: Request,
    _: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Adres webhooka wygenerowany wcześniej. Starsze usługi (tylko skrót tokena) zwracają ``null``."""
    svc = await service.get(s, service_id)
    if svc.kind not in service.TOKEN_KINDS:
        raise DomainError(
            "triggers.kind", "Token ma tylko webhook i odbiornik SOAP.", status_code=422
        )
    token = service.stored_token(svc)
    return {
        "hook_path": _hook_path(token, svc.kind) if token else None,
        "public_base": await _public_base(request, s),
        "external": svc.config.get("external") is True,
        "channels": svc.config.get("channels", "form"),
    }


@router.post("/{service_id}/token")
async def rotate_token(
    service_id: str,
    request: Request,
    _: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Nowy token webhooka (stary przestaje działać); widoczny tylko w tej odpowiedzi."""
    token = await service.rotate_token(s, service_id)
    kind = (await service.get(s, service_id)).kind
    await s.commit()
    return {
        "token": token,
        "hook_path": _hook_path(token, kind),
        "public_base": await _public_base(request, s),
    }


@router.post("/{service_id}/test-event", status_code=202)
async def send_test_event(
    service_id: str,
    body: TestEventIn,
    request: Request,
    _: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Testowe zdarzenie wpisane ręcznie: przechodzi tę samą drogę co prawdziwy webhook (limit rozmiaru i częstości,
    rozbicie paczki, zapis, idempotencja, start procesów), a uwierzytelnianie i podpis zastępuje uprawnienie do usług
    wyzwalających."""
    svc = await service.get(s, service_id)
    if svc.kind not in (*service.TOKEN_KINDS, service.ADDON):
        raise DomainError(
            "triggers.kind",
            "Testowe zdarzenie mają tylko webhook, odbiornik SOAP i usługa z dodatku.",
            status_code=422,
        )
    if len(json.dumps(body.payload, ensure_ascii=False).encode()) > service.MAX_PAYLOAD:
        raise DomainError("triggers.too_large", "Zbyt duży ładunek.", status_code=413)
    if not _limiter.allow(svc.id):
        raise DomainError("triggers.rate_limited", "Zbyt wiele zdarzeń. Zwolnij.", status_code=429)
    config = dict(svc.config)
    await s.close()
    return await get_container(request).triggers.deliver(
        service_id, config, body.payload, body.idempotency_key or None, "TEST"
    )


@router.get("/{service_id}/events")
async def list_events(
    service_id: str,
    limit: int = 30,
    offset: int = 0,
    status: str | None = None,
    _: Principal = Depends(view),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Dziennik zdarzeń usługi (od najnowszych): każda odebrana wiadomość, także odrzucona i bez odbiorcy."""
    await service.get(s, service_id)
    limit, offset = page_params(limit, offset, 100)
    items, total = await service.list_events(
        s, service_id, (status or "").split(","), limit, offset
    )
    return {"total": total, "items": items}


@router.post("/{service_id}/events/{event_id}/replay", status_code=202)
async def replay_event(
    service_id: str,
    event_id: str,
    request: Request,
    _: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Przetwórz ponownie zdarzenie nieudane albo bez odbiorcy (procesy już uruchomione nie startują drugi raz)."""
    event = await s.get(TriggerEvent, event_id)
    if event is None or event.service_id != service_id:
        raise NotFound("zdarzenie", event_id)
    await s.close()
    await get_container(request).triggers.replay(event_id)
    async with get_container(request).triggers.sessionmaker() as s2:
        row = await s2.get(TriggerEvent, event_id)
        return {
            "id": event_id,
            "status": row.status if row else None,
            "error": row.error if row else None,
        }


@router.post("/{service_id}/events/replay", status_code=202)
async def replay_events(
    service_id: str,
    request: Request,
    _: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Przetwórz ponownie wszystkie nieudane zdarzenia usługi i te bez odbiorcy (najwyżej 500 naraz)."""
    await service.get(s, service_id)
    ids = list(
        await s.scalars(
            select(TriggerEvent.id)
            .where(
                TriggerEvent.service_id == service_id,
                TriggerEvent.status.in_(service.REPLAYABLE),
            )
            .order_by(TriggerEvent.received_at)
            .limit(500)
        )
    )
    await s.close()
    for event_id in ids:
        await get_container(request).triggers.replay(event_id)
    return {"count": len(ids)}


@router.get("/{service_id}/clients")
async def list_clients(
    service_id: str, _: Principal = Depends(manage), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    await service.get(s, service_id)
    return {
        "items": [
            oauth_server.client_to_dict(c) for c in await oauth_server.list_clients(s, service_id)
        ]
    }


class ClientIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)


@router.post("/{service_id}/clients", status_code=201)
async def create_client(
    service_id: str,
    body: ClientIn,
    _: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Nowy klient OAuth usługi. ``client_secret`` widać tylko w tej odpowiedzi."""
    await service.get(s, service_id)
    client, secret = await oauth_server.create_client(s, service_id, body.name)
    await s.commit()
    return {**oauth_server.client_to_dict(client), "client_secret": secret}


@router.delete("/{service_id}/clients/{client_row_id}", status_code=204)
async def delete_client(
    service_id: str,
    client_row_id: str,
    _: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> None:
    await oauth_server.delete_client(s, service_id, client_row_id)
    await s.commit()


@router.post("/oauth/rotate-key")
async def rotate_signing_key(
    _: Principal = Depends(require(Permission.SECURITY_KEYS)),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Nowy klucz podpisujący tokeny XBPM. Wydane wcześniej tokeny działają do wygaśnięcia."""
    key = await oauth_server.rotate_key(s)
    await s.commit()
    return {"kid": key.kid}


def _form_error(error: str, status: int) -> JSONResponse:
    headers = {"WWW-Authenticate": "Basic"} if status == 401 else {}
    return JSONResponse(
        {"error": error}, status_code=status, headers={**headers, "Cache-Control": "no-store"}
    )


@public.post("/oauth/token")
async def oauth_token(request: Request, s: AsyncSession = Depends(db_session)) -> JSONResponse:
    """Serwer OAuth XBPM, przepływ client credentials (RFC 6749 §4.4). Dane klienta w formularzu albo w Basic."""
    form = await request.form()
    client_id, secret = str(form.get("client_id") or ""), str(form.get("client_secret") or "")
    basic = request.headers.get("authorization", "")
    if basic.lower().startswith("basic "):
        try:
            user, _, pwd = base64.b64decode(basic[6:]).decode().partition(":")
            client_id, secret = unquote_plus(user), unquote_plus(pwd)
        except ValueError:
            return _form_error("invalid_client", 401)
    if form.get("grant_type") != "client_credentials":
        return _form_error("unsupported_grant_type", 400)
    if not client_id or not secret:
        return _form_error("invalid_request", 400)
    if not _token_limiter.allow(client_id[:80]):
        return _form_error("temporarily_unavailable", 429)
    if getattr(request.state, "via_bridge", False):
        service_id = await oauth_server.client_service_id(s, client_id)
        owner = await s.get(TriggerService, service_id) if service_id else None
        if _closed_for_bridge(request, owner):
            return _form_error("invalid_client", 401)
    try:
        token = await oauth_server.issue_token(s, client_id, secret)
    except oauth_server.TokenError as exc:
        log.warning("Token OAuth odrzucony dla klienta %s", client_id[:40])
        return _form_error(exc.error, exc.status)
    return JSONResponse(token, headers={"Cache-Control": "no-store"})


@public.get("/oauth/jwks")
async def oauth_jwks(s: AsyncSession = Depends(db_session)) -> dict[str, Any]:
    data = await oauth_server.jwks(s)
    await s.commit()
    return data


async def _authorize(request: Request, s: AsyncSession, svc: TriggerService) -> None:
    """Tryby OAuth webhooka i odbiornika SOAP: wymagany ``Authorization: Bearer``. Odrzucenie = 401 bez powodu."""
    mode = mode_of(svc.config)
    if mode in ("oauth_external", "oauth_internal"):
        bearer = request.headers.get("authorization", "")
        scheme, _, bearer_token = bearer.partition(" ")
        try:
            if scheme.lower() != "bearer" or not bearer_token.strip():
                raise AuthRejected("brak nagłówka Authorization: Bearer")
            if mode == "oauth_internal":
                await oauth_server.verify_token(s, svc.id, bearer_token.strip())
            else:
                await get_container(request).triggers.verifier.verify(
                    svc.config["auth"], bearer_token.strip()
                )
        except AuthRejected as exc:
            log.warning("Webhook %s odrzucony: %s", svc.id, exc.reason)
            raise DomainError(
                "triggers.unauthorized",
                "Brak autoryzacji.",
                status_code=401,
                headers={"WWW-Authenticate": "Bearer"},
            ) from exc


@public.get("/hooks/{token}")
async def verify_webhook(
    token: str, request: Request, s: AsyncSession = Depends(db_session)
) -> Response:
    """Potwierdzenie adresu przez dostawcę zdarzeń: sprawdza wskazany parametr i odsyła drugi jako zwykły tekst.
    Działa tylko, gdy usługa ma włączone potwierdzanie adresu."""
    svc = await service.find_by_token(s, token)
    verify = svc.config.get("verify") if svc is not None else None
    if svc is None or not verify or _closed_for_bridge(request, svc):
        raise NotFound("odbiornik", "-")
    if not _limiter.allow(svc.id):
        raise DomainError("triggers.rate_limited", "Zbyt wiele zdarzeń. Zwolnij.", status_code=429)
    query = request.query_params
    expected = verify.get("token", "")
    if expected and not hmac.compare_digest(
        query.get(verify["token_param"], "").encode(), expected.encode()
    ):
        await _rejected(request, svc.id, "Potwierdzenie adresu: zła wartość do sprawdzenia.")
        raise DomainError("triggers.verify_failed", "Brak autoryzacji.", status_code=403)
    challenge = query.get(verify["challenge_param"])
    if challenge is None:
        raise DomainError("triggers.no_challenge", "Brak parametru do odesłania.", status_code=400)
    if _reject_log.allow(
        svc.id
    ):  # ten sam limit co dla odrzuconych, żeby odpytywanie nie zapchało bazy
        shown = {
            k: v[:200] for k, v in query.items() if k != verify.get("token_param")
        }  # bez tokenu
        await get_container(request).triggers.record_verified(svc.id, shown, request.method)
    return PlainTextResponse(challenge[:2000], headers={"X-Content-Type-Options": "nosniff"})


async def _check_signature(request: Request, svc: TriggerService, body: bytes) -> None:
    signature = svc.config.get("signature")
    if not signature:
        return
    store = get_container(request).triggers.credential_store
    if store is None:  # bez sejfu podpisu nie da się sprawdzić, więc żądanie nie przechodzi
        raise DomainError("triggers.unauthorized", "Brak autoryzacji.", status_code=401)
    credential = await store.resolve(signature["credential_id"])
    secret = credential.secret.get("value") or credential.secret.get("token") or ""
    header = request.headers.get(signature["header"], "")
    stamp = request.headers.get(signature.get("timestamp_header") or "x-abpm-none", "")
    if not inbound.signature_ok(signature, secret, body, header, stamp):
        log.warning("Webhook %s odrzucony: zły podpis", svc.id)
        raise DomainError("triggers.unauthorized", "Brak autoryzacji.", status_code=401)


@public.post("/hooks/{token}", status_code=202)
async def receive_webhook(
    token: str, request: Request, s: AsyncSession = Depends(db_session)
) -> Response:
    """Publiczny odbiornik: bez logowania, uwierzytelnia sam token w adresie. Zdarzenie jest zapisywane od razu (202),
    proces startuje w tle; ``Idempotency-Key`` (albo ``X-Event-Id``) chroni przed podwójną dostawą."""
    body = await request.body()
    multipart = request.headers.get("content-type", "").startswith("multipart/form-data")
    svc = await service.find_by_token(s, token)
    if svc is None or _closed_for_bridge(request, svc):
        raise NotFound("odbiornik", "-")
    # pliki (multipart) mogą być większe niż sam JSON, do limitu magazynu plików
    if len(body) > (files.MAX_FILE_BYTES if multipart else service.MAX_PAYLOAD):
        await _rejected(request, svc.id, f"Zbyt duży ładunek ({len(body)} B).")
        raise DomainError("triggers.too_large", "Zbyt duży ładunek.", status_code=413)
    if not _limiter.allow(svc.id):
        await _rejected(request, svc.id, "Zbyt wiele zdarzeń na minutę (limit 300).")
        raise DomainError("triggers.rate_limited", "Zbyt wiele zdarzeń. Zwolnij.", status_code=429)
    try:
        await _authorize(request, s, svc)
    except DomainError:
        await _rejected(request, svc.id, "Brak autoryzacji (Bearer).")
        raise
    try:
        await _check_signature(request, svc, body)
    except DomainError as exc:
        await _rejected(request, svc.id, f"Podpis żądania: {exc.message}")
        raise
    payload: dict[str, Any] = {}
    if multipart:
        form = await request.form(max_files=service.MAX_SAMPLE_FILES)
        payload = await service.form_payload(s, svc.id, list(form.multi_items()))
        await s.commit()  # pliki zapisane, zanim sesja zostanie zamknięta
    elif body.strip():
        try:
            data = json.loads(body)
        except ValueError:
            data = {"value": body.decode("utf-8", "replace")[: service.MAX_PAYLOAD_TEXT]}
        payload = data if isinstance(data, dict) else {"value": data}
    key = request.headers.get("idempotency-key") or request.headers.get("x-event-id")
    svc_id, config = svc.id, dict(svc.config)
    await s.close()
    result = await get_container(request).triggers.deliver(
        svc_id, config, payload, (key or None) and key[:200], request.method
    )
    status = config.get("response_status", inbound.DEFAULT_STATUS)
    return Response(status_code=204) if status == 204 else JSONResponse(result, status_code=status)


async def _rejected(
    request: Request, svc_id: str, reason: str, payload: dict[str, Any] | None = None
) -> None:
    """Ślad odrzuconego żądania w dzienniku zdarzeń usługi (z limitem, żeby zalanie nie zapchało bazy)."""
    if _reject_log.allow(svc_id):
        await get_container(request).triggers.record_rejected(
            svc_id, reason, payload, request.method
        )


def _soap_reply(text: str, ns: str, status: int) -> Response:
    return Response(text, status_code=status, media_type=soap.content_type(ns))


@public.post("/soap/{token}")
async def receive_soap(
    token: str, request: Request, s: AsyncSession = Depends(db_session)
) -> Response:
    """Publiczny odbiornik SOAP: koperta 1.1 albo 1.2 na adres z tokenem (jak webhook). Zawartość operacji z ``Body``
    staje się ładunkiem zdarzenia (JSON). Odpowiedź to koperta z identyfikatorem zdarzenia albo SOAP Fault."""
    body = await request.body()
    svc = await service.find_by_token(s, token, "soap")
    if svc is None or _closed_for_bridge(request, svc):
        return _soap_reply(soap.fault_envelope("", "Nieznany odbiornik."), "", 404)
    if len(body) > service.MAX_PAYLOAD:
        await _rejected(request, svc.id, f"Zbyt duży ładunek ({len(body)} B).")
        return _soap_reply(soap.fault_envelope("", "Zbyt duży ładunek."), "", 413)
    if not _limiter.allow(svc.id):
        await _rejected(request, svc.id, "Zbyt wiele zdarzeń na minutę (limit 300).")
        return _soap_reply(soap.fault_envelope("", "Zbyt wiele zdarzeń. Zwolnij."), "", 429)
    try:
        await _authorize(request, s, svc)
    except DomainError:
        await _rejected(request, svc.id, "Brak autoryzacji (Bearer).")
        return _soap_reply(soap.fault_envelope("", "Brak autoryzacji."), "", 401)
    try:
        operation, payload, ns, reply = _read_envelope(body, svc.config.get("contract"))
    except soap.SoapError as exc:
        text = body.decode("utf-8", "replace")[: service.MAX_PAYLOAD_TEXT]
        await _rejected(request, svc.id, f"Niepoprawna koperta SOAP: {exc}", {"value": text})
        return _soap_reply(soap.fault_envelope(exc.ns, str(exc)), exc.ns, 422)
    key = request.headers.get("idempotency-key") or request.headers.get("x-event-id")
    svc_id = svc.id
    await s.close()
    event_id, fresh = await get_container(request).triggers.receive(
        svc_id, payload, (key or None) and key[:200], "SOAP"
    )
    ack = soap.ack_envelope(ns, operation, event_id, not fresh, **reply)
    return _soap_reply(ack, ns, 200)


def _read_envelope(
    body: bytes, agreed: dict[str, Any] | None
) -> tuple[str, dict[str, Any], str, dict[str, str]]:
    """Koperta → ``(operacja, ładunek, przestrzeń koperty, kształt odpowiedzi)``. Z kontraktem operacja musi być
    z listy, a pola przechodzą kontrolę i dostają typy."""
    operation, payload, ns = soap.parse_envelope(body, typed=agreed is None)
    if agreed is None:
        return operation, payload, ns, {}
    found = contract.operation(agreed, operation)
    if found is None:
        known = ", ".join(o["name"] for o in agreed["operations"])
        raise soap.SoapError(f"Nieznana operacja „{operation}”. Dostępne: {known}.", ns)
    if set(payload) == {"value"} and not any(f["name"] == "value" for f in found["fields"]):
        payload = payload["value"] or {}
    try:
        payload = contract.apply(found["fields"], payload)
    except ValueError as exc:
        raise soap.SoapError(str(exc), ns) from exc
    if len(agreed["operations"]) > 1:  # proces ma wiedzieć, którą operację wywołano
        payload = {"soap_operation": operation, **payload}
    reply = {"response": found["response"], "namespace": found["namespace"]}
    return operation, payload, ns, reply


@public.get("/soap/{token}")
async def soap_wsdl(
    token: str, request: Request, xsd: int | None = None, s: AsyncSession = Depends(db_session)
) -> Response:
    """WSDL odbiornika (``?wsdl``) i jego pliki XSD (``?xsd=1``). Są tylko dla usługi z kontraktem."""
    svc = await service.find_by_token(s, token, "soap")
    agreed = None if svc is None else svc.config.get("contract")
    if svc is None or agreed is None or _closed_for_bridge(request, svc):
        raise NotFound("odbiornik", "-")
    base = await _public_base(request, s) if getattr(request.state, "via_bridge", False) else None
    address = f"{(base or str(request.base_url)).rstrip('/')}/api/soap/{token}"
    text = contract.wsdl(agreed, svc.name, address) if xsd is None else None
    if xsd is not None:
        text = contract.xsd(agreed, xsd, address)
    if text is None:
        raise NotFound("plik XSD", str(xsd))
    return Response(text, media_type="text/xml; charset=utf-8")


class XsdIn(BaseModel):
    name: str = Field(max_length=120)
    text: str = Field(max_length=contract.MAX_WSDL)


class ContractIn(BaseModel):
    wsdl: str = Field(max_length=contract.MAX_WSDL)
    xsd: list[XsdIn] = Field(default_factory=list, max_length=contract.MAX_XSD_FILES)


@router.post("/soap-contract")
async def read_contract(body: ContractIn, _: Principal = Depends(manage)) -> dict[str, Any]:
    """Operacje i pola z wklejonego WSDL, zanim usługa zostanie zapisana."""
    agreed = contract.from_wsdl(body.wsdl, [f.model_dump() for f in body.xsd])
    return {"operations": agreed["operations"], "namespace": agreed["namespace"]}


async def _soap_service(s: AsyncSession, service_id: str) -> TriggerService:
    svc = await service.get(s, service_id)
    if svc.kind != "soap":
        raise DomainError("triggers.kind", "To nie jest odbiornik SOAP.", status_code=422)
    return svc


@router.get("/{service_id}/soap-example")
async def soap_example(
    service_id: str, _: Principal = Depends(view), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    """Przykładowa koperta każdej operacji kontraktu."""
    agreed = (await _soap_service(s, service_id)).config.get("contract")
    return {
        "operations": [
            {"name": o["name"], "envelope": contract.example_envelope(o)}
            for o in (agreed or {}).get("operations", [])
        ]
    }


class TestSoapIn(BaseModel):
    envelope: str = Field(min_length=1, max_length=service.MAX_PAYLOAD)
    idempotency_key: str | None = Field(default=None, max_length=200)


@router.post("/{service_id}/test-soap", status_code=202)
async def send_test_envelope(
    service_id: str,
    body: TestSoapIn,
    request: Request,
    _: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Testowa koperta: ta sama kontrola i droga co prawdziwe żądanie SOAP."""
    svc = await _soap_service(s, service_id)
    try:
        payload = _read_envelope(body.envelope.encode(), svc.config.get("contract"))[1]
    except soap.SoapError as exc:
        raise DomainError("triggers.soap_envelope", str(exc), status_code=422) from exc
    if not _limiter.allow(svc.id):
        raise DomainError("triggers.rate_limited", "Zbyt wiele zdarzeń. Zwolnij.", status_code=429)
    await s.close()
    event_id, fresh = await get_container(request).triggers.receive(
        service_id, payload, body.idempotency_key or None, "TEST"
    )
    return {"event_id": event_id, "duplicate": not fresh}


#: wypełnienia formularzy na jedną usługę i adres nadawcy (ochrona przed zalaniem przez jedną osobę)
_form_limiter = RateLimiter(limit=20, window=60.0)
#: wszystkie wypełnienia jednego formularza publicznego (każde uruchamia proces albo agenta, czyli kosztuje), także
#: z wielu adresów naraz: na minutę i na godzinę
_form_service_limits = (RateLimiter(limit=60, window=60.0), RateLimiter(limit=600, window=3600.0))


class FormSubmit(BaseModel):
    values: dict[str, Any] = Field(default_factory=dict)
    #: ten sam identyfikator = to samo wysłanie (ponowione kliknięcie, ponowione żądanie)
    submission_id: str | None = Field(default=None, max_length=100)
    #: kolejne pytanie w rozmowie: identyfikator zdarzenia poprzedniego pytania (historię buduje serwer)
    continue_from: str | None = Field(default=None, max_length=64)


async def _public_form(request: Request, s: AsyncSession, token: str) -> TriggerService:
    svc = await service.find_by_token(s, token, "form")
    if svc is None or _closed_for_bridge(request, svc):
        raise NotFound("formularz", "-")
    return svc


async def _public_form_page(request: Request, s: AsyncSession, token: str) -> TriggerService:
    svc = await _public_form(request, s, token)
    if not formtrigger.has_page(svc.config):
        raise NotFound("formularz", "-")
    return svc


async def _public_form_api(request: Request, s: AsyncSession, token: str) -> TriggerService:
    svc = await _public_form(request, s, token)
    if not formtrigger.has_api(svc.config):
        raise NotFound("formularz", "-")
    return svc


#: sesja gościa idzie w nagłówku, nie w ciasteczku (most je usuwa, a w ramce przeglądarki je blokują)
GUEST_HEADER = "x-xbpm-guest"
#: rodzaj elementu z gośćmi (``modules.guests``)
GUEST_KIND = "trigger"


async def _form_guest(
    request: Request, s: AsyncSession, svc: TriggerService
) -> guests.Visitor | None:
    """Gość z ważną sesją tej usługi. Sprawdzane przy każdym żądaniu (wyłączony gość wypada od razu)."""
    token = request.headers.get(GUEST_HEADER, "")[:200]
    return await get_container(request).guests.authenticate(s, GUEST_KIND, svc.id, token)


async def _form_identity(
    request: Request, s: AsyncSession, svc: TriggerService
) -> tuple[str | None, guests.Visitor | None]:
    """Właściciel rozmowy i gość. Przy dostępie dla zalogowanych albo gości brak sesji to 401."""
    access = formtrigger.access_of(svc.config)
    if access == "guest":
        guest = await _form_guest(request, s, svc)
        if guest is None:
            raise DomainError(
                "guests.required", "Zaloguj się kodem, żeby kontynuować.", status_code=401
            )
        # przedrostek: nazwa gościa nie pomyli się z nazwą użytkownika XBPM
        return f"guest:{guest.id}", guest
    if access != "login":
        return None, None
    user = await _form_user(request, s, svc)
    if user is None:
        raise DomainError("auth.required", "Zaloguj się, żeby kontynuować.", status_code=401)
    return user.username, None


async def _form_user(request: Request, s: AsyncSession, svc: TriggerService) -> Principal | None:
    """Formularz z logowaniem wymaga sesji (``None`` = brak sesji). Bez logowania nikt nie jest identyfikowany."""
    if svc.config.get("login_required") is not True:
        return None
    try:
        return await current_user(request, s)
    except DomainError as exc:
        if exc.status_code in (401, 403):
            return None
        raise


@public.get("/public-forms/{token}")
async def get_public_form(
    token: str, request: Request, lang: str = "", s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    """Definicja formularza dla osoby, która go wypełnia. Bez sesji, gdy formularz wymaga logowania albo kodu, odpowiedź
    ma tylko nazwę i ``needs_login`` albo ``needs_guest``."""
    svc = await _public_form_page(request, s, token)
    access = formtrigger.access_of(svc.config)
    guest = None
    if access == "login" and await _form_user(request, s, svc) is None:
        return {"name": svc.name, "login_required": True, "needs_login": True}
    if access == "guest" and (guest := await _form_guest(request, s, svc)) is None:
        return {
            "name": svc.name,
            "needs_login": False,
            "needs_guest": True,
            "theme": formtrigger.theme_of(svc.config),
            "can_send": await get_container(request).guests.can_request(s, GUEST_KIND, svc.id),
        }
    view = formtrigger.public_view(svc.name, svc.config)
    if lang and lang.replace("-", "").replace("_", "").isalnum() and len(lang) <= 20:
        scope = f"trigger:{svc.id}"
        view = formtrigger.localize_view(
            view, scope, await translations.prefix_values(s, scope, lang)
        )
    out = {**view, "needs_login": False}
    if guest is not None:
        out["guest"] = {"email": guest.email, "name": guest.name}
        # z rekordu gościa wychodzą tylko pola wskazane przez właściciela
        inputs = {f.key for f in forms.Form.model_validate(svc.config["form"]).input_fields()}
        filled = await get_container(request).guests.prefill(s, GUEST_KIND, svc.id, guest)
        out["values"] = {k: v for k, v in filled.items() if k in inputs}
    return out


class GuestCodeRequest(BaseModel):
    email: str = Field(min_length=1, max_length=320)


class GuestLogin(BaseModel):
    email: str = Field(min_length=1, max_length=320)
    code: str = Field(min_length=1, max_length=40)


async def _guest_form(request: Request, s: AsyncSession, token: str) -> TriggerService:
    svc = await _public_form_page(request, s, token)
    if formtrigger.access_of(svc.config) != "guest":
        raise NotFound("formularz", "-")
    return svc


def _ip(request: Request) -> str:
    return request.client.host if request.client else "?"


@public.post("/public-forms/{token}/guest/code", status_code=202)
async def request_guest_code(
    token: str, body: GuestCodeRequest, request: Request, s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    """„Wyślij mi kod”. Odpowiedź jest zawsze taka sama, więc nie zdradza, kto jest gościem."""
    svc = await _guest_form(request, s, token)
    get_container(request).guests.request_code(GUEST_KIND, svc.id, body.email, _ip(request))
    return {"ok": True}


@public.post("/public-forms/{token}/guest/login")
async def login_guest(
    token: str, body: GuestLogin, request: Request, s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    """Wymiana kodu na sesję gościa (kod działa raz)."""
    svc = await _guest_form(request, s, token)
    session, _ = await get_container(request).guests.login(
        s, GUEST_KIND, svc.id, body.email, body.code, _ip(request)
    )
    return {"token": session}


@public.post("/public-forms/{token}/guest/logout", status_code=204)
async def logout_guest(token: str, request: Request, s: AsyncSession = Depends(db_session)) -> None:
    await _guest_form(request, s, token)
    session = request.headers.get(GUEST_HEADER, "")[:200]
    if session:
        await get_container(request).guests.logout(s, session)


@public.post("/public-forms/{token}", status_code=202)
async def submit_public_form(
    token: str,
    body: FormSubmit,
    request: Request,
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Zatwierdzenie formularza: odpowiedź jest sprawdzana jak w zadaniu manualnym, zapisana jako zdarzenie i uruchamia
    proces w tle. Zły format = 422 z listą pól."""
    svc = await _public_form_page(request, s, token)
    who = request.client.host if request.client else "?"
    if not _form_limiter.allow(f"{svc.id}:{who}"):
        await _rejected(request, svc.id, "Zbyt wiele wypełnień formularza z jednego adresu.")
        raise DomainError(
            "triggers.rate_limited", "Zbyt wiele wysłań. Spróbuj za chwilę.", status_code=429
        )
    if not all([limit.allow(svc.id) for limit in _form_service_limits]):
        await _rejected(request, svc.id, "Zbyt wiele wypełnień formularza w krótkim czasie.")
        raise DomainError(
            "triggers.rate_limited", "Zbyt wiele wysłań. Spróbuj za chwilę.", status_code=429
        )
    owner, guest = await _form_identity(request, s, svc)
    form = forms.Form.model_validate(svc.config["form"])
    given = body.values
    chat: dict[str, Any] | None = None
    if conversation.enabled(svc.config):
        if body.continue_from:
            chat, carried = await conversation.continue_from(s, svc, body.continue_from, owner)
            if svc.config["conversation"].get("followup_field"):
                # pozostałe pola zostają z pierwszego pytania, przeglądarka podaje tylko pole kolejnych pytań
                given = {**carried, **given}
        else:
            chat = conversation.first_turn()
    values, issues = forms.validate_values(form, given)
    if issues:
        raise DomainError(
            "forms.invalid", "Formularz zawiera błędy.", issues=issues, status_code=422
        )
    payload: dict[str, Any] = dict(values)
    if owner is not None:
        payload["_submitted_by"] = owner
    if guest is not None:
        payload[formtrigger.GUEST_KEY] = {"email": guest.email, "name": guest.name}
        if guest.record_id:
            payload[formtrigger.GUEST_KEY]["record_id"] = guest.record_id
    if chat is not None:
        payload[conversation.KEY] = chat
    key = (body.submission_id or "").strip() or None
    svc_id = svc.id
    await s.close()
    event_id, fresh = await get_container(request).triggers.receive(
        svc_id, payload, key and f"form:{key}"[:200], request.method
    )
    return {"event_id": event_id, "duplicate": not fresh}


_answer_limiter = RateLimiter(limit=240, window=60.0)


async def _answer_access(
    request: Request, s: AsyncSession, token: str
) -> tuple[TriggerService, str | None]:
    """Strona z rozmową: usługa z włączoną rozmową i właściciel rozmowy (przy logowaniu albo kodzie, inaczej ``None``)."""
    svc = await _public_form_page(request, s, token)
    if not conversation.enabled(svc.config):
        raise NotFound("rozmowa", "-")
    who = request.client.host if request.client else "?"
    if not _answer_limiter.allow(f"{svc.id}:{who}"):
        raise DomainError("triggers.rate_limited", "Zbyt wiele zapytań. Zwolnij.", status_code=429)
    owner, _ = await _form_identity(request, s, svc)
    return svc, owner


@public.get("/public-forms/{token}/answers/{event_id}")
async def get_form_answer(
    token: str, event_id: str, request: Request, s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    """Odpowiedź na pytanie z rozmowy: ``working`` (loader), ``manual`` (kontakt), ``done`` albo ``failed``."""
    svc, username = await _answer_access(request, s, token)
    return await conversation.view(s, svc, event_id, username)


@public.get("/public-forms/{token}/answers/{event_id}/files/{artifact_id}")
async def get_form_answer_file(
    token: str,
    event_id: str,
    artifact_id: str,
    request: Request,
    s: AsyncSession = Depends(db_session),
) -> FileResponse:
    """Plik z wyniku procesu (tylko ten, który odpowiedź wymienia), zawsze jako załącznik."""
    svc, username = await _answer_access(request, s, token)
    path, name = await conversation.file_of(
        s, svc, event_id, artifact_id, get_container(request).runs.runs_dir, username
    )
    return FileResponse(path, filename=name, content_disposition_type="attachment")


@public.get("/form-api/{token}/openapi.json")
async def form_openapi(
    token: str, request: Request, s: AsyncSession = Depends(db_session)
) -> Response:
    """Opis OpenAPI formularza z włączonym API: pola, ich typy i sposób autoryzacji."""
    svc = await _public_form_api(request, s, token)
    return JSONResponse(
        formapi.openapi(svc.name, token, svc.config),
        headers=formtrigger.cors_headers(svc.config, request.headers.get("origin")),
    )


@public.options("/form-api/{token}", include_in_schema=False)
@public.options("/form-api/{token}/openapi.json", include_in_schema=False)
async def form_api_preflight(
    token: str, request: Request, s: AsyncSession = Depends(db_session)
) -> Response:
    """Zapytanie wstępne przeglądarki (CORS). Strona spoza listy usługi dostaje odpowiedź bez zgody."""
    svc = await _public_form_api(request, s, token)
    cors = formtrigger.cors_headers(svc.config, request.headers.get("origin"))
    return Response(status_code=204, headers=cors)


@public.post("/form-api/{token}", status_code=202)
async def submit_form_api(
    token: str, request: Request, s: AsyncSession = Depends(db_session)
) -> Response:
    """API formularza: body to obiekt JSON z polami (klucz pola → wartość). Sprawdzane jak na stronie, uruchamia ten
    sam proces. ``Idempotency-Key`` chroni przed podwójnym wysłaniem. Strona z listy usługi (CORS) dostaje zgodę
    przeglądarki także przy błędzie, żeby jej skrypt mógł pokazać, które pola są złe."""
    body = await request.body()
    svc = await _public_form_api(request, s, token)
    cors = formtrigger.cors_headers(svc.config, request.headers.get("origin"))
    try:
        result = await _submit_form_api(request, s, svc, body)
    except DomainError as exc:
        exc.headers = {**(exc.headers or {}), **cors}
        raise
    return JSONResponse(result, status_code=202, headers=cors)


async def _submit_form_api(
    request: Request, s: AsyncSession, svc: TriggerService, body: bytes
) -> dict[str, Any]:
    if len(body) > service.MAX_PAYLOAD:
        await _rejected(request, svc.id, f"Zbyt duży ładunek ({len(body)} B).")
        raise DomainError("triggers.too_large", "Zbyt duży ładunek.", status_code=413)
    if not _limiter.allow(svc.id):
        await _rejected(request, svc.id, "Zbyt wiele zdarzeń na minutę (limit 300).")
        raise DomainError("triggers.rate_limited", "Zbyt wiele zdarzeń. Zwolnij.", status_code=429)
    try:
        await _authorize(request, s, svc)
    except DomainError:
        await _rejected(request, svc.id, "Brak autoryzacji (Bearer).")
        raise
    try:
        data = json.loads(body)
    except ValueError:
        data = None
    if not isinstance(data, dict):
        raise DomainError(
            "forms.invalid", "Body musi być obiektem JSON z polami formularza.", status_code=422
        )
    form = forms.Form.model_validate(svc.config["form"])
    values, issues = forms.validate_values(form, formtrigger.from_api(svc.config, form, data))
    # błędy wskazują pole pod nazwą, której użył nadawca
    issues = [
        replace(
            i, path=f"values.{formtrigger.json_name(svc.config, i.path.removeprefix('values.'))}"
        )
        for i in issues
    ]
    if issues:
        raise DomainError(
            "forms.invalid", "Formularz zawiera błędy.", issues=issues, status_code=422
        )
    key = (request.headers.get("idempotency-key") or "").strip()
    svc_id = svc.id
    await s.close()
    event_id, fresh = await get_container(request).triggers.receive(
        svc_id, values, f"api:{key}"[:200] if key else None, request.method
    )
    return {"event_id": event_id, "duplicate": not fresh}


async def _mark_bridge(request: Request, s: AsyncSession = Depends(db_session)) -> None:
    if not await _bridge_enabled(s):
        raise NotFound("odbiornik", "-")
    request.state.via_bridge = True


#: te same publiczne adresy dla mostu (aplikacja ``bridge``): wpuszczają tylko usługi dostępne z zewnątrz. Most
#: przekazuje wyłącznie tutaj, więc nie da się przez niego sięgnąć do reszty API ani do usług wewnętrznych.
bridge = APIRouter(prefix="/bridge", dependencies=[Depends(_mark_bridge)])
bridge.include_router(public)
