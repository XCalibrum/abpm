# SPDX-License-Identifier: LicenseRef-ABPM
"""A23 — strony: CRUD z wersjami, sprawdzenie odwołań do obiektów (A22), audyt ``page.*``."""

from __future__ import annotations

from typing import Any

from sqlalchemy import delete as sql_delete
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import filter_expr
from app.core.errors import Conflict, DomainError, Issue, NotFound, ValidationFailed
from app.core.revision import revision
from app.core.text import contains
from modules import agents, audit, identity, objects
from modules.identity import Principal
from modules.pages.models import Page, PageShare, PageVersion
from modules.pages.spec import Component, PageSpec

MAX_PAGES = 200


def has_unpublished_changes(page: Page) -> bool:
    return page.published_components is None or page.published_components != page.components


def to_spec(page: Page, *, draft: bool = False) -> PageSpec:
    """Definicja do wyświetlania (opublikowana). ``draft=True`` to szkic z edytora."""
    components = page.components if draft else (page.published_components or [])
    return PageSpec.model_validate(
        {"name": page.name, "description": page.description, "components": components}
    )


def to_view(page: Page) -> dict[str, Any]:
    """Strona tak, jak widzą ją oglądający: z opublikowanymi komponentami."""
    return {**to_dict(page), "components": page.published_components or []}


def content(page: Page) -> dict[str, Any]:
    """Treść podmieniana przez zapis szkicu."""
    return {"name": page.name, "description": page.description, "components": page.components}


def to_dict(page: Page) -> dict[str, Any]:
    return {
        "id": page.id,
        "name": page.name,
        "description": page.description,
        "folder_id": page.folder_id,
        "components": page.components,
        "version": page.version,
        "published_version": page.published_version,
        "has_unpublished_changes": has_unpublished_changes(page),
        "owner_id": page.owner_id,
        "created_at": page.created_at.isoformat(),
        "updated_at": page.updated_at.isoformat(),
        "revision": revision(content(page)),
    }


def summary(page: Page) -> dict[str, Any]:
    d = to_dict(page)
    d["component_count"] = len(page.published_components or [])
    del d["components"]
    return d


def _audit(s: AsyncSession, actor: Principal, action: str, page: Page, **data: Any) -> None:
    audit.record(
        s,
        action=action,
        actor_type=audit.ActorType.USER,
        actor_id=actor.user_id,
        target_type="page",
        target_id=page.id,
        data={"name": page.name, "version": page.version, **data},
    )


async def get(s: AsyncSession, page_id: str) -> Page:
    page = await s.get(Page, page_id)
    if page is None:
        raise NotFound("strona", page_id)
    return page


async def search(
    s: AsyncSession, q: str = "", limit: int = 50, offset: int = 0
) -> tuple[list[Page], int]:
    rows = list(await s.scalars(select(Page).order_by(func.lower(Page.name))))
    if q:
        rows = [r for r in rows if contains(r.name, q)]
    return rows[offset : offset + limit], len(rows)


async def _check_refs(s: AsyncSession, spec: PageSpec, actor: Principal) -> None:
    """Obiekty, pola, układy rekordu i agenci, do których odwołują się komponenty, muszą istnieć. Agenta czatu musi
    widzieć zapisujący (oglądający rozmawiają z nim dzięki udostępnieniu strony)."""
    issues: list[Issue] = []
    cache: dict[str, set[str] | None] = {}

    async def keys_of(object_id: str) -> set[str] | None:
        if object_id not in cache:
            obj = await s.get(objects.ObjectDef, object_id)
            cache[object_id] = (
                None if obj is None else {f["key"] for f in objects.to_dict(obj)["fields"]}
            )
        return cache[object_id]

    async def check(
        c: Component, i: int, object_id: str | None, fields: list[tuple[str, str]]
    ) -> None:
        if not object_id:
            return
        keys = await keys_of(object_id)
        if keys is None:
            issues.append(
                Issue(
                    "pages.object_missing",
                    "Obiekt komponentu już nie istnieje.",
                    f"components.{i}.object_id",
                )
            )
            return
        for path, key in fields:
            if key and key not in keys:
                issues.append(
                    Issue(
                        "pages.field_missing",
                        f"Obiekt nie ma pola „{key}”.",
                        f"components.{i}.{path}",
                    )
                )

    for i, c in enumerate(spec.components):
        if c.type == "chat" and c.agent_id:
            try:
                await agents.get_for(s, actor, c.agent_id)
            except (NotFound, DomainError):
                issues.append(
                    Issue(
                        "pages.agent_missing",
                        "Agent komponentu nie istnieje albo nie masz do niego dostępu.",
                        f"components.{i}.agent_id",
                    )
                )
        if c.layout and c.object_id:
            obj = await s.get(objects.ObjectDef, c.object_id)
            if obj is not None and c.layout not in objects.layout_keys(obj):
                issues.append(
                    Issue(
                        "pages.layout_missing",
                        f"Obiekt nie ma układu rekordu „{c.layout}”.",
                        f"components.{i}.layout",
                    )
                )
        await check(
            c,
            i,
            c.object_id,
            [
                *(("filters", f.field) for f in filter_expr.conditions(c.filters)),
                *((f"columns.{n}", k) for n, k in enumerate(c.columns)),
                *(
                    (f"sections.{n}.fields.{k}.key", f.key)
                    for n, sec in enumerate(c.sections)
                    for k, f in enumerate(sec.fields)
                ),
                ("sort", c.sort),
                ("field", c.field),
                ("group_by", c.group_by),
                ("key_field", c.key_field),
                ("start_field", c.start_field),
                ("end_field", c.end_field),
                ("color_field", c.color_field),
                *((f"box.{n}.key", b.key) for n, b in enumerate(c.box)),
                *((f"detail_columns.{n}", k) for n, k in enumerate(c.detail_columns)),
            ],
        )
        for n, rel in enumerate(c.related):
            await check(
                c,
                i,
                rel.object_id,
                [
                    (f"related.{n}.match_field", rel.match_field),
                    *((f"related.{n}.columns.{k}", x) for k, x in enumerate(rel.columns)),
                ],
            )
    if issues:
        raise ValidationFailed("Popraw komponenty strony.", issues)


async def _check_name(s: AsyncSession, name: str, except_id: str | None) -> None:
    stmt = select(Page.id).where(func.lower(Page.name) == name.lower())
    if except_id:
        stmt = stmt.where(Page.id != except_id)
    if await s.scalar(stmt):
        raise Conflict("pages.exists", "Strona o tej nazwie już istnieje.")


async def create(s: AsyncSession, actor: Principal, spec: PageSpec) -> Page:
    """Nowa strona to szkic. Oglądający zobaczą ją dopiero po publikacji."""
    if (await s.scalar(select(func.count()).select_from(Page)) or 0) >= MAX_PAGES:
        raise Conflict("pages.limit", f"Najwyżej {MAX_PAGES} stron.")
    await _check_name(s, spec.name, None)
    await _check_refs(s, spec, actor)
    page = Page(
        name=spec.name,
        description=spec.description,
        components=[c.model_dump() for c in spec.components],
        owner_id=actor.user_id,
        version=0,
    )
    s.add(page)
    await s.flush()
    _audit(s, actor, "page.create", page, components=len(page.components))
    return page


async def update(s: AsyncSession, actor: Principal, page_id: str, spec: PageSpec) -> Page:
    """Zapis zmienia tylko szkic. Oglądający dalej widzą wersję opublikowaną."""
    page = await get(s, page_id)
    await _check_name(s, spec.name, page.id)
    await _check_refs(s, spec, actor)
    components = [c.model_dump() for c in spec.components]
    changed = components != page.components
    if changed:
        page.components = components
    page.name, page.description = spec.name, spec.description
    await s.flush()
    _audit(s, actor, "page.update", page, changed_components=changed)
    return page


async def publish(s: AsyncSession, actor: Principal, page_id: str, note: str = "") -> Page:
    page = await get(s, page_id)
    await _check_refs(s, to_spec(page, draft=True), actor)
    if not has_unpublished_changes(page):
        raise Conflict("pages.nothing_to_publish", "Szkic nie różni się od opublikowanej wersji.")
    page.version += 1
    page.published_version = page.version
    page.published_components = [dict(c) for c in page.components]
    s.add(
        PageVersion(
            page_id=page.id,
            version=page.version,
            components=page.components,
            note=note.strip()[:500],
            created_by=actor.user_id,
        )
    )
    await s.flush()
    _audit(s, actor, "page.publish", page, version=page.version)
    return page


async def restore(s: AsyncSession, actor: Principal, page_id: str, version: int) -> Page:
    page = await get(s, page_id)
    row = await s.scalar(
        select(PageVersion).where(PageVersion.page_id == page_id, PageVersion.version == version)
    )
    if row is None:
        raise NotFound("wersja strony", f"{page_id}@{version}")
    page.components = [dict(c) for c in row.components]
    _audit(s, actor, "page.restore", page, from_version=version)
    return page


async def discard_draft(s: AsyncSession, actor: Principal, page_id: str) -> Page:
    page = await get(s, page_id)
    if page.published_components is None:
        raise Conflict("pages.not_published", "Strona nie ma opublikowanej wersji.")
    page.components = [dict(c) for c in page.published_components]
    _audit(s, actor, "page.discard_draft", page)
    return page


async def delete(s: AsyncSession, actor: Principal, page_id: str) -> None:
    page = await get(s, page_id)
    _audit(s, actor, "page.delete", page)
    await s.delete(page)


# ---------------------------------------------------------------------------- dostęp (faza D)


async def shares_of(s: AsyncSession, page_id: str) -> dict[str, list[str]]:
    rows = list(await s.scalars(select(PageShare).where(PageShare.page_id == page_id)))
    known = await identity.known_role_keys(s)
    return {
        "users": sorted(r.subject_id for r in rows if r.subject_type == "user"),
        "roles": sorted(
            r.subject_id for r in rows if r.subject_type == "role" and r.subject_id in known
        ),
    }


def _can_manage(actor: Principal) -> bool:
    return actor.can(identity.Permission.OBJECT_MANAGE)


async def can_view(s: AsyncSession, actor: Principal, page: Page) -> bool:
    """Autor i osoby z ``object.manage`` widzą każdą stronę, pozostali tylko udostępnione sobie (osobiście albo przez rolę)."""
    if _can_manage(actor) or page.owner_id == actor.user_id:
        return True
    shared = await shares_of(s, page.id)
    return actor.user_id in shared["users"] or bool(set(actor.roles) & set(shared["roles"]))


async def view_for(s: AsyncSession, actor: Principal, page_id: str) -> Page:
    """Strona do oglądania; brak dostępu wygląda jak brak strony (nie zdradza, że istnieje)."""
    page = await get(s, page_id)
    if not await can_view(s, actor, page):
        raise NotFound("strona", page_id)
    if page.published_components is None and not _can_manage(actor):
        raise NotFound("strona", page_id)  # nieopublikowana jest widoczna tylko dla edytujących
    return page


async def list_visible(
    s: AsyncSession, actor: Principal, q: str = "", limit: int = 50, offset: int = 0
) -> tuple[list[Page], int]:
    rows = list(await s.scalars(select(Page).order_by(func.lower(Page.name))))
    if q:
        rows = [r for r in rows if contains(r.name, q)]
    if not _can_manage(actor):
        shares = list(
            await s.scalars(
                select(PageShare).where(
                    ((PageShare.subject_type == "user") & (PageShare.subject_id == actor.user_id))
                    | (
                        (PageShare.subject_type == "role")
                        & PageShare.subject_id.in_(list(actor.roles))
                    )
                )
            )
        )
        allowed = {sh.page_id for sh in shares}
        rows = [
            r
            for r in rows
            if (r.id in allowed or r.owner_id == actor.user_id)
            and r.published_components is not None
        ]
    return rows[offset : offset + limit], len(rows)


async def set_shares(
    s: AsyncSession, actor: Principal, page_id: str, users: list[str], roles: list[str]
) -> dict[str, list[str]]:
    page = await get(s, page_id)
    known = set(await s.scalars(select(identity.User.id).where(identity.User.id.in_(users))))
    missing = [u for u in users if u not in known]
    role_keys = await identity.known_role_keys(s)
    bad_roles = [r for r in roles if r not in role_keys]
    if missing or bad_roles:
        raise ValidationFailed(
            "Popraw udostępnienie.",
            [
                *(
                    Issue("pages.user_missing", "Nie ma takiego użytkownika.", f"users.{u}")
                    for u in missing
                ),
                *(
                    Issue("pages.role_missing", f"Nie ma roli „{r}”.", f"roles.{r}")
                    for r in bad_roles
                ),
            ],
        )
    before = await shares_of(s, page.id)
    await s.execute(sql_delete(PageShare).where(PageShare.page_id == page.id))
    for kind, ids in (("user", users), ("role", roles)):
        for sid in dict.fromkeys(ids):
            s.add(
                PageShare(
                    page_id=page.id, subject_type=kind, subject_id=sid, created_by=actor.user_id
                )
            )
    await s.flush()
    after = {"users": sorted(set(users)), "roles": sorted(set(roles))}
    _audit(s, actor, "page.share", page, before=before, after=after)
    return after


async def versions(s: AsyncSession, page_id: str) -> list[PageVersion]:
    return list(
        await s.scalars(
            select(PageVersion)
            .where(PageVersion.page_id == page_id)
            .order_by(PageVersion.version.desc())
        )
    )


async def share_targets(s: AsyncSession) -> dict[str, Any]:
    users = list(
        await s.scalars(
            select(identity.User)
            .where(identity.User.is_technical.is_(False))
            .order_by(func.lower(identity.User.display_name))
        )
    )
    return {
        "users": [
            {"id": u.id, "username": u.username, "display_name": u.display_name} for u in users
        ],
        "roles": [r.key for r in await identity.roles.list_roles(s)],
    }
