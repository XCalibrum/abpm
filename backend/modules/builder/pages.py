# SPDX-License-Identifier: LicenseRef-ABPM
"""Zakres „pages”: narzędzia Budowniczego do stron (A23). Tworzenie i zmiana, bez usuwania i bez udostępniania."""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.errors import DomainError
from modules import identity, mcp_gateway, pages
from modules.builder.helpers import actor_for, audit_write, ensure_quota, explain, link_for, parse
from modules.builder.page_edit import EDIT_TOOL, apply_changes

MAX_LIMIT = 50
PAGE_TOOLS = (
    "builder_list_pages",
    "builder_get_page",
    "builder_create_page",
    "builder_update_page",
    EDIT_TOOL,
    "builder_publish_page",
    "builder_set_page_style",
)
PERMISSION = identity.Permission.OBJECT_MANAGE
_ID = {"type": "object", "properties": {"id": {"type": "string"}}, "required": ["id"]}
_SPEC = {"type": "object", "description": "pełna definicja strony, zob. builder_get_schema(page)"}


def _id(args: dict[str, Any]) -> str:
    value = args.get("id")
    if not isinstance(value, str) or not value:
        raise DomainError("builder.bad_args", "Podaj id strony (tekst).")
    return value


#: to, co widzi anonimowy gość, zmienia wyłącznie człowiek
PUBLIC_PAGE = (
    "Ta strona ma włączony link publiczny albo pokazują ją tablety. Nową wersję, i nazwę zmienia tu "
    "tylko człowiek w edytorze strony. Szkic możesz dalej przygotowywać."
)


async def _keep_private(s: AsyncSession, page_id: str) -> None:
    if await pages.is_public(s, page_id):
        raise DomainError("builder.public_page", PUBLIC_PAGE)


def page_tools(
    sessionmaker: async_sessionmaker[AsyncSession],
) -> dict[str, mcp_gateway.BuiltinTool]:
    async def list_pages(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        try:
            limit = max(1, min(int(args.get("limit", 20)), MAX_LIMIT))
            offset = max(0, int(args.get("offset", 0)))
        except (TypeError, ValueError):
            raise DomainError("builder.bad_args", "limit i offset muszą być liczbami.") from None
        async with sessionmaker() as s:
            await actor_for(s, grant, PERMISSION)
            rows, total = await pages.search(s, str(args.get("q", "")), limit, offset)
            items = [pages.summary(r) for r in rows]
        return {
            "items": items,
            "total": total,
            "offset": offset,
            "has_more": offset + len(items) < total,
        }

    async def get_page(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        page_id = _id(args)
        async with sessionmaker() as s:
            await actor_for(s, grant, PERMISSION)
            out = pages.to_dict(await pages.get(s, page_id))
            pub = await pages.find_publication(s, page_id)
            # tylko informacja: link publiczny włącza, zmienia i wyłącza wyłącznie człowiek
            out["public_link"] = {"enabled": bool(pub and pub.enabled)}
            # tablety dodaje, łączy i odwołuje wyłącznie człowiek („Urządzenia” w usłudze „Strona”)
            out["devices"] = await pages.device_names(s, page_id)
            return out

    async def save(grant: mcp_gateway.Grant, args: dict[str, Any], page_id: str | None) -> Any:
        spec = parse(pages.PageSpec, args.get("spec"), "strona")
        async with sessionmaker() as s:
            actor = await actor_for(s, grant, PERMISSION)
            await ensure_quota(s, grant)
            if page_id:
                now = await pages.get(s, page_id)
                if spec.name != now.name:
                    await _keep_private(s, page_id)
            try:
                page = (
                    await pages.update(s, actor, page_id, spec)
                    if page_id
                    else await pages.create(s, actor, spec)
                )
            except DomainError as exc:
                await s.rollback()
                raise explain(exc) from None
            audit_write(
                s, grant, f"builder.page.{'update' if page_id else 'create'}", "page", page.id
            )
            await s.commit()
            return {
                "id": page.id,
                "link": link_for("page", page.id),
                "name": page.name,
                "published_version": page.published_version,
                "has_unpublished_changes": pages.to_dict(page)["has_unpublished_changes"],
                "components": [c["id"] for c in page.components],
                "layout": [
                    {k: c.get(k) for k in ("id", "type", "title", "column")}
                    for c in page.components
                ],
            }

    async def create_page(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        return await save(grant, args, None)

    async def update_page(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        return await save(grant, args, _id(args))

    async def edit_page(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        page_id = _id(args)
        async with sessionmaker() as s:
            await actor_for(s, grant, PERMISSION)
            spec = pages.to_spec(await pages.get(s, page_id), draft=True).model_dump()
        return await save(grant, {"spec": apply_changes(spec, args)}, page_id)

    async def publish_page(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        page_id = _id(args)
        async with sessionmaker() as s:
            actor = await actor_for(s, grant, PERMISSION)
            await ensure_quota(s, grant)
            await _keep_private(s, page_id)
            try:
                page = await pages.publish(s, actor, page_id, str(args.get("note", "")))
            except DomainError as exc:
                await s.rollback()
                raise explain(exc) from None
            audit_write(s, grant, "builder.page.publish", "page", page.id)
            await s.commit()
            return {
                "id": page.id,
                "link": link_for("page", page.id),
                "published_version": page.published_version,
            }

    async def set_page_style(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        page_id = _id(args)
        css = args.get("css")
        if css is not None and not isinstance(css, str):
            raise DomainError("builder.bad_args", "css to tekst.")
        async with sessionmaker() as s:
            await actor_for(s, grant, PERMISSION)
            spec = pages.to_spec(await pages.get(s, page_id), draft=True).model_dump()
        others = [c for c in spec["components"] if c["type"] != "style"]
        old = next((c for c in spec["components"] if c["type"] == "style"), None)
        # pominięte pole zostaje jak było
        try:
            cleaned = pages.clean_css((old or {}).get("css", "") if css is None else css)
        except ValueError as exc:
            raise DomainError("builder.bad_args", str(exc)) from None
        system_off = args.get("system_off", (old or {}).get("system_off", False)) is True
        look = args.get("look", (old or {}).get("look", "")) if system_off else ""
        if cleaned.css or system_off:
            used = {c["id"] for c in others}
            free = next(f"style_{n}" for n in range(1, 100) if f"style_{n}" not in used)
            others.append(
                {
                    **(old or {"id": free, "type": "style"}),
                    "css": cleaned.css,
                    "system_off": system_off,
                    "look": look,
                }
            )
        out = await save(grant, {"spec": {**spec, "components": others}}, page_id)
        return {**out, "css": cleaned.css, "dropped": cleaned.dropped}

    page = {
        "type": "object",
        "properties": {
            "q": {"type": "string", "description": "fragment nazwy"},
            "limit": {"type": "integer", "minimum": 1, "maximum": MAX_LIMIT},
            "offset": {"type": "integer", "minimum": 0},
        },
    }
    return {
        t.name: t
        for t in (
            mcp_gateway.BuiltinTool(
                name="builder_list_pages",
                description="Lista stron z liczbą komponentów.",
                input_schema=page,
                handler=list_pages,
                read_only=True,
            ),
            mcp_gateway.BuiltinTool(
                name="builder_get_page",
                description="Strona z komponentami (pełna definicja), informacją, czy ma włączony link publiczny, i listą tabletów (kiosk), które ją pokazują. Tablety dodaje, łączy i odwołuje tylko człowiek. Link publiczny, paczkę strony na własny serwer (ZIP) i tablety człowiek prowadzi w Usługach wyzwalających (usługa „Strona”).",
                input_schema=_ID,
                handler=get_page,
                read_only=True,
            ),
            mcp_gateway.BuiltinTool(
                name="builder_create_page",
                description=(
                    "Tworzy stronę jako SZKIC z pełnej definicji (nazwa, komponenty: table, kpi, chart, record, filter, "
                    "markdown, image, clock, timeline, chat, form, button, gallery, calendar, kanban, style (wygląd, zob. builder_set_page_style), klocki wizytówki navbar, hero, cards, faq, footer). Przycisk (button) otwiera stronę, adres http(s) albo "
                    "uruchamia proces, tabela, oś czasu, karta rekordu i wartości mogą otwierać inną stronę (open_page_id)."
                    " Wywołaj najpierw builder_get_schema(page). Udostępnia człowiek w UI."
                ),
                input_schema={
                    "type": "object",
                    "properties": {"spec": _SPEC},
                    "required": ["spec"],
                },
                handler=create_page,
            ),
            mcp_gateway.BuiltinTool(
                name="builder_publish_page",
                description=(
                    "Publikuje szkic strony, aby widzieli ją oglądający. Po utworzeniu strony zapytaj "
                    "użytkownika, czy opublikować, chyba że kazał to zrobić."
                ),
                input_schema={
                    "type": "object",
                    "properties": {"id": {"type": "string"}, "note": {"type": "string"}},
                    "required": ["id"],
                },
                handler=publish_page,
            ),
            mcp_gateway.BuiltinTool(
                name="builder_set_page_style",
                description=(
                    "Ustawia wygląd strony (element „Style”, niewidoczny na gotowej stronie) w SZKICU: css to CAŁY "
                    "arkusz (pusty usuwa własne style, pominięty zostawia). "
                    "Styl graficzny (kreski, wykresy, karty, bez zmiany kolorów wykresów) bierze się z ustawienia "
                    "ui.page_style dla wszystkich stron. Ustawienie ui.page_photo (przełącznik „Fotorealistyczne” w Ustawieniach) dodaje do stylu zdjęcie na górze strony, więc nie rób na to osobnego elementu. system_off=true wyłącza go na tej stronie, wtedy look wybiera "
                    "własny: plain (zwykły), aurora (zorza pod matowym szkłem, płynne linie), sketch (ołówek na kartce z notesu), "
                    "neon (świecące diody na ciemnym tle), gazette (papier, ryciny i szeryfy), blocks (miękka plastelina). "
                    "Selektory działają tylko w kontenerze strony: body, .xp-menu, .xp-menu-link, .xp-section, "
                    '.xp-section-title, .xp-block[data-type="kpi"], .xp-card, .xp-card header, .xp-card h2, '
                    ".xp-button, .xp-kpi-value, .xp-table, .xp-tile, .xp-kanban-column, .xp-slot, .xp-form, wizytówka: "
                    ".xp-nav, .xp-hero, .xp-hero-title, .xp-eyebrow, .xp-feature, .xp-faq, .xp-footer, .xp-bg-soft, "
                    ".xp-bg-accent, .xp-bg-dark, .xp-bg-gradient. Kolory "
                    "motywu rgb(var(--surface)), rgb(var(--text)), rgb(var(--accent)), wariant ciemny regułą od .dark. "
                    "@import, url(), position fixed i sticky są usuwane (liczba w polu dropped)."
                ),
                input_schema={
                    "type": "object",
                    "properties": {
                        "id": {"type": "string"},
                        "css": {"type": "string"},
                        "system_off": {"type": "boolean"},
                        "look": {
                            "type": "string",
                            "enum": ["", "plain", "aurora", "sketch", "neon", "gazette", "blocks"],
                        },
                    },
                    "required": ["id"],
                },
                handler=set_page_style,
            ),
            mcp_gateway.BuiltinTool(
                name=EDIT_TOOL,
                description=(
                    "Zmienia części SZKICU strony, najlepszy sposób budowania krok po kroku. components: element o nowym "
                    "id dopisuje (wymagane type), o istniejącym id zmienia tylko podane pola. after (id poprzedniego "
                    "elementu, pusty = początek) albo before ustawiają miejsce. remove: lista id do usunięcia. name, "
                    "description zmieniają stronę. Sekcja (type section, layout_columns 1 do 4) "
                    "dzieli następne elementy na kolumny, element stoi w kolumnie column (od 0). Pola elementów: "
                    "builder_get_schema(page). Wynik: aktualna lista elementów (layout)."
                ),
                input_schema={
                    "type": "object",
                    "properties": {
                        "id": {"type": "string"},
                        "components": {"type": "array", "items": {"type": "object"}},
                        "remove": {"type": "array", "items": {"type": "string"}},
                        "name": {"type": "string"},
                        "description": {"type": "string"},
                    },
                    "required": ["id"],
                },
                handler=edit_page,
            ),
            mcp_gateway.BuiltinTool(
                name="builder_update_page",
                description="Zapisuje SZKIC strony po id (pełna definicja). Oglądający widzą wersję opublikowaną.",
                input_schema={
                    "type": "object",
                    "properties": {"id": {"type": "string"}, "spec": _SPEC},
                    "required": ["id", "spec"],
                },
                handler=update_page,
            ),
        )
    }
