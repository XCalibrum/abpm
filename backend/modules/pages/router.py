# SPDX-License-Identifier: LicenseRef-ABPM
"""API stron. Edycja: ``object.manage``. Oglądanie i dane komponentów: autor, ``object.manage`` albo udostępnienie."""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import Issue, ValidationFailed
from app.core.listing import id_set
from app.core.revision import guarded
from app.deps import db_session, get_container, page_params
from modules import settings
from modules.identity import FolderMeta, Permission, Principal, audited_route, move_to_folder
from modules.identity.deps import current_user, require
from modules.pages import (
    actions,
    apps,
    data,
    devices,
    page_chat,
    portable,
    publication,
    record_form,
    service,
    style,
    style_ai,
)
from modules.pages.models import Page
from modules.pages.public_api import bridge_router, kiosk_router, public_router
from modules.pages.spec import PageSpec

router = APIRouter(prefix="/pages", tags=["pages"], route_class=audited_route(Page))
manage = require(Permission.OBJECT_MANAGE)
__all__ = ["bridge_router", "kiosk_router", "public_router", "router"]


class SharesIn(BaseModel):
    users: list[str] = Field(default_factory=list, max_length=200)
    roles: list[str] = Field(default_factory=list, max_length=20)


@router.get("")
async def list_pages(
    q: str = "",
    ids: str = "",
    exclude: str = "",
    limit: int = 50,
    offset: int = 0,
    me: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Strony widoczne dla zalogowanego: wszystkie dla ``object.manage``, inaczej udostępnione albo własne."""
    limit, offset = page_params(limit, offset, 100)
    rows, total = await service.list_visible(
        s, me, q[:100], limit, offset, ids=id_set(ids) if ids else None, exclude=id_set(exclude)
    )
    return {"items": [service.summary(r) for r in rows], "total": total}


@router.get("/share-targets")
async def share_targets(
    _: Principal = Depends(manage), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    """Komu można udostępnić stronę: aktywni użytkownicy i role (bez uprawnienia ``user.manage``)."""
    return await service.share_targets(s)


@router.post("/import", status_code=201)
async def import_page(
    body: dict[str, Any], p: Principal = Depends(manage), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    """Nowa strona z pliku ``abpm.page/1``; obiekty są wskazane kluczem i muszą już istnieć."""
    page = await portable.import_page(s, p, body)
    await s.commit()
    return service.to_dict(page)


@router.post("", status_code=201)
async def create_page(
    body: PageSpec, p: Principal = Depends(manage), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    page = await service.create(s, p, body)
    await s.commit()
    return service.to_dict(page)


class StylePreviewIn(BaseModel):
    css: str = Field(default="", max_length=style.MAX_CSS)
    parent_id: str | None = Field(default=None, max_length=36)
    inherit: bool = True
    page_id: str = Field(default="", max_length=36)


@router.post("/style/preview")
async def style_preview(
    body: StylePreviewIn, _: Principal = Depends(manage), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    """Podgląd w edytorze: CSS (z dziedziczonym) oczyszczony i zawężony do kontenera ``preview``."""
    own = style.clean(body.css)
    above = ""
    if body.inherit and body.parent_id:
        above = await service.inherited_css(s, body.parent_id, body.page_id)
    css = service.scoped_css("\n".join(x for x in (above, own.css) if x), "preview")
    return {"css": css, "dropped": own.dropped}


@router.post("/style/generate")
async def style_generate(
    body: style_ai.GenerateIn, request: Request, me: Principal = Depends(manage)
) -> dict[str, Any]:
    """Agent od stylów (Ustawienia, Modele AI) zwraca cały CSS strony po zmianie. Nic nie zapisuje."""
    return await style_ai.generate(get_container(request).runs, me.user_id, body)


@router.get("/{page_id}/style")
async def page_style(
    page_id: str, me: Principal = Depends(current_user), s: AsyncSession = Depends(db_session)
) -> dict[str, str]:
    """Style opublikowanej strony (z dziedziczonymi), zawężone do jej kontenera."""
    return {"css": await service.page_css(s, await service.view_for(s, me, page_id))}


@router.get("/{page_id}/export")
async def export_page(
    page_id: str, _: Principal = Depends(manage), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    return await portable.export_page(s, await service.get(s, page_id))


@router.get("/{page_id}")
async def get_page(
    page_id: str,
    draft: bool = False,
    me: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    page = await service.view_for(s, me, page_id)
    can_edit = me.can(Permission.OBJECT_MANAGE)
    # szkic dostaje tylko edytor (``draft=true``), pozostali widzą wersję opublikowaną
    body = service.to_dict(page) if draft and can_edit else service.to_view(page)
    return {**body, "can_edit": can_edit}


@router.get("/{page_id}/nav")
async def page_nav(
    page_id: str, me: Principal = Depends(current_user), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    """Ścieżka powrotu, menu podstron i strony otwierane przez komponenty (tylko widoczne dla oglądającego)."""
    return await service.navigation(s, me, await service.view_for(s, me, page_id))


@router.patch("/{page_id}/meta")
async def page_meta(
    page_id: str,
    body: FolderMeta,
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Folder strony (przeciągnięcie kafelka)."""
    item = await service.get(s, page_id)
    await move_to_folder(s, p, item, body)
    await s.commit()
    return service.to_dict(item)


@router.put("/{page_id}")
async def update_page(
    page_id: str,
    body: PageSpec,
    base: str | None = Query(default=None, max_length=32),
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    async with guarded(
        s,
        Page,
        page_id,
        base,
        service.content,
        kind="pages",
        what="strona",
        subject="Strona zmieniła się",
    ):
        page = await service.update(s, p, page_id, body)
    await s.commit()
    return service.to_dict(page)


@router.delete("/{page_id}", status_code=204)
async def delete_page(
    page_id: str, p: Principal = Depends(manage), s: AsyncSession = Depends(db_session)
) -> None:
    await service.delete(s, p, page_id)
    await s.commit()


def _params(raw: str) -> dict[str, str]:
    """Wartości filtrów strony jako JSON ``{"nazwa": "wartość"}``."""
    if not raw:
        return {}
    try:
        value = json.loads(raw)
        if not isinstance(value, dict) or len(value) > 20:
            raise ValueError
        return {str(k)[:40]: str(v)[:200] for k, v in value.items()}
    except ValueError:
        raise ValidationFailed(
            "Popraw filtry strony.",
            [Issue("pages.bad_params", "Filtry mają niepoprawny format.", "params")],
        ) from None


@router.get("/{page_id}/components/{component_id}/data")
async def component_data(
    page_id: str,
    component_id: str,
    request: Request,
    params: str = "",
    offset: int = 0,
    draft: bool = False,
    window_from: str = "",
    window_to: str = "",
    column: str | None = Query(default=None, max_length=80),
    me: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Dane jednego komponentu (agregacje po stronie serwera). Dostęp jak do samej strony. Oś czasu przyjmuje
    okno widoku ``window_from`` i ``window_to`` (ISO)."""
    page = await service.view_for(s, me, page_id)
    use_draft = draft and me.can(Permission.OBJECT_MANAGE)
    return await data.component_data(
        s,
        service.to_spec(page, draft=use_draft),
        component_id,
        _params(params),
        max(0, offset),
        (_moment(window_from, "window_from"), _moment(window_to, "window_to")),
        column,
    )


def _moment(raw: str, path: str) -> datetime | None:
    if not raw:
        return None
    value = data.moment(raw[:40])
    if value is None:
        raise ValidationFailed(
            "Popraw zakres osi czasu.",
            [Issue("pages.bad_window", "Data ma niepoprawny format.", path)],
        )
    return value


@router.get("/{page_id}/components/{component_id}/records/{record_id}")
async def component_record(
    page_id: str,
    component_id: str,
    record_id: str,
    params: str = "",
    draft: bool = False,
    me: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Pełny rekord z osi czasu do podglądu tylko do odczytu. Dostęp jak do strony, rekord musi spełniać filtr
    komponentu. Odczyt trafia do audytu."""
    page = await service.view_for(s, me, page_id)
    use_draft = draft and me.can(Permission.OBJECT_MANAGE)
    out = await data.record_detail(
        s,
        service.to_spec(page, draft=use_draft),
        component_id,
        record_id,
        _params(params),
        actor_id=me.user_id,
    )
    await s.commit()
    return out


async def _viewed(
    s: AsyncSession, me: Principal, page_id: str, draft: bool
) -> tuple[Page, PageSpec]:
    """Strona widoczna dla oglądającego i jej definicja (szkic tylko dla edytora z ``draft=true``)."""
    page = await service.view_for(s, me, page_id)
    use_draft = draft and me.can(Permission.OBJECT_MANAGE)
    return page, service.to_spec(page, draft=use_draft)


# ---------------------------------------------------------------- komponent „Chat z agentem”


class ChatMessageIn(BaseModel):
    text: str = Field(min_length=1, max_length=20_000)


@router.get("/{page_id}/components/{component_id}/chat")
async def chat_overview(
    page_id: str,
    component_id: str,
    draft: bool = False,
    me: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Agent komponentu i wcześniejsze rozmowy oglądającego z nim na tej stronie."""
    page, spec = await _viewed(s, me, page_id, draft)
    return await page_chat.overview(s, me, page.id, spec, component_id)


@router.post("/{page_id}/components/{component_id}/chat", status_code=201)
async def chat_start(
    page_id: str,
    component_id: str,
    draft: bool = False,
    me: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Nowa rozmowa z agentem komponentu. Dostęp jak do strony, bez prawa uruchamiania agentów."""
    page, spec = await _viewed(s, me, page_id, draft)
    out = await page_chat.start(s, me, page.id, spec, component_id)
    await s.commit()
    return out


@router.get("/{page_id}/components/{component_id}/chat/{conv_id}")
async def chat_open(
    page_id: str,
    component_id: str,
    conv_id: str,
    draft: bool = False,
    me: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    page, spec = await _viewed(s, me, page_id, draft)
    return await page_chat.open_conversation(s, me, page.id, spec, component_id, conv_id)


@router.post("/{page_id}/components/{component_id}/chat/{conv_id}/messages", status_code=201)
async def chat_send(
    page_id: str,
    component_id: str,
    conv_id: str,
    body: ChatMessageIn,
    request: Request,
    draft: bool = False,
    me: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Wiadomość do agenta komponentu w rozmowie oglądającego (odpowiedź na żywo: ``/api/runs/{id}/stream``)."""
    page, spec = await _viewed(s, me, page_id, draft)
    runs = get_container(request).runs
    return await page_chat.send(s, runs, me, page.id, spec, component_id, conv_id, body.text)


@router.post("/{page_id}/components/{component_id}/chat/{conv_id}/stop", status_code=202)
async def chat_stop(
    page_id: str,
    component_id: str,
    conv_id: str,
    request: Request,
    draft: bool = False,
    me: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
) -> dict[str, str]:
    page, spec = await _viewed(s, me, page_id, draft)
    runs = get_container(request).runs
    await page_chat.stop(s, runs, me, page.id, spec, component_id, conv_id)
    return {"status": "cancelling"}


# ---------------------------------------------------------------- komponent „Formularz”


class FormIn(BaseModel):
    data: dict[str, Any] = Field(default_factory=dict)


@router.get("/{page_id}/components/{component_id}/form")
async def form_view(
    page_id: str,
    component_id: str,
    params: str = "",
    record_id: str = "",
    draft: bool = False,
    me: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Pola formularza w układzie i, przy edycji, wartości rekordu (odczyt w audycie)."""
    _, spec = await _viewed(s, me, page_id, draft)
    out = await record_form.view(
        s, spec, component_id, _params(params), record_id[:36], actor_id=me.user_id
    )
    await s.commit()
    return out


@router.get("/{page_id}/components/{component_id}/form/records")
async def form_records(
    page_id: str,
    component_id: str,
    params: str = "",
    q: str = "",
    limit: int = 20,
    offset: int = 0,
    draft: bool = False,
    me: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Rekordy do wyboru w oknie z szukaniem i stronami (tylko spełniające filtr komponentu)."""
    _, spec = await _viewed(s, me, page_id, draft)
    limit, offset = page_params(limit, offset, 100)
    return await record_form.pick(s, spec, component_id, _params(params), q[:100], limit, offset)


@router.get("/{page_id}/components/{component_id}/form/refs/{field_key}")
async def form_refs(
    page_id: str,
    component_id: str,
    field_key: str,
    params: str = "",
    record_id: str = "",
    q: str = "",
    ids: str = "",
    limit: int = 20,
    offset: int = 0,
    draft: bool = False,
    me: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Rekordy do pola „Odwołanie”: okno z szukaniem i stronami."""
    _, spec = await _viewed(s, me, page_id, draft)
    limit, offset = page_params(limit, offset, 100)
    return await record_form.ref_search(
        s,
        spec,
        component_id,
        _params(params),
        field_key,
        record_id=record_id[:36],
        q=q[:100],
        ids=[i for i in ids.split(",") if i],
        limit=limit,
        offset=offset,
    )


@router.post("/{page_id}/components/{component_id}/form", status_code=201)
async def form_create(
    page_id: str,
    component_id: str,
    body: FormIn,
    params: str = "",
    draft: bool = False,
    me: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Nowy rekord z formularza strony. Dostęp jak do strony, walidacja i audyt jak w module obiektów."""
    _, spec = await _viewed(s, me, page_id, draft)
    out = await record_form.save(
        s, spec, component_id, _params(params), None, body.data, actor_id=me.user_id
    )
    await s.commit()
    return out


@router.put("/{page_id}/components/{component_id}/form/{record_id}")
async def form_update(
    page_id: str,
    component_id: str,
    record_id: str,
    body: FormIn,
    params: str = "",
    draft: bool = False,
    me: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Zmiana rekordu z formularza strony: rekord musi spełniać filtr komponentu."""
    _, spec = await _viewed(s, me, page_id, draft)
    out = await record_form.save(
        s, spec, component_id, _params(params), record_id, body.data, actor_id=me.user_id
    )
    await s.commit()
    return out


# ---------------------------------------------------------------- kanban i galeria


class MoveIn(BaseModel):
    to: str = Field(min_length=1, max_length=80)


@router.put("/{page_id}/components/{component_id}/cards/{record_id}")
async def card_move(
    page_id: str,
    component_id: str,
    record_id: str,
    body: MoveIn,
    params: str = "",
    draft: bool = False,
    me: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Przeniesienie karty kanbana: zapis statusu rekordu z walidacją i audytem jak w module obiektów."""
    _, spec = await _viewed(s, me, page_id, draft)
    out = await apps.move(
        s, spec, component_id, _params(params), record_id[:36], body.to, actor_id=me.user_id
    )
    await s.commit()
    return out


@router.get("/{page_id}/components/{component_id}/media/{record_id}")
async def card_media(
    page_id: str,
    component_id: str,
    record_id: str,
    request: Request,
    params: str = "",
    draft: bool = False,
    me: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
) -> Response:
    """Zdjęcie albo film kafelka galerii. Dostęp daje strona: rekord musi spełniać filtr komponentu, a plik być
    w polu wskazanym w komponencie. Obsługuje zakresy (przewijanie filmu)."""
    _, spec = await _viewed(s, me, page_id, draft)
    file, content = await apps.media(s, spec, component_id, _params(params), record_id[:36])
    headers = {
        "X-Content-Type-Options": "nosniff",
        "Content-Security-Policy": "sandbox; default-src 'none'; img-src 'self'; media-src 'self'",
        "Cache-Control": "private, max-age=3600",
        "Accept-Ranges": "bytes",
    }
    part = apps.byte_range(request.headers.get("range", ""), len(content))
    if part is None:
        return Response(content, media_type=file.content_type, headers=headers)
    start, end = part
    headers["Content-Range"] = f"bytes {start}-{end}/{len(content)}"
    return Response(
        content[start : end + 1], status_code=206, media_type=file.content_type, headers=headers
    )


# ---------------------------------------------------------------- przycisk „Uruchom proces”


class ProcessStartIn(BaseModel):
    values: dict[str, Any] = Field(default_factory=dict)


@router.get("/{page_id}/components/{component_id}/process")
async def process_form(
    page_id: str,
    component_id: str,
    params: str = "",
    me: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Czego proces z przycisku potrzebuje od oglądającego. Zawsze z opublikowanej wersji strony."""
    _, spec = await _viewed(s, me, page_id, False)
    return await actions.describe(s, spec, component_id, _params(params))


@router.post("/{page_id}/components/{component_id}/process", status_code=201)
async def process_start(
    page_id: str,
    component_id: str,
    body: ProcessStartIn,
    request: Request,
    params: str = "",
    me: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Uruchomienie procesu przyciskiem strony. Dostęp jak do strony, proces tylko z opublikowanej wersji, audyt."""
    page, spec = await _viewed(s, me, page_id, False)
    engine = get_container(request).engine
    return await actions.start(
        s, engine, me, page, spec, component_id, _params(params), body.values
    )


@router.get("/{page_id}/shares")
async def get_shares(
    page_id: str, _: Principal = Depends(manage), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    await service.get(s, page_id)
    return await service.shares_of(s, page_id)


@router.put("/{page_id}/shares")
async def put_shares(
    page_id: str,
    body: SharesIn,
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    out = await service.set_shares(s, p, page_id, body.users, body.roles)
    await s.commit()
    return out


async def _publication_view(s: AsyncSession, page_id: str, fallback: str) -> dict[str, Any]:
    bridge = bool(await settings.get_value(s, settings.BRIDGE_ENABLED))
    url = str(await settings.get_value(s, settings.BRIDGE_URL) or "")
    return {
        **await publication.preview(s, page_id),
        "bridge": bridge,
        "bridge_url": (url or fallback) if bridge else "",
    }


@router.get("/{page_id}/public")
async def get_publication(
    request: Request,
    page_id: str,
    _: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Link publiczny strony i to, co widzi (albo mógłby zobaczyć) gość."""
    return await _publication_view(s, page_id, get_container(request).settings.bridge_public_url)


@router.put("/{page_id}/public")
async def put_publication(
    request: Request,
    page_id: str,
    body: publication.PublicationIn,
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    await publication.save(s, p, page_id, body)
    await s.commit()
    return await _publication_view(s, page_id, get_container(request).settings.bridge_public_url)


@router.post("/{page_id}/public/rotate")
async def rotate_publication(
    request: Request,
    page_id: str,
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    await publication.rotate(s, p, page_id)
    await s.commit()
    return await _publication_view(s, page_id, get_container(request).settings.bridge_public_url)


@router.get("/{page_id}/devices")
async def list_devices(
    page_id: str,
    q: str = "",
    limit: int = 24,
    offset: int = 0,
    _: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Urządzenia (tablety) tej strony i dane jej aplikacji."""
    limit, offset = page_params(limit, offset, 100)
    out = await devices.overview(s, page_id, q[:80], limit, offset)
    await s.commit()
    return out


@router.post("/{page_id}/devices", status_code=201)
async def add_device(
    page_id: str,
    body: devices.DeviceIn,
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Nowe urządzenie i jednorazowy kod (pokazywany tylko w tej odpowiedzi)."""
    out = await devices.add(s, p, page_id, body)
    await s.commit()
    return out


@router.get("/{page_id}/devices/{device_id}")
async def get_device(
    page_id: str,
    device_id: str,
    _: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    out = await devices.get(s, page_id, device_id)
    await s.commit()
    return out


@router.put("/{page_id}/devices/{device_id}")
async def change_device(
    page_id: str,
    device_id: str,
    body: devices.DeviceIn,
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    out = await devices.change(s, p, page_id, device_id, body)
    await s.commit()
    return out


@router.post("/{page_id}/devices/{device_id}/code")
async def device_code(
    page_id: str,
    device_id: str,
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    out = await devices.new_code(s, p, page_id, device_id)
    await s.commit()
    return out


@router.delete("/{page_id}/devices/{device_id}", status_code=204)
async def revoke_device(
    page_id: str,
    device_id: str,
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> None:
    """Odwołanie: token przestaje działać od następnego żądania."""
    await devices.revoke(s, p, page_id, device_id)
    await s.commit()


@router.put("/{page_id}/app-icon")
async def put_app_icon(
    page_id: str,
    body: devices.IconIn,
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, str]:
    version = await devices.set_icon(s, p, page_id, body.png)
    await s.commit()
    return {"icon": version}


@router.delete("/{page_id}/app-icon")
async def delete_app_icon(
    page_id: str, p: Principal = Depends(manage), s: AsyncSession = Depends(db_session)
) -> dict[str, str]:
    version = await devices.set_icon(s, p, page_id, None)
    await s.commit()
    return {"icon": version}


class PublishIn(BaseModel):
    note: str = Field(default="", max_length=500)


@router.post("/{page_id}/publish")
async def publish_page(
    page_id: str,
    body: PublishIn,
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    page = await service.publish(s, p, page_id, body.note)
    await s.commit()
    return service.to_dict(page)


@router.post("/{page_id}/versions/{version}/restore")
async def restore_page_version(
    page_id: str,
    version: int,
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    page = await service.restore(s, p, page_id, version)
    await s.commit()
    return service.to_dict(page)


@router.post("/{page_id}/discard-draft")
async def discard_page_draft(
    page_id: str, p: Principal = Depends(manage), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    page = await service.discard_draft(s, p, page_id)
    await s.commit()
    return service.to_dict(page)


@router.get("/{page_id}/versions")
async def list_versions(
    page_id: str, _: Principal = Depends(manage), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    page = await service.get(s, page_id)
    rows = await service.versions(s, page_id)
    return {
        "published_version": page.published_version,
        "items": [
            {"version": v.version, "note": v.note, "created_at": v.created_at.isoformat()}
            for v in rows
        ],
    }
