# SPDX-License-Identifier: LicenseRef-ABPM
"""Udostępnianie zasobów: widoczność (prywatny/publiczny), dostęp wskazanych użytkowników i zależności.

Zasób publiczny można ustawić dopiero, gdy wszystko, na co wskazuje (skille, wiedza, usługi, serwery MCP,
poświadczenia, agenci), jest już publiczne. Dlatego okno udostępniania pokazuje poddrzewo prywatnych zależności,
od liści: najpierw upublicznia się najgłębsze elementy. Dostęp nadany użytkownikowi obejmuje też prywatne zależności
tego samego właściciela, żeby udostępniony agent działał u odbiorcy.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy import ColumnElement, delete, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import Issue, NotFound, ValidationFailed
from modules import (
    agents,
    credentials,
    form_library,
    guides,
    library,
    mcp_gateway,
    objects,
    processes,
    services,
    transfer,
    triggers,
)
from modules.identity import (
    Folder,
    Principal,
    ResourceGroupShare,
    ResourceShare,
    User,
    UserGroup,
    UserGroupMember,
    access,
)

#: rodzaj → (model, kolumna z nazwą, etykieta do komunikatów)
_MODELS: dict[str, tuple[Any, str, str]] = {
    "agent": (agents.Agent, "name", "agent"),
    "skill": (agents.LibrarySkill, "name", "skill"),
    "knowledge": (agents.LibraryKnowledge, "title", "źródło wiedzy"),
    "process": (processes.Process, "name", "proces"),
    "service": (services.Service, "name", "usługa"),
    "mcp": (mcp_gateway.McpServer, "name", "serwer MCP"),
    "trigger": (triggers.TriggerService, "name", "usługa wyzwalająca"),
    "credential": (credentials.Credential, "name", "poświadczenie"),
    "form_template": (form_library.FormTemplate, "name", "szablon formularza"),
    "guide": (guides.Guide, "name", "przewodnik"),
    "library_file": (library.LibraryFile, "name", "plik biblioteki"),
    "object": (objects.ObjectDef, "name", "obiekt"),
    "folder": (Folder, "name", "folder"),
}
KINDS = tuple(_MODELS)
#: rodzaje, których eksport zna odwołania (``refs``)
_WITH_REFS = set(transfer.KINDS)
MAX_USERS = 200
#: rodzaje spoza platformy (dodatki): ``x.<dodatek>.<nazwa>``, dane trzyma właściciel rodzaju
EXTERNAL_PREFIX = "x."


@dataclass
class ExternalItem:
    id: str
    owner_id: str
    name: str
    visibility: str


@dataclass(frozen=True)
class External:
    """Rodzaj zasobu, którego wiersze nie leżą w bazie platformy. Dostępy (osoby i grupy) trzyma platforma."""

    label: str
    #: ``None``, gdy elementu nie ma
    get: Callable[[str], Awaitable[ExternalItem | None]]
    set_visibility: Callable[[str, str], Awaitable[None]]
    #: identyfikatory o podanym początku (do adresów stron, A47); bez tego adres zostaje z identyfikatorem
    find: Callable[[str], Awaitable[list[str]]] | None = None


Lookup = Callable[[str], External]


async def _row(
    s: AsyncSession,
    actor: Principal,
    kind: str,
    item_id: str,
    *,
    edit: bool,
    external: Lookup | None = None,
) -> Any:
    if external is not None and kind.startswith(EXTERNAL_PREFIX):
        source = external(kind)
        item = await source.get(item_id)
        if item is None:
            raise NotFound(source.label, item_id)
        (access.ensure_edit if edit else access.ensure_view)(actor, item, source.label)
        return item
    if kind not in _MODELS:
        raise NotFound("rodzaj elementu", kind)
    row = await s.get(_MODELS[kind][0], item_id)
    if row is None:
        raise NotFound(_MODELS[kind][2], item_id)
    (access.ensure_edit if edit else access.ensure_view)(actor, row, _MODELS[kind][2])
    return row


async def ensure_view(s: AsyncSession, actor: Principal, kind: str, item_id: str) -> None:
    """Zgłasza 404, gdy użytkownik nie widzi elementu (do komentarzy i innych dodatków do elementu)."""
    await _row(s, actor, kind, item_id, edit=False)


async def ensure_edit(s: AsyncSession, actor: Principal, kind: str, item_id: str) -> None:
    """Zgłasza 404 (nie widzi) albo 403 (widzi, ale nie edytuje), np. przed zmianą ikony elementu."""
    await _row(s, actor, kind, item_id, edit=True)


def _name(kind: str, row: Any) -> str:
    return str(getattr(row, _MODELS[kind][1] if kind in _MODELS else "name"))


async def _direct(s: AsyncSession, kind: str, item_id: str) -> list[tuple[str, Any]]:
    """Elementy, na które wskazuje zasób (z widocznością): ``[(rodzaj, wiersz)]``."""
    # relacje obiektów nie są zależnościami (A wskazuje B i B wskazuje A zablokowałyby się nawzajem),
    # tytuły rekordów z niewidocznego obiektu są po prostu ukrywane
    if kind not in _WITH_REFS or kind == "object":
        return []
    out: list[tuple[str, Any]] = []
    for ref in await transfer.references(s, kind, item_id):
        rk = str(ref["kind"])
        if rk not in _MODELS:
            continue  # strony mają własne udostępnianie
        row = await s.get(_MODELS[rk][0], str(ref["id"]))
        if row is not None:
            out.append((rk, row))
    return out


async def _private_tree(
    s: AsyncSession, actor: Principal, kind: str, item_id: str
) -> list[dict[str, Any]]:
    """Prywatne zależności zasobu, także pośrednie, od liści (każda przed tym, kto na nią wskazuje)."""
    ordered: list[dict[str, Any]] = []
    seen: set[str] = {item_id}

    async def visit(k: str, i: str) -> list[str]:
        blocked: list[str] = []
        for dk, drow in await _direct(s, k, i):
            if drow.visibility == "public":
                continue  # publiczny element nie wymaga niczego od właściciela rodzica
            blocked.append(drow.id)
            if drow.id in seen:
                continue
            seen.add(drow.id)
            below = await visit(dk, drow.id)
            ordered.append(
                {
                    "kind": dk,
                    "id": drow.id,
                    "name": _name(dk, drow),
                    "mine": access.can_edit(actor, drow.owner_id),
                    "blocked_by": below,
                }
            )
        return blocked

    await visit(kind, item_id)
    return ordered


def _granted(at: datetime, by: str | None, names: dict[str, str]) -> dict[str, Any]:
    """Kiedy i przez kogo nadano dostęp (``granted_by`` puste, gdy autor nie jest znany)."""
    return {"granted_at": at.isoformat(), "granted_by": names.get(by) if by else None}


async def _names(s: AsyncSession, ids: set[str | None]) -> dict[str, str]:
    rows = await s.execute(select(User.id, User.display_name).where(User.id.in_(ids - {None})))
    return {i: n for i, n in rows.all()}


async def _shared_users(s: AsyncSession, item_id: str) -> list[dict[str, Any]]:
    rows = (
        await s.execute(
            select(
                User.id,
                User.username,
                User.display_name,
                ResourceShare.created_at,
                ResourceShare.granted_by,
            )
            .join(ResourceShare, ResourceShare.user_id == User.id)
            .where(ResourceShare.resource_id == item_id)
            .order_by(func.lower(User.display_name))
        )
    ).all()
    names = await _names(s, {r.granted_by for r in rows})
    return [
        {"id": r.id, "username": r.username, "display_name": r.display_name}
        | _granted(r.created_at, r.granted_by, names)
        for r in rows
    ]


async def _shared_groups(s: AsyncSession, item_id: str) -> list[dict[str, Any]]:
    rows = (
        await s.execute(
            select(
                UserGroup.id,
                UserGroup.name,
                ResourceGroupShare.created_at,
                ResourceGroupShare.granted_by,
            )
            .join(ResourceGroupShare, ResourceGroupShare.group_id == UserGroup.id)
            .where(ResourceGroupShare.resource_id == item_id)
            .order_by(func.lower(UserGroup.name))
        )
    ).all()
    names = await _names(s, {r.granted_by for r in rows})
    return [
        {"id": r.id, "name": r.name} | _granted(r.created_at, r.granted_by, names) for r in rows
    ]


async def details(
    s: AsyncSession, actor: Principal, kind: str, item_id: str, *, external: Lookup | None = None
) -> dict[str, Any]:
    row = await _row(s, actor, kind, item_id, edit=True, external=external)
    owner = await s.get(User, row.owner_id)
    return {
        "kind": kind,
        "id": item_id,
        "name": _name(kind, row),
        "visibility": row.visibility,
        "owner": {"id": row.owner_id, "display_name": owner.display_name if owner else ""},
        "users": await _shared_users(s, item_id),
        "groups": await _shared_groups(s, item_id),
        "dependencies": await _private_tree(s, actor, kind, item_id),
    }


async def set_visibility(
    s: AsyncSession,
    actor: Principal,
    kind: str,
    item_id: str,
    visibility: str,
    *,
    external: Lookup | None = None,
) -> dict[str, Any]:
    row = await _row(s, actor, kind, item_id, edit=True, external=external)
    if visibility not in ("private", "public"):
        raise ValidationFailed(
            "Wybierz prywatny albo publiczny.",
            [Issue("sharing.bad_visibility", "Niepoprawna widoczność.", "visibility")],
        )
    if visibility == "public":
        pending = [
            _name(k, r) for k, r in await _direct(s, kind, item_id) if r.visibility != "public"
        ]
        if pending:
            raise ValidationFailed(
                "Najpierw upublicznij elementy, z których korzysta ten zasób.",
                [
                    Issue(
                        "sharing.private_dependencies",
                        "Prywatne zależności: " + ", ".join(pending) + ".",
                        "visibility",
                    )
                ],
            )
    if external is not None and kind.startswith(EXTERNAL_PREFIX):
        await external(kind).set_visibility(item_id, visibility)
    else:
        row.visibility = visibility
        await s.flush()
    return await details(s, actor, kind, item_id, external=external)


async def _grant(
    s: AsyncSession, actor: Principal, kind: str, item_id: str, user_ids: list[str]
) -> None:
    have = set(
        await s.scalars(select(ResourceShare.user_id).where(ResourceShare.resource_id == item_id))
    )
    for uid in user_ids:
        if uid not in have:
            s.add(
                ResourceShare(resource_id=item_id, user_id=uid, kind=kind, granted_by=actor.user_id)
            )


async def set_users(
    s: AsyncSession,
    actor: Principal,
    kind: str,
    item_id: str,
    user_ids: list[str],
    *,
    external: Lookup | None = None,
) -> dict[str, Any]:
    """Ustawia, kto poza właścicielem ma dostęp do prywatnego zasobu. Nowym osobom nadaje też dostęp do prywatnych
    zależności tego samego właściciela (zależności publiczne są dostępne i tak)."""
    row = await _row(s, actor, kind, item_id, edit=True, external=external)
    wanted = list(dict.fromkeys(u for u in user_ids if u and u != row.owner_id))
    if len(wanted) > MAX_USERS:
        raise ValidationFailed(
            "Za dużo osób.",
            [Issue("sharing.too_many", f"Najwyżej {MAX_USERS} osób.", "user_ids")],
        )
    found = set(
        await s.scalars(select(User.id).where(User.id.in_(wanted), User.is_active.is_(True)))
    )
    if found != set(wanted):
        raise ValidationFailed(
            "Nie ma takiego użytkownika.",
            [
                Issue(
                    "sharing.unknown_user",
                    "Wybrany użytkownik nie istnieje albo jest nieaktywny.",
                    "user_ids",
                )
            ],
        )
    await s.execute(
        delete(ResourceShare).where(
            ResourceShare.resource_id == item_id,
            ResourceShare.user_id.not_in(wanted) if wanted else ResourceShare.user_id.is_not(None),
        )
    )
    await _grant(s, actor, kind, item_id, wanted)
    for dep in await _private_tree(s, actor, kind, item_id):
        drow = await s.get(_MODELS[dep["kind"]][0], dep["id"])
        if drow is not None and drow.owner_id == row.owner_id:
            await _grant(
                s, actor, dep["kind"], dep["id"], [u for u in wanted if u != drow.owner_id]
            )
    await s.flush()
    return await details(s, actor, kind, item_id, external=external)


async def _grant_groups(
    s: AsyncSession, actor: Principal, kind: str, item_id: str, group_ids: list[str]
) -> None:
    have = set(
        await s.scalars(
            select(ResourceGroupShare.group_id).where(ResourceGroupShare.resource_id == item_id)
        )
    )
    for gid in group_ids:
        if gid not in have:
            s.add(
                ResourceGroupShare(
                    resource_id=item_id, group_id=gid, kind=kind, granted_by=actor.user_id
                )
            )


async def set_groups(
    s: AsyncSession,
    actor: Principal,
    kind: str,
    item_id: str,
    group_ids: list[str],
    *,
    external: Lookup | None = None,
) -> dict[str, Any]:
    """Ustawia, które grupy mają dostęp do prywatnego zasobu (wszyscy ich obecni członkowie). Nowym grupom nadaje
    też dostęp do prywatnych zależności tego samego właściciela."""
    row = await _row(s, actor, kind, item_id, edit=True, external=external)
    wanted = list(dict.fromkeys(g for g in group_ids if g))
    if len(wanted) > MAX_USERS:
        raise ValidationFailed(
            "Za dużo grup.",
            [Issue("sharing.too_many", f"Najwyżej {MAX_USERS} grup.", "group_ids")],
        )
    found = set(await s.scalars(select(UserGroup.id).where(UserGroup.id.in_(wanted))))
    if found != set(wanted):
        raise ValidationFailed(
            "Nie ma takiej grupy.",
            [Issue("sharing.unknown_group", "Wybrana grupa nie istnieje.", "group_ids")],
        )
    await s.execute(
        delete(ResourceGroupShare).where(
            ResourceGroupShare.resource_id == item_id,
            ResourceGroupShare.group_id.not_in(wanted)
            if wanted
            else ResourceGroupShare.group_id.is_not(None),
        )
    )
    await _grant_groups(s, actor, kind, item_id, wanted)
    for dep in await _private_tree(s, actor, kind, item_id):
        drow = await s.get(_MODELS[dep["kind"]][0], dep["id"])
        if drow is not None and drow.owner_id == row.owner_id:
            await _grant_groups(s, actor, dep["kind"], dep["id"], wanted)
    await s.flush()
    return await details(s, actor, kind, item_id, external=external)


async def find_users(
    s: AsyncSession,
    actor: Principal,
    q: str,
    limit: int,
    offset: int,
    *,
    include_self: bool = False,
    ids: list[str] | None = None,
) -> dict[str, Any]:
    """Wybór osoby do udostępnienia: aktywne konta (bez własnego i technicznych), z szukaniem i stronami.

    ``include_self`` zostawia też własne konto (przydział zadań, grupy). ``ids`` zwraca tylko wskazane konta,
    także nieaktywne (do pokazania nazw już wybranych osób)."""
    where: list[ColumnElement[bool]] = [User.is_technical.is_(False)]
    if ids is not None:
        where.append(User.id.in_(ids))
    else:
        where.append(User.is_active.is_(True))
    if not include_self:
        where.append(User.id != actor.user_id)
    needle = q.strip().lower()
    if needle:
        where.append(
            or_(
                func.lower(User.display_name).contains(needle, autoescape=True),
                func.lower(User.username).contains(needle, autoescape=True),
            )
        )
    total = await s.scalar(select(func.count()).select_from(User).where(*where)) or 0
    rows = await s.execute(
        select(User.id, User.username, User.display_name)
        .where(*where)
        .order_by(func.lower(User.display_name))
        .limit(limit)
        .offset(offset)
    )
    return {
        "items": [{"id": i, "username": u, "display_name": d} for i, u, d in rows.all()],
        "total": total,
    }


async def access_of(
    s: AsyncSession,
    user_id: str,
    kind: str,
    q: str,
    limit: int,
    offset: int,
    *,
    include_public: bool = False,
) -> dict[str, Any]:
    """Elementy jednego rodzaju, do których użytkownik ma dostęp, z powodem: właściciel, wskazany wprost albo przez
    grupę (z nazwami grup). Elementy publiczne widzą wszyscy, więc są pomijane, chyba że ``include_public``.
    Strony i szukanie po stronie serwera, bo instancji danego rodzaju może być bardzo dużo."""
    if kind not in _MODELS:
        raise NotFound("rodzaj elementu", kind)
    if await s.get(User, user_id) is None:
        raise NotFound("użytkownik", user_id)
    model, column, _ = _MODELS[kind]
    name_col = getattr(model, column)
    group_ids = select(UserGroupMember.group_id).where(UserGroupMember.user_id == user_id)
    direct = select(ResourceShare.resource_id).where(ResourceShare.user_id == user_id)
    via_group = select(ResourceGroupShare.resource_id).where(
        ResourceGroupShare.group_id.in_(group_ids)
    )
    reasons: list[ColumnElement[bool]] = [
        model.owner_id == user_id,
        model.id.in_(direct),
        model.id.in_(via_group),
    ]
    if include_public:
        reasons.append(model.visibility == "public")
    where: list[ColumnElement[bool]] = [or_(*reasons)]
    if q.strip():
        where.append(func.lower(name_col).contains(q.strip().lower(), autoescape=True))
    total = await s.scalar(select(func.count()).select_from(model).where(*where)) or 0
    rows = list(
        await s.scalars(
            select(model).where(*where).order_by(func.lower(name_col)).limit(limit).offset(offset)
        )
    )
    ids = [r.id for r in rows]
    direct_ids = set(
        await s.scalars(
            select(ResourceShare.resource_id).where(
                ResourceShare.user_id == user_id, ResourceShare.resource_id.in_(ids)
            )
        )
    )
    group_names: dict[str, list[str]] = {}
    pairs = await s.execute(
        select(ResourceGroupShare.resource_id, UserGroup.name)
        .join(UserGroup, UserGroup.id == ResourceGroupShare.group_id)
        .where(ResourceGroupShare.resource_id.in_(ids), ResourceGroupShare.group_id.in_(group_ids))
        .order_by(func.lower(UserGroup.name))
    )
    for rid, gname in pairs.all():
        group_names.setdefault(rid, []).append(gname)
    items = []
    for r in rows:
        via: list[str] = []
        if r.owner_id == user_id:
            via.append("owner")
        if r.id in direct_ids:
            via.append("direct")
        if r.id in group_names:
            via.append("group")
        if r.visibility == "public" and not via:
            via.append("public")
        items.append(
            {
                "kind": kind,
                "id": r.id,
                "name": _name(kind, r),
                "visibility": r.visibility,
                "via": via,
                "groups": group_names.get(r.id, []),
            }
        )
    return {"items": items, "total": total}


__all__ = [
    "EXTERNAL_PREFIX",
    "KINDS",
    "MAX_USERS",
    "External",
    "ExternalItem",
    "access_of",
    "details",
    "find_users",
    "set_groups",
    "set_users",
    "set_visibility",
]
