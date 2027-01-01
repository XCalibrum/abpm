# SPDX-License-Identifier: LicenseRef-ABPM
"""Publiczne API stron (``/api/public-pages/{token}`` i to samo przez most). Osobne trasy, bez sesji i bez praw.

Każde żądanie: token włączonej publikacji, ewentualne logowanie, limit, strona z listy publikacji, komponent w
zatwierdzonej postaci i parametry sprawdzone przez ``public.Visit``. Sesja zalogowanego niczego nie dodaje.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import Response
from fastapi.routing import APIRoute
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import taint
from app.core.errors import DomainError, Issue, NotFound, ValidationFailed
from app.core.ratelimit import RateLimiter
from app.deps import db_session, get_container
from modules import audit, files, objects, settings, translations
from modules.identity import Principal
from modules.identity.deps import current_user
from modules.pages import (
    addon_blocks,
    apps,
    data,
    devices,
    guest_port,
    public,
    publication,
    record_form,
    service,
)
from modules.pages.models import Page, PageDevice, PagePublication
from modules.pages.spec import (
    END_PARAM,
    GUEST_EMAIL_PARAM,
    GUEST_PARAM,
    PAGE_PREFIX,
    RECORD_PARAM,
    SLOT_PARAMS,
    START_PARAM,
    Component,
    PageSpec,
)

#: przed sprawdzeniem tokenu: zgadywanie i zalewanie z jednego adresu
_ip_guard = RateLimiter(limit=600, window=60.0)
_reads = RateLimiter(limit=300, window=60.0)
_reads_all = RateLimiter(limit=3000, window=60.0)
#: zapisy gości: z jednego adresu i łącznie dla publikacji (każdy może uruchomić wyzwalacze rekordów)
_writes_ip = RateLimiter(limit=10, window=60.0)
_writes_all = (RateLimiter(limit=60, window=60.0), RateLimiter(limit=300, window=3600.0))

#: parowanie: kod ma 8 znaków, więc zgadywanie musi być wolne
_pair_ip = RateLimiter(limit=10, window=60.0)
_pair_all = RateLimiter(limit=60, window=60.0)

#: największe dane jednego zapisu gościa (znaki JSON)
MAX_WRITE = 64_000
MAX_OFFSET = 10_000
#: jak daleko naprzód gość może rezerwować i zapas na różnicę stref czasowych
MAX_AHEAD = timedelta(days=366)
ZONE_SLACK = timedelta(hours=14)

public_router = APIRouter(prefix="/public-pages", tags=["public-pages"])


def _too_many() -> DomainError:
    return DomainError(
        "pages.rate_limited", "Zbyt wiele zapytań. Spróbuj za chwilę.", status_code=429
    )


def _who(request: Request) -> str:
    return request.client.host if request.client else "?"


def _device(request: Request) -> PageDevice | None:
    return getattr(request.state, "device", None)


async def _device_publication(request: Request, s: AsyncSession, slug: str) -> PagePublication:
    """Urządzenie z ciasteczkiem tokenu: ta sama zgoda co dla gości, także przy wyłączonym linku dla wszystkich."""
    device, page = await devices.authenticate(s, slug, request.cookies.get(devices.COOKIE, ""))
    pub = await publication.find(s, page.id)
    if pub is None:
        raise DomainError(
            "kiosk.no_consent",
            "Właściciel strony nie wybrał jeszcze, co pokazywać na urządzeniach.",
            status_code=404,
        )
    request.state.device = device
    if not _reads.allow(f"device:{device.id}") or not _reads_all.allow(pub.page_id):
        raise _too_many()
    return pub


async def _publication(request: Request, s: AsyncSession, token: str) -> PagePublication:
    if page_id := getattr(request.state, "preview", None):
        return await publication.draft(s, page_id)
    if not _ip_guard.allow(_who(request)):
        raise _too_many()
    if getattr(request.state, "kiosk", False):
        return await _device_publication(request, s, token)
    pub = await publication.by_token(s, token)
    if getattr(request.state, "via_bridge", False) and not pub.external:
        raise NotFound("strona", "-")
    if not _reads.allow(f"{pub.page_id}:{_who(request)}") or not _reads_all.allow(pub.page_id):
        raise _too_many()
    return pub


async def _user(request: Request, s: AsyncSession) -> Principal | None:
    try:
        return await current_user(request, s)
    except DomainError as exc:
        if exc.status_code in (401, 403):
            return None
        raise


@dataclass
class Door:
    """Sprawdzone wejście gościa (albo urządzenia) na jedną stronę publikacji."""

    pub: PagePublication
    page: Page
    visit: public.Visit
    shown: public.Shown
    actor: str
    hidden: frozenset[str] = frozenset()

    async def component(self, component_id: str, *kinds: str) -> tuple[Component, PageSpec]:
        c = self.shown.find(component_id, *kinds)
        service.ensure_shown(c.model_dump(), self.hidden)
        spec = PageSpec.model_construct(name=self.page.name, components=list(self.shown.components))
        return c, spec

    async def params(self, raw: str) -> dict[str, str]:
        return await self.visit.params(self.page.id, _params(raw))


def _params(raw: str) -> dict[str, str]:
    if not raw:
        return {}
    try:
        value = json.loads(raw) if len(raw) <= 6000 else None
        if not isinstance(value, dict) or len(value) > 20:
            raise ValueError
        return {str(k)[:40]: str(v)[:200] for k, v in value.items()}
    except (ValueError, RecursionError):
        raise ValidationFailed(
            "Popraw filtry strony.",
            [Issue("pages.bad_params", "Filtry mają niepoprawny format.", "params")],
        ) from None


def _guests(request: Request) -> guest_port.PageGuests:
    return get_container(request).page_guests


def _session(request: Request) -> str:
    return request.headers.get(guest_port.HEADER, "")[:200]


async def _visitor(
    request: Request, s: AsyncSession, pub: PagePublication
) -> guest_port.Visitor | None:
    """Sprawdzane przy każdym żądaniu. Token tabletu nie zastępuje gościa."""
    return await _guests(request).authenticate(s, pub.page_id, _session(request))


async def _enter(
    request: Request, s: AsyncSession, token: str, page_id: str, *, guest_optional: bool = False
) -> Door:
    pub = await _publication(request, s, token)
    actor = getattr(request.state, "preview_actor", "public")
    guest: guest_port.Visitor | None = None
    if pub.guest_required and not guest_optional:
        guest = await _visitor(request, s, pub)
        if guest is None:
            raise DomainError(
                "guests.required", "Zaloguj się kodem, żeby kontynuować.", status_code=401
            )
        actor = f"guest:{guest.id}"
    # token urządzenia zastępuje logowanie
    if pub.login_required and _device(request) is None:
        user = await _user(request, s)
        if user is None:
            raise DomainError(
                "auth.required", "Zaloguj się, żeby zobaczyć stronę.", status_code=401
            )
        # zalogowany ogląda stronę w XBPM, według swoich uprawnień, a nie wyboru dla gości
        raise DomainError("pages.internal", "Otwórz stronę w XBPM.", status_code=409)
    pages = await publication.shown_pages(s, pub)
    page = await s.get(Page, page_id) if page_id in pages and pub.page_id in pages else None
    if page is None:
        raise NotFound("strona", "-")
    mine = {}
    if guest is not None:
        mine = {GUEST_PARAM: guest.person_id, GUEST_EMAIL_PARAM: guest.email}
    hidden = await service.hidden_objects(s, page, None)
    objects.records.HIDDEN_OBJECTS.set(hidden)
    return Door(pub, page, public.Visit(s, pages, mine), pages[page_id], actor, hidden)


# ------------------------------------------------------------------------------------------------ strona


async def _view(
    s: AsyncSession, pub: PagePublication, page: Page, pages: dict[str, public.Shown], lang: str
) -> dict[str, Any]:
    shown = pages[page.id]
    components = [publication.view_component(c) for c in shown.components]
    targets = await service.link_targets(s, None, page, only=set(pages))
    #: opis strony jest dla zespołu, gość go nie dostaje
    title = page.name
    if lang and lang.replace("-", "").replace("_", "").isalnum() and len(lang) <= 20:
        found = await translations.prefix_values(s, f"page:{page.id}", lang)
        title = found.get(f"page:{page.id}:name", title)
        for c in components:
            _localize(c, f"page:{page.id}:c:{c['id']}", found)
        for target in targets:
            others = await translations.prefix_values(s, f"page:{target}", lang)
            targets[target] = others.get(f"page:{target}:name", targets[target])
    return {
        "name": title,
        "needs_login": False,
        "page": {
            "id": page.id,
            "name": title,
            "description": "",
            "components": components,
        },
        "nav": {"targets": targets},
        "css": service.page_css(page),
        "look": await service.page_look(s, page),
    }


def _localize(c: dict[str, Any], scope: str, found: dict[str, str]) -> None:
    for key, ref in (("title", "title"), ("submit_label", "submit"), ("success_text", "success")):
        c[key] = found.get(f"{scope}:{ref}", c[key])
    for key in ("eyebrow", "accent", "note"):
        if c.get(key):
            c[key] = found.get(f"{scope}:{key}", c[key])
    if c.get("text"):
        c["text"] = found.get(f"{scope}:text", c["text"])
    for item in c.get("items") or []:
        for key in ("title", "text", "badge", "value", "unit", "link_label", "group"):
            if item[key]:
                item[key] = found.get(f"{scope}:i:{item['id']}:{key}", item[key])
        item["points"] = [
            found.get(f"{scope}:i:{item['id']}:p:{n}", p) for n, p in enumerate(item["points"])
        ]
    if c.get("points"):
        c["points"] = [found.get(f"{scope}:p:{n}", p) for n, p in enumerate(c["points"])]
    for i, sec in enumerate(c.get("sections") or []):
        sec["title"] = found.get(f"{scope}:s:{i}:title", sec["title"])
        for f in sec["fields"]:
            for key in ("label", "help"):
                f[key] = found.get(f"{scope}:f:{f['key']}:{key}", f[key])


@public_router.get("/{token}")
async def open_publication(
    token: str, request: Request, lang: str = "", s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    """Strona główna publikacji. Z logowaniem bez sesji odpowiedź ma nazwę i ``needs_login``, a z sesją
    ``internal_page``: zalogowany przechodzi na stronę w XBPM."""
    pub = await _publication(request, s, token)
    pages = await publication.shown_pages(s, pub)
    page = await s.get(Page, pub.page_id) if pub.page_id in pages else None
    if page is None:
        raise NotFound("strona", "-")
    device = _device(request)
    if device is None and pub.login_required:
        if await _user(request, s) is None:
            return {"name": page.name, "needs_login": True}
        return {"name": page.name, "needs_login": False, "internal_page": pub.page_id}
    guest = None
    if pub.guest_required and (guest := await _visitor(request, s, pub)) is None:
        gate: dict[str, Any] = {
            "name": page.name,
            "needs_login": False,
            "needs_guest": True,
            "can_send": await _guests(request).can_request(s, pub.page_id),
        }
        if device is not None:
            gate["device"] = _device_settings(device)
        return gate
    out = await _view(s, pub, page, pages, lang)
    if guest is not None:
        out["guest"] = {"email": guest.email, "name": guest.name}
    if device is not None:
        _kiosk_only(out)
        out["device"] = _device_settings(device)
    return out


def _device_settings(device: PageDevice) -> dict[str, Any]:
    return {
        "name": device.name,
        "idle_seconds": device.idle_seconds,
        "refresh_seconds": device.refresh_seconds,
    }


def _kiosk_only(view: dict[str, Any]) -> None:
    """Na tablecie nie ma przycisków prowadzących pod zewnętrzny adres: nie byłoby z niego powrotu."""
    page = view["page"]
    page["components"] = [
        c for c in page["components"] if not (c["type"] == "button" and c["action"] == "url")
    ]
    for c in page["components"]:
        for item in c.get("items") or []:
            if item["link"] and not item["link"].startswith(("#", PAGE_PREFIX)):
                item["link"] = ""


@public_router.get("/{token}/frame")
async def frame_policy(
    token: str, request: Request, s: AsyncSession = Depends(db_session)
) -> Response:
    """Kto może osadzić stronę w ramce, dla serwera plików przed aplikacją (nginx ``auth_request``). Zawsze 204."""
    return Response(status_code=204, headers={"X-Frame-Ancestors": await frame_ancestors(s, token)})


async def frame_ancestors(s: AsyncSession, token: str) -> str:
    """Wartość ``frame-ancestors`` dla ``/public/page/<token>``: lista z publikacji albo ``'none'``."""
    try:
        pub = await publication.by_token(s, token)
    except NotFound:
        return "'none'"
    return " ".join(["'self'", *pub.origins]) if pub.origins else "'none'"


@public_router.get("/{token}/pages/{page_id}")
async def open_page(
    token: str,
    page_id: str,
    request: Request,
    lang: str = "",
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    door = await _enter(request, s, token, page_id)
    out = await _view(s, door.pub, door.page, door.visit.pages, lang)
    if _device(request) is not None:
        _kiosk_only(out)
    return out


@public_router.get("/{token}/pages/{page_id}/images/{image_id}")
async def page_image(
    token: str,
    page_id: str,
    image_id: str,
    request: Request,
    s: AsyncSession = Depends(db_session),
) -> Response:
    """Zdjęcie pokazywane przez udostępniony element strony. Tą trasą działa też przez most i w paczce."""
    door = await _enter(request, s, token, page_id, guest_optional=True)
    used: set[str] = set()
    for c in door.shown.components:
        used |= c.image_ids() | {i.image_id for sec in c.sections for i in sec.images}
    if image_id not in used:
        raise NotFound("zdjęcie", image_id[:36])
    row = await files.images.get(s, image_id)
    await s.refresh(row, ["data"])
    headers = {
        "Content-Security-Policy": "sandbox; default-src 'none'",
        "Cache-Control": "private, no-store" if _device(request) else "private, max-age=300",
    }
    if door.pub.origins and not _device(request):
        headers["Cross-Origin-Resource-Policy"] = "cross-origin"
    return Response(row.data, media_type=row.content_type, headers=headers)


_BASE = "/{token}/pages/{page_id}/components/{component_id}"


def _empty(c: Component) -> dict[str, Any]:
    """Komponent bez wartości parametru, od którego zależy: nic, a nie wszystko."""
    if c.type == "table":
        return {"columns": [], "rows": [], "total": 0, "offset": 0}
    if c.type == "kpi":
        return {"value": None, "metric": c.metric, "count": 0}
    if c.type == "chart":
        return {"kind": c.chart, "points": [], "series": [], "truncated": False}
    if c.type == "filter":
        return {"param": c.param, "options": [], "labels": {}}
    if c.type == "record":
        return {"empty": True}
    if c.type == "kanban":
        return {"columns": [], "movable": False}
    if c.type == "timeline":
        return {"columns": [], "items": [], "total": 0, "truncated": False}
    if c.type == "calendar":
        return {"timed": False, "items": [], "need": RECORD_PARAM, "truncated": False}
    if c.type == "gallery" and c.gallery_view == "rows" and c.group_by:
        return {"rows": [], "categories": 0, "next": 0}
    return {"items": [], "total": 0, "offset": 0}


@public_router.get(_BASE + "/data")
async def component_data(
    token: str,
    page_id: str,
    component_id: str,
    request: Request,
    params: str = "",
    offset: int = 0,
    window_from: str = "",
    window_to: str = "",
    column: str | None = Query(default=None, max_length=80),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    door = await _enter(request, s, token, page_id)
    c, spec = await door.component(component_id)
    if c.type in public.STATIC or c.type == "form":
        return {}
    given = await door.params(params)
    if not public.bound(c, given):
        return _empty(c)
    if c.type == "filter":
        return await data.filter_options(s, c, c.filters)
    window = (_moment(window_from), _moment(window_to))
    out = await data.component_data(
        s, spec, component_id, given, min(max(0, offset), MAX_OFFSET), window, column
    )
    if c.type == "calendar":
        # identyfikatory rezerwacji nie wychodzą na zewnątrz
        out["items"] = [{**item, "id": str(n), "lines": []} for n, item in enumerate(out["items"])]
    return out


def _moment(raw: str) -> datetime | None:
    return data.moment(raw[:40]) if raw else None


@public_router.get(_BASE + "/block")
async def component_block(
    token: str,
    page_id: str,
    component_id: str,
    request: Request,
    s: AsyncSession = Depends(db_session),
) -> dict[str, str]:
    """Klocek dodatku: token jego publicznej strony. Dalej gość rozmawia już z dodatkiem."""
    door = await _enter(request, s, token, page_id)
    _, spec = await door.component(component_id, "addon")
    return await addon_blocks.opened(s, spec, component_id)


@public_router.get(_BASE + "/records/{record_id}")
async def component_record(
    token: str,
    page_id: str,
    component_id: str,
    record_id: str,
    request: Request,
    params: str = "",
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    door = await _enter(request, s, token, page_id)
    c, spec = await door.component(component_id, "timeline")
    given = await door.params(params)
    if "detail" not in door.shown.actions.get(c.id, set()) or not public.bound(c, given):
        raise NotFound("rekord", record_id)
    out = await data.record_detail(
        s, spec, component_id, record_id[:36], given, actor_id=door.actor
    )
    await s.commit()
    return out


@public_router.get(_BASE + "/media/{record_id}")
async def component_media(
    token: str,
    page_id: str,
    component_id: str,
    record_id: str,
    request: Request,
    params: str = "",
    s: AsyncSession = Depends(db_session),
) -> Response:
    door = await _enter(request, s, token, page_id)
    c, spec = await door.component(component_id, "gallery")
    given = await door.params(params)
    if not c.media_field or not public.bound(c, given):
        raise NotFound("plik", record_id)
    file, content = await apps.media(s, spec, component_id, given, record_id[:36])
    headers = {
        "Content-Security-Policy": "sandbox; default-src 'none'; img-src 'self'; media-src 'self'",
        # po odwołaniu urządzenia nic nie zostaje w jego pamięci podręcznej
        "Cache-Control": "private, no-store" if _device(request) else "private, max-age=300",
        "Accept-Ranges": "bytes",
    }
    if door.pub.origins and not _device(request):
        # zdjęcia i filmy w paczce na serwerze właściciela ładują się z innej domeny
        headers["Cross-Origin-Resource-Policy"] = "cross-origin"
    part = apps.byte_range(request.headers.get("range", ""), len(content))
    if part is None:
        return Response(content, media_type=file.content_type, headers=headers)
    start, end = part
    headers["Content-Range"] = f"bytes {start}-{end}/{len(content)}"
    return Response(
        content[start : end + 1], status_code=206, media_type=file.content_type, headers=headers
    )


# ------------------------------------------------------------------------------------------------ zapisy


class GuestCodeRequest(BaseModel):
    email: str = Field(min_length=1, max_length=320)


class GuestLogin(BaseModel):
    email: str = Field(min_length=1, max_length=320)
    code: str = Field(min_length=1, max_length=40)


async def _guest_publication(request: Request, s: AsyncSession, token: str) -> PagePublication:
    pub = await _publication(request, s, token)
    if not pub.guest_required:
        raise NotFound("strona", "-")
    return pub


@public_router.post("/{token}/guest/code", status_code=202)
async def request_guest_code(
    token: str, body: GuestCodeRequest, request: Request, s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    """„Wyślij mi kod”. Odpowiedź jest zawsze taka sama, więc nie zdradza, kto jest gościem."""
    pub = await _guest_publication(request, s, token)
    await _guests(request).request_code(s, pub.page_id, body.email, _who(request))
    return {"ok": True}


@public_router.post("/{token}/guest/login")
async def login_guest(
    token: str, body: GuestLogin, request: Request, s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    pub = await _guest_publication(request, s, token)
    session = await _guests(request).login(s, pub.page_id, body.email, body.code, _who(request))
    return {"token": session}


@public_router.post("/{token}/guest/logout", status_code=204)
async def logout_guest(token: str, request: Request, s: AsyncSession = Depends(db_session)) -> None:
    await _guest_publication(request, s, token)
    if session := _session(request):
        await _guests(request).logout(s, session)


class FormIn(BaseModel):
    data: dict[str, Any] = Field(default_factory=dict)


class MoveIn(BaseModel):
    to: str = Field(min_length=1, max_length=80)


def _limit_write(request: Request, door: Door) -> None:
    ok = _writes_ip.allow(f"{door.pub.page_id}:{_who(request)}")
    if not ok or not all([limit.allow(door.pub.page_id) for limit in _writes_all]):
        raise _too_many()


def _audit_write(
    s: AsyncSession, request: Request, door: Door, component_id: str, action: str, record_id: str
) -> None:
    device = _device(request)
    data_ = {"component": component_id, "action": action, "record": record_id}
    if device is not None:
        data_["device"] = device.name
    audit.record(
        s,
        action="page.public_write",
        actor_type=audit.ActorType.API
        if door.actor == "public" or door.actor.startswith("guest:")
        else audit.ActorType.USER,
        actor_id=f"device:{device.id}" if device else door.actor,
        target_type="page",
        target_id=door.page.id,
        data=data_,
        ip=_who(request),
    )


def _missing(c: Component, given: dict[str, str]) -> str | None:
    """Parametr wypełniający pole, którego gość nie przekazał (albo przekazał niewiarygodny)."""
    needed = [p.param for p in c.prefill]
    if c.form_mode == "edit":
        needed.append(RECORD_PARAM)
    return next((n for n in needed if not given.get(n)), None)


@public_router.get(_BASE + "/form")
async def form_view(
    token: str,
    page_id: str,
    component_id: str,
    request: Request,
    params: str = "",
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    door = await _enter(request, s, token, page_id)
    c, spec = await door.component(component_id, "form")
    given = await door.params(params)
    empty = {"object": "", "mode": c.form_mode, "empty": True}
    if need := _missing(c, given):
        return {**empty, "need": "slot"} if need in SLOT_PARAMS else empty
    if not public.bound(c, given):
        return empty
    out = await record_form.view(s, spec, component_id, given, "", actor_id=door.actor)
    await s.commit()
    keys = {f["key"] for f in out.get("fields") or []}
    out.pop("title", None)
    out["object"] = ""
    if "ref_labels" in out:
        out["ref_labels"] = {k: v for k, v in out["ref_labels"].items() if k in keys}
    return out


#: błędy zapisu, które gość może zobaczyć. Pozostałe (np. „wartość już istnieje”) zdradzałyby cudze dane
_SAFE_ISSUES = ("forms.", "objects.booking_", "pages.")
_HIDDEN_ISSUE = "Nie udało się zapisać tej wartości. Sprawdź ją albo skontaktuj się z nami."


def _safe_errors(exc: ValidationFailed, keys: set[str]) -> ValidationFailed:
    issues = []
    for i in exc.issues:
        known = i.path.rsplit(".", 1)[-1] in keys
        # błąd wartości pola spoza formularza nazwałby to pole
        if i.code.startswith(_SAFE_ISSUES) and (known or not i.code.startswith("forms.")):
            issues.append(i)
        else:
            issues.append(Issue("pages.not_saved", _HIDDEN_ISSUE, i.path if known else "data"))
    return ValidationFailed("Popraw dane.", issues)


def _safe_refusal(exc: DomainError) -> DomainError:
    """Inne odmowy zapisu (np. blokada rekordu) niosą nazwy przebiegów i limity: gość dostaje ogólny komunikat."""
    if isinstance(exc, NotFound) or exc.code.startswith("pages."):
        return exc
    return DomainError("pages.not_saved", _HIDDEN_ISSUE, status_code=exc.status_code)


def _check_slot(obj: Any, c: Component, shown: public.Shown, given: dict[str, str]) -> None:
    """Termin od gościa musi pochodzić z siatki kalendarza tej strony: godziny, długość, dzień i przyszłość."""
    filled = {p.param: p.field for p in c.prefill}
    if START_PARAM not in filled:
        return
    bad = DomainError("pages.bad_slot", "Tego terminu nie można zarezerwować. Wybierz inny.")
    calendar = next(
        (
            x
            for x in shown.components
            if x.type == "calendar"
            and x.bookable
            and x.object_id == c.object_id
            and x.start_field == filled[START_PARAM]
            and x.end_field == filled.get(END_PARAM, "")
        ),
        None,
    )
    if calendar is None:
        raise bad
    timed = any(
        f["key"] == filled[START_PARAM] and f.get("date_format") == "datetime" for f in obj.fields
    )
    start = data.moment(given.get(START_PARAM))
    end = data.moment(given.get(END_PARAM)) if END_PARAM in filled else None
    now = datetime.now()
    if start is None or start > now + MAX_AHEAD:
        raise bad
    if calendar.weekdays == "workdays" and start.weekday() > 4:
        raise bad
    if not timed:
        if (end is not None and end.date() != start.date()) or start.date() < (
            now - timedelta(days=1)
        ).date():
            raise bad
        return
    if len(given.get(START_PARAM, "")) != 16 or start < now - ZONE_SLACK:
        raise bad
    day = start.replace(hour=0, minute=0)
    first = day + timedelta(hours=calendar.day_from)
    last = day + timedelta(hours=calendar.day_to)
    step = timedelta(minutes=calendar.slot_minutes)
    finish = end if end is not None else start + step
    if not (first <= start < finish <= last) or (start - first) % step or (finish - start) % step:
        raise bad


async def _save(
    request: Request,
    s: AsyncSession,
    door: Door,
    component_id: str,
    params: str,
    record_id: str | None,
    values: dict[str, Any],
) -> dict[str, Any]:
    c, spec = await door.component(component_id, "form")
    needed = "create" if record_id is None else "edit"
    if needed not in door.shown.actions.get(c.id, set()):
        raise NotFound("komponent", component_id)
    _limit_write(request, door)
    if len(json.dumps(values, default=str)) > MAX_WRITE:
        raise DomainError("pages.too_large", "Zbyt duże dane.", status_code=413)
    given = await door.params(params)
    if record_id is not None and record_id != given.get(RECORD_PARAM):
        raise NotFound("rekord", record_id)
    if _missing(c, given) or not public.bound(c, given):
        raise DomainError("pages.no_slot", "Najpierw wybierz to, czego dotyczy formularz.")
    obj = await objects.get_live(s, c.object_id or "")
    if record_id is None:
        _check_slot(obj, c, door.shown, given)
    try:
        out = await record_form.save(
            s, spec, component_id, given, record_id, values, actor_id=door.actor
        )
    except ValidationFailed as exc:
        keys = {f.key for sec in c.sections for f in sec.fields} | set(c.columns)
        raise _safe_errors(exc, keys) from None
    except DomainError as exc:
        raise _safe_refusal(exc) from None
    # dane z internetu są obce dla agentów, które je później przeczytają
    rec = await objects.records.get_record(s, obj, out["id"])
    await objects.records.mark_origin(s, rec, taint.FOREIGN)
    _audit_write(s, request, door, component_id, needed, out["id"])
    await s.commit()
    # gość, który utworzył rekord, nie dostaje jego identyfikatora
    return {"id": out["id"] if record_id else ""}


@public_router.post(_BASE + "/form", status_code=201)
async def form_create(
    token: str,
    page_id: str,
    component_id: str,
    body: FormIn,
    request: Request,
    params: str = "",
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    door = await _enter(request, s, token, page_id)
    return await _save(request, s, door, component_id, params, None, body.data)


@public_router.put(_BASE + "/form/{record_id}")
async def form_update(
    token: str,
    page_id: str,
    component_id: str,
    record_id: str,
    body: FormIn,
    request: Request,
    params: str = "",
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    door = await _enter(request, s, token, page_id)
    return await _save(request, s, door, component_id, params, record_id[:36], body.data)


@public_router.put(_BASE + "/cards/{record_id}")
async def card_move(
    token: str,
    page_id: str,
    component_id: str,
    record_id: str,
    body: MoveIn,
    request: Request,
    params: str = "",
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    door = await _enter(request, s, token, page_id)
    c, spec = await door.component(component_id, "kanban")
    if "move" not in door.shown.actions.get(c.id, set()):
        raise NotFound("komponent", component_id)
    _limit_write(request, door)
    given = await door.params(params)
    if not public.bound(c, given):
        raise NotFound("rekord", record_id)
    try:
        out = await apps.move(
            s, spec, component_id, given, record_id[:36], body.to, actor_id=door.actor
        )
    except ValidationFailed as exc:
        raise _safe_errors(exc, set()) from None
    except DomainError as exc:
        raise _safe_refusal(exc) from None
    _audit_write(s, request, door, component_id, "move", out["id"])
    await s.commit()
    return out


# ------------------------------------------------------------------------------------------------ most


async def _mark_bridge(request: Request, s: AsyncSession = Depends(db_session)) -> None:
    if not await settings.get_value(s, settings.BRIDGE_ENABLED):
        raise NotFound("strona", "-")
    request.state.via_bridge = True


bridge_router = APIRouter(prefix="/bridge", dependencies=[Depends(_mark_bridge)])
bridge_router.include_router(public_router)


# ------------------------------------------------------------------------------------------------ urządzenia (kiosk)


async def _mark_kiosk(request: Request) -> None:
    request.state.kiosk = True


class PairIn(BaseModel):
    code: str = Field(min_length=1, max_length=20)


#: własne trasy urządzeń: bez sesji, z tokenem w ciasteczku (ochrona CSRF jak dla sesji)
kiosk_router = APIRouter(prefix="/kiosk", tags=["kiosk"])


def _cookie(request: Request, response: Response, slug: str, token: str) -> None:
    response.set_cookie(
        devices.COOKIE,
        token,
        max_age=devices.COOKIE_AGE,
        httponly=True,
        samesite="strict",
        secure=request.app.state.container.settings.secure_cookies,
        path=f"/api/kiosk/{slug}",
    )


@kiosk_router.post("/pair")
async def pair(
    body: PairIn, request: Request, response: Response, s: AsyncSession = Depends(db_session)
) -> dict[str, str]:
    """Jednorazowy kod z XBPM za token urządzenia. Token trafia tylko do ciasteczka ``HttpOnly``."""
    if not _pair_ip.allow(_who(request)) or not _pair_all.allow("all"):
        raise _too_many()
    slug, token = await devices.pair(s, body.code, _who(request))
    await s.commit()
    _cookie(request, response, slug, token)
    return {"slug": slug}


@kiosk_router.get("/{slug}/manifest.webmanifest")
async def manifest(slug: str, request: Request, s: AsyncSession = Depends(db_session)) -> Response:
    """Manifest aplikacji jednej strony: nazwa i ikona, zakres tylko ``/kiosk/<slug>/``. Bez danych strony."""
    if not _ip_guard.allow(_who(request)):
        raise _too_many()
    kiosk, page = await devices.by_slug(s, slug)
    scope = f"/kiosk/{kiosk.slug}/"
    version = devices.icon_version(kiosk)
    if version:
        src = f"/api/kiosk/{kiosk.slug}/icon.png?v={version}"
        icons = [{"src": src, "sizes": "512x512", "type": "image/png", "purpose": "any"}]
    else:
        icons = [
            {"src": f"/icons/icon-{n}.png", "sizes": f"{n}x{n}", "type": "image/png"}
            for n in (192, 512)
        ]
    body = {
        "id": scope,
        "name": page.name,
        "short_name": page.name[:30],
        "start_url": scope,
        "scope": scope,
        "display": "fullscreen",
        "display_override": ["fullscreen", "standalone"],
        "orientation": "any",
        "background_color": "#ffffff",
        "theme_color": "#ffffff",
        "icons": icons,
    }
    return Response(json.dumps(body, ensure_ascii=False), media_type="application/manifest+json")


@kiosk_router.get("/{slug}/icon.png")
async def icon(slug: str, request: Request, s: AsyncSession = Depends(db_session)) -> Response:
    if not _ip_guard.allow(_who(request)):
        raise _too_many()
    kiosk, _ = await devices.by_slug(s, slug)
    if not kiosk.icon:
        raise NotFound("ikona", "-")
    return Response(
        kiosk.icon, media_type="image/png", headers={"Cache-Control": "public, max-age=86400"}
    )


@kiosk_router.get("/{slug}/session", status_code=204)
async def session(slug: str, request: Request, s: AsyncSession = Depends(db_session)) -> Response:
    """Odnawia ciasteczko urządzenia (przeglądarki kasują stare po 400 dniach). 401 = odwołane."""
    token = request.cookies.get(devices.COOKIE, "")
    await devices.authenticate(s, slug, token)
    response = Response(status_code=204)
    _cookie(request, response, slug[:32], token)
    return response


# te same trasy i te same granice co dla gości, pod ``/kiosk/<slug>``
for _route in public_router.routes:
    if isinstance(_route, APIRoute) and not _route.path.endswith("/frame"):
        kiosk_router.add_api_route(
            _route.path.removeprefix(public_router.prefix),
            _route.endpoint,
            methods=sorted(_route.methods or ()),
            status_code=_route.status_code,
            dependencies=[Depends(_mark_kiosk)],
        )


# ------------------------------------------------------------------------------------------------ podgląd właściciela


def preview_routes(dependency: Any) -> APIRouter:
    """Te same trasy odczytu co dla gości, na publikacji „na niby”. ``dependency`` sprawdza, kto pyta, i ustawia
    ``request.state.preview`` (id strony) oraz ``preview_actor``."""
    out = APIRouter()
    for route in public_router.routes:
        if not isinstance(route, APIRoute) or route.path.endswith("/frame"):
            continue
        if "GET" in (route.methods or ()):
            out.add_api_route(
                route.path.removeprefix(public_router.prefix),
                route.endpoint,
                methods=["GET"],
                dependencies=[Depends(dependency)],
            )
    return out
