# SPDX-License-Identifier: LicenseRef-ABPM
"""Publikacja strony dla gości: zgoda właściciela (co widać i co można zrobić), link i osadzanie w ramce.

Włącza i zmienia ją wyłącznie człowiek z ``object.manage`` przez usługę wyzwalającą „Strona” (A19). Narzędzia agentów
jej nie mają.
"""

from __future__ import annotations

import hashlib
import hmac
import re
import secrets
from typing import Any

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import crypto
from app.core.errors import Conflict, Issue, NotFound, ValidationFailed
from modules import audit
from modules.identity import Principal
from modules.pages import public, service
from modules.pages.models import Page, PageDevice, PagePublication
from modules.pages.spec import PAGE_PREFIX, Component

#: najwięcej stron w jednej publikacji i najwięcej stron, które mogą ją osadzić
MAX_PAGES = 30
MAX_ORIGINS = 20
#: ``schemat://host[:port]``, bez ścieżki, gwiazdek i spacji: trafia wprost do nagłówka CSP
_ORIGIN = re.compile(r"https?://[a-z0-9]([a-z0-9.-]{0,250})(:\d{1,5})?")


class GrantIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    #: skrót postaci komponentu, którą człowiek widział, zatwierdzając
    fp: str = Field(max_length=64)
    actions: list[str] = Field(default_factory=list, max_length=4)
    #: treść wpisana na stronie, którą właściciel schował (dane chowa się brakiem zgody)
    hidden: bool = False


class PublicationIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enabled: bool = False
    login_required: bool = False
    guest_required: bool = False
    external: bool = False
    origins: list[str] = Field(default_factory=list, max_length=200)
    #: ``{id strony: {id komponentu: zgoda}}``: tylko te strony i komponenty zobaczy gość
    pages: dict[str, dict[str, GrantIn]] = Field(default_factory=dict)


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _seal(token: str, page_id: str) -> str:
    return str(crypto.seal(token, f"page:{page_id}")[crypto.SEALED])


def stored_token(pub: PagePublication) -> str:
    return str(crypto.unseal({crypto.SEALED: pub.token_sealed}, f"page:{pub.page_id}"))


def path_of(pub: PagePublication) -> str | None:
    """Adres linku. ``None``, gdy brak klucza do odczytu: listy mają się wczytać mimo to."""
    try:
        return f"/public/page/{stored_token(pub)}"
    except ValueError:
        return None


def _new_token(pub: PagePublication) -> None:
    token = secrets.token_urlsafe(32)
    pub.token_hash, pub.token_sealed = token_hash(token), _seal(token, pub.page_id)


def origins_of(raw: list[str]) -> list[str]:
    out: list[str] = []
    for item in raw:
        origin = item.strip().rstrip("/").lower()
        if not origin:
            continue
        if not _ORIGIN.fullmatch(origin):
            raise ValidationFailed(
                "Popraw adresy stron, które mogą osadzać ramkę.",
                [
                    Issue(
                        "pages.origin",
                        f"„{origin}” nie jest adresem strony. Wpisz np. https://firma.pl, bez ścieżki.",
                        "origins",
                    )
                ],
            )
        if origin not in out:
            out.append(origin)
    if len(out) > MAX_ORIGINS:
        raise ValidationFailed(
            "Za dużo adresów.",
            [Issue("pages.origin", f"Najwyżej {MAX_ORIGINS} stron z ramką.", "origins")],
        )
    return out


async def find(s: AsyncSession, page_id: str) -> PagePublication | None:
    return await s.get(PagePublication, page_id)


async def by_token(s: AsyncSession, token: str) -> PagePublication:
    """Włączona publikacja o tym tokenie. Wyłączona i nieistniejąca wyglądają tak samo."""
    wanted = token_hash(token)
    pub = await s.scalar(select(PagePublication).where(PagePublication.token_hash == wanted))
    if pub is None or not hmac.compare_digest(pub.token_hash, wanted) or not pub.enabled:
        raise NotFound("strona", "-")
    return pub


def published(page: Page) -> list[Component]:
    return list(service.to_spec(page).components)


async def is_public(s: AsyncSession, page_id: str) -> bool:
    """Czy zmiana tej strony może trafić do gości: jest w włączonej publikacji (albo na tabletach) lub jest nadrzędną
    takiej strony (podstrona dziedziczy jej styl)."""
    tablets = select(PageDevice.page_id)
    shared = or_(PagePublication.enabled.is_(True), PagePublication.page_id.in_(tablets))
    for pub in await s.scalars(select(PagePublication).where(shared)):
        for granted in pub.grants or {}:
            current: str | None = granted
            seen: set[str] = set()
            while current and current not in seen:
                if current == page_id:
                    return True
                seen.add(current)
                page = await s.get(Page, current)
                current = page.parent_id if page else None
    return False


async def shown_pages(s: AsyncSession, pub: PagePublication) -> dict[str, public.Shown]:
    """Strony publikacji tak, jak widzi je gość: tylko komponenty w postaci zatwierdzonej przez właściciela."""
    out: dict[str, public.Shown] = {}
    for page_id, grants in (pub.grants or {}).items():
        page = await s.get(Page, page_id)
        if page is None or page.published_components is None:
            continue
        out[page_id] = await shown(s, page, grants, set(pub.grants))
    return out


async def shown(
    s: AsyncSession, page: Page, grants: dict[str, Any], included: set[str]
) -> public.Shown:
    components = published(page)
    kept: list[Component] = []
    actions: dict[str, set[str]] = {}
    for c in components:
        e = await public.expose(s, components, c)
        safe = e.component
        if safe is None:
            continue
        grant = grants.get(c.id)
        if c.type not in public.FREE and (
            not grant or grant.get("hidden") or grant.get("fp") != e.fingerprint
        ):
            continue
        if c.type in public.STATIC:
            if c.type == "button" and c.action == "page" and c.open_page_id not in included:
                continue
        else:
            on = {a for a in (grant or {}).get("actions") or [] if a in e.actions}
            if c.type == "form" and not on:
                continue
            actions[c.id] = on
            if c.type == "kanban":
                safe = safe.model_copy(update={"movable": "move" in on})
            elif c.type == "timeline" and "detail" not in on:
                safe = safe.model_copy(update={"detail_columns": []})
        if safe.open_page_id not in included:
            safe = safe.model_copy(update={"open_page_id": ""})
        if safe.page_links() - included:
            # link do strony, której gość nie dostanie, znika razem z celem
            gone = {f"page:{p}" for p in safe.page_links() - included}
            items = [i.model_copy(update={"link": ""}) if i.link in gone else i for i in safe.items]
            safe = safe.model_copy(update={"items": items})
        kept.append(safe)
    return public.Shown(page_id=page.id, components=kept, actions=actions)


async def draft(s: AsyncSession, page_id: str) -> PagePublication:
    """Publikacja „na niby” dla podglądu właściciela: wszystko, co dałoby się udostępnić, przycięte jak dla gościa.
    Nie trafia do bazy."""
    grants: dict[str, Any] = {}
    for page, _ in await _candidates(s, await service.get(s, page_id)):
        if page.published_components is None:
            continue
        components = published(page)
        grants[page.id] = {}
        for c in components:
            e = await public.expose(s, components, c)
            if e.component is not None:
                grants[page.id][c.id] = {"fp": e.fingerprint, "actions": e.actions}
    return PagePublication(
        page_id=page_id,
        enabled=True,
        login_required=False,
        guest_required=False,
        external=False,
        origins=[],
        grants=grants,
    )


async def _candidates(s: AsyncSession, root: Page) -> list[tuple[Page, int]]:
    """Strona i to, co da się z niej udostępnić: podstrony oraz strony otwierane przez komponenty (z ich dalszymi)."""
    rows = {p.id: p for p in await s.scalars(select(Page).order_by(Page.name))}
    out: list[tuple[Page, int]] = [(root, 0)]
    seen = {root.id}
    at = 0
    while at < len(out) and len(out) < MAX_PAGES:
        page, depth = out[at]
        at += 1
        targets = [
            c.get("open_page_id")
            for c in [*(page.published_components or []), *(page.components or [])]
        ]
        targets += [
            item["link"].removeprefix(PAGE_PREFIX)
            for c in [*(page.published_components or []), *(page.components or [])]
            for item in c.get("items") or []
            if str(item.get("link", "")).startswith(PAGE_PREFIX)
        ]
        children = [p.id for p in rows.values() if p.parent_id == page.id]
        for page_id in [*(str(t) for t in targets if t), *children]:
            if page_id in rows and page_id not in seen and len(out) < MAX_PAGES:
                seen.add(page_id)
                out.append((rows[page_id], depth + 1))
    return out


async def _page_preview(
    s: AsyncSession, page: Page, grants: dict[str, Any] | None
) -> list[dict[str, Any]]:
    if page.published_components is None:
        return []
    components = published(page)
    rows = []
    for c in components:
        if c.type == "style" or c.type in public.FREE:
            continue
        e = await public.expose(s, components, c)
        static = c.type in public.STATIC and not e.blocked
        grant = (grants or {}).get(c.id)
        fresh = grant is not None and grant.get("fp") == e.fingerprint
        rows.append(
            {
                "id": c.id,
                "type": c.type,
                "title": c.title,
                "object": e.object_name,
                "static": static,
                "blocked": e.blocked,
                "sees": e.sees,
                "dropped": e.dropped,
                "actions": e.actions,
                "fp": e.fingerprint,
                #: zatwierdzony w obecnej postaci, z jakimi działaniami
                "on": fresh and not (grant or {}).get("hidden"),
                "hidden": bool(fresh and (grant or {}).get("hidden")),
                "on_actions": [a for a in (grant or {}).get("actions", []) if a in e.actions]
                if fresh
                else [],
                #: był zatwierdzony, ale od tamtej pory się zmienił, więc gość go nie widzi
                "changed": grant is not None and not fresh,
            }
        )
    return rows


async def preview(s: AsyncSession, page_id: str) -> dict[str, Any]:
    """Stan publikacji i to, co gość zobaczy albo mógłby zobaczyć, dla strony i jej podstron."""
    root = await service.get(s, page_id)
    pub = await find(s, page_id)
    pages = []
    for page, depth in await _candidates(s, root):
        grants = (pub.grants or {}).get(page.id) if pub else None
        pages.append(
            {
                "id": page.id,
                "name": page.name,
                "depth": depth,
                "published": page.published_components is not None,
                "included": grants is not None,
                "components": await _page_preview(s, page, grants),
            }
        )
    return {
        "enabled": bool(pub and pub.enabled),
        "login_required": bool(pub and pub.login_required),
        "guest_required": bool(pub and pub.guest_required),
        "external": bool(pub and pub.external),
        "origins": list(pub.origins) if pub else [],
        "path": path_of(pub) if pub else None,
        "pages": pages,
        #: tablety korzystają z wyboru elementów także wtedy, gdy link jest tylko dla zalogowanych
        "devices": int(
            await s.scalar(
                select(func.count()).select_from(PageDevice).where(PageDevice.page_id == page_id)
            )
            or 0
        ),
    }


async def save(s: AsyncSession, actor: Principal, page_id: str, body: PublicationIn) -> None:
    """Zapis zgody właściciela. Zgoda dotyczy dokładnie tej postaci komponentów, którą widział."""
    root = await service.get(s, page_id)
    origins = origins_of(body.origins)
    if body.login_required and body.guest_required:
        raise ValidationFailed(
            "Popraw dostęp.",
            [Issue("pages.access", "Wybierz logowanie albo kod dla gościa.", "guest_required")],
        )
    if body.enabled and root.published_components is None:
        raise Conflict("pages.not_published", "Najpierw opublikuj stronę.")
    candidates = {p.id: p for p, _ in await _candidates(s, root)}
    grants: dict[str, Any] = {root.id: {}}
    for target, wanted in body.pages.items():
        page = candidates.get(target)
        if page is None or (wanted and page.published_components is None):
            raise ValidationFailed(
                "Popraw listę stron.",
                [Issue("pages.public_page", "Tej strony nie można tu udostępnić.", "pages")],
            )
        components = published(page) if page.published_components is not None else []
        grants[target] = {}
        for component_id, grant in wanted.items():
            c = next((x for x in components if x.id == component_id), None)
            e = await public.expose(s, components, c) if c else None
            if e is None or e.component is None or c is None:
                raise ValidationFailed(
                    "Popraw listę elementów.",
                    [
                        Issue(
                            "pages.public_component",
                            (e.blocked if e else "") or "Tego elementu nie można udostępnić.",
                            f"pages.{target}.{component_id}",
                        )
                    ],
                )
            if grant.fp != e.fingerprint:
                raise Conflict(
                    "pages.public_stale",
                    "Strona zmieniła się w międzyczasie. Odśwież i sprawdź jeszcze raz, co zobaczą goście.",
                )
            grants[target][component_id] = {
                "fp": e.fingerprint,
                "actions": [a for a in e.actions if a in grant.actions],
            }
            if grant.hidden:
                grants[target][component_id]["hidden"] = True
    pub = await find(s, root.id)
    if pub is None:
        pub = PagePublication(page_id=root.id, updated_by=actor.user_id)
        _new_token(pub)
        s.add(pub)
    pub.enabled, pub.login_required = body.enabled, body.login_required
    pub.guest_required = body.guest_required
    pub.external, pub.origins, pub.grants = body.external, origins, grants
    pub.updated_by = actor.user_id
    await s.flush()
    _audit(
        s,
        actor,
        "page.public",
        root,
        enabled=body.enabled,
        login_required=body.login_required,
        guest_required=body.guest_required,
        external=body.external,
        origins=origins,
        pages={k: {cid: v["actions"] for cid, v in items.items()} for k, items in grants.items()},
    )


async def rotate(s: AsyncSession, actor: Principal, page_id: str) -> None:
    """Nowy link. Stary przestaje działać od razu."""
    root = await service.get(s, page_id)
    pub = await find(s, page_id)
    if pub is None:
        raise NotFound("publikacja", page_id)
    _new_token(pub)
    await s.flush()
    _audit(s, actor, "page.public_link", root)


async def remove(s: AsyncSession, actor: Principal, page_id: str) -> None:
    """Koniec udostępniania strony: link przestaje działać, a tablety tracą dostęp."""
    root = await service.get(s, page_id)
    for device in await s.scalars(select(PageDevice).where(PageDevice.page_id == page_id)):
        _audit(s, actor, "page.device_revoke", root, device=device.name, device_id=device.id)
        await s.delete(device)
    pub = await find(s, page_id)
    if pub is not None:
        await s.delete(pub)
        _audit(s, actor, "page.public_removed", root)
    await s.flush()


async def state(s: AsyncSession, page_id: str) -> dict[str, Any]:
    """Krótki stan dla listy usług: czy link działa, ile elementów czeka na ponowne potwierdzenie, ile urządzeń."""
    view = await preview(s, page_id)
    page = await service.get(s, page_id)
    stale = 0
    # zalogowani bez tabletów nie korzystają z wyboru elementów, więc nie ma czego potwierdzać
    if view["path"] and (view["devices"] or not view["login_required"]):
        for row in view["pages"]:
            if row["included"]:
                stale += sum(
                    1
                    for c in row["components"]
                    if c["changed"] or (c["static"] and not c["on"] and not c["hidden"])
                )
    return {
        "enabled": view["enabled"],
        "name": page.name,
        "published": page.published_components is not None,
        "login_required": view["login_required"],
        "guest_required": view["guest_required"],
        "stale": stale,
        "devices": view["devices"],
    }


def _audit(s: AsyncSession, actor: Principal, action: str, page: Page, **data: Any) -> None:
    audit.record(
        s,
        action=action,
        actor_type=audit.ActorType.USER,
        actor_id=actor.user_id,
        target_type="page",
        target_id=page.id,
        data={"name": page.name, **data},
    )


def view_component(c: Component) -> dict[str, Any]:
    """Komponent w odpowiedzi dla gościa: bez konfiguracji serwera (filtry, obiekty, agent, proces, CSS)."""
    out = c.model_dump()
    out.update(
        filters={"op": "and", "items": []},
        object_id=None,
        related=[],
        agent_id="",
        item_id="",
        process_id="",
        process_inputs=[],
        css="",
        key_field="",
    )
    return out
