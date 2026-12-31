# SPDX-License-Identifier: LicenseRef-ABPM
"""A23 — strony: CRUD z wersjami, sprawdzenie odwołań do obiektów (A22), audyt ``page.*``."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

from sqlalchemy import delete as sql_delete
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import filter_expr
from app.core.errors import Conflict, DomainError, Issue, NotFound, ValidationFailed
from app.core.revision import revision
from app.core.text import contains
from modules import agents, audit, identity, objects, processes
from modules.identity import Principal
from modules.pages import addon_blocks, style
from modules.pages.models import Page, PagePublication, PageShare, PageVersion
from modules.pages.spec import PAGE_PREFIX, Component, PageSpec

MAX_PAGES = 200
#: ile poziomów podstron (menu i ścieżka powrotu muszą zostać czytelne)
MAX_DEPTH = 5


def has_unpublished_changes(page: Page) -> bool:
    return page.published_components is None or page.published_components != page.components


def to_spec(page: Page, *, draft: bool = False) -> PageSpec:
    """Definicja do wyświetlania (opublikowana). ``draft=True`` to szkic z edytora."""
    components = page.components if draft else (page.published_components or [])
    return PageSpec.model_validate(
        {
            "name": page.name,
            "description": page.description,
            "parent_id": page.parent_id,
            "in_menu": page.in_menu,
            "components": components,
        }
    )


def to_view(page: Page) -> dict[str, Any]:
    """Strona tak, jak widzą ją oglądający: z opublikowanymi komponentami. Element „Style” jest tylko dla edytora,
    CSS oglądający dostaje wyłącznie z ``page_css``."""
    shown = [c for c in page.published_components or [] if c.get("type") != "style"]
    return {**to_dict(page), "components": shown}


def content(page: Page) -> dict[str, Any]:
    """Treść podmieniana przez zapis szkicu."""
    return {
        "name": page.name,
        "description": page.description,
        "parent_id": page.parent_id,
        "in_menu": page.in_menu,
        "components": page.components,
    }


def to_dict(page: Page) -> dict[str, Any]:
    return {
        "id": page.id,
        "name": page.name,
        "description": page.description,
        "folder_id": page.folder_id,
        "parent_id": page.parent_id,
        "in_menu": page.in_menu,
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
    d["component_count"] = sum(c.get("type") != "style" for c in page.published_components or [])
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


async def _check_refs(
    s: AsyncSession, spec: PageSpec, actor: Principal, before: Page | None = None
) -> None:
    """Obiekty, pola, układy rekordu i agenci, do których odwołują się komponenty, muszą istnieć. Agenta czatu musi
    widzieć zapisujący (oglądający rozmawiają z nim dzięki udostępnieniu strony)."""
    issues: list[Issue] = []
    cache: dict[str, set[str] | None] = {}
    old = [*(before.components or []), *(before.published_components or [])] if before else []
    await objects.access.ensure_usable_refs(
        s, actor, [c.model_dump() for c in spec.components], "components", old
    )
    kept = {
        (c.get("addon_id", ""), c.get("block", ""), c.get("item_id", ""))
        for c in old
        if c.get("type") == "addon"
    }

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
        if c.open_page_id and await s.get(Page, c.open_page_id) is None:
            issues.append(
                Issue(
                    "pages.page_missing",
                    "Strona, którą otwiera ten element, już nie istnieje.",
                    f"components.{i}.open_page_id",
                )
            )
        for n, item in enumerate(c.items):
            if item.link.startswith(PAGE_PREFIX) and not await s.get(
                Page, item.link.removeprefix(PAGE_PREFIX)
            ):
                issues.append(
                    Issue(
                        "pages.page_missing",
                        "Strona, do której prowadzi link, już nie istnieje.",
                        f"components.{i}.items.{n}.link",
                    )
                )
        if c.process_id and (problem := await _process_problem(s, actor, c)):
            issues.append(Issue(problem[0], problem[1], f"components.{i}.process_id"))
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
        if c.type == "addon" and (message := await addon_blocks.problem(s, actor, c, kept)):
            issues.append(Issue("pages.addon_missing", message, f"components.{i}.item_id"))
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
        if c.object_id and (problem := await _field_kind_problem(s, c)):
            issues.append(Issue("pages.field_kind", problem[1], f"components.{i}.{problem[0]}"))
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
                ("title_field", c.title_field),
                ("media_field", c.media_field),
                *((f"prefill.{n}.field", p.field) for n, p in enumerate(c.prefill)),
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


async def _field_kind_problem(s: AsyncSession, c: Component) -> tuple[str, str] | None:
    """Galeria, kalendarz i kanban potrzebują pól właściwego rodzaju (zdjęcie, data, wybór)."""
    wanted: list[tuple[str, str, tuple[str, ...], str]] = []
    if c.type == "calendar":
        wanted = [
            ("start_field", c.start_field, ("date",), "Początek musi być polem daty."),
            ("end_field", c.end_field, ("date",), "Koniec musi być polem daty."),
        ]
    elif c.type == "kanban":
        wanted = [("group_by", c.group_by, ("choice",), "Kolumny robi się z pola wyboru.")]
    elif c.type == "gallery":
        wanted = [
            ("media_field", c.media_field, ("file",), "Zdjęcie albo film to pole typu plik."),
            (
                "group_by",
                c.group_by if c.gallery_view == "rows" else "",
                ("choice", "reference"),
                "Rzędy robi się z pola wyboru albo odwołania.",
            ),
        ]
    if not wanted:
        return None
    obj = await s.get(objects.ObjectDef, c.object_id)
    if obj is None:
        return None
    types = {f["key"]: f["type"] for f in objects.to_dict(obj)["fields"]}
    for path, key, kinds, message in wanted:
        if key and key in types and types[key] not in kinds:
            return path, message
    return None


async def _process_problem(
    s: AsyncSession, actor: Principal, c: Component
) -> tuple[str, str] | None:
    """Proces przycisku: zapisujący musi go widzieć i móc uruchamiać, bo udostępnienie strony daje to oglądającym."""
    if not actor.can(identity.Permission.PROCESS_RUN):
        return "pages.process_forbidden", "Nie masz prawa uruchamiania procesów."
    try:
        process = await processes.get_for(s, actor, c.process_id)
        spec = await processes.published_spec(s, process)
    except NotFound:
        return "pages.process_missing", "Proces nie istnieje albo nie masz do niego dostępu."
    except DomainError:
        return "pages.process_unpublished", "Najpierw opublikuj ten proces."
    if spec.trigger.kind in ("process", "event"):
        return "pages.process_start", "Tego procesu nie da się uruchomić przyciskiem."
    known = {f.key for f in spec.inputs.input_fields()}
    if any(i.key not in known for i in c.process_inputs):
        return "pages.process_input", "Proces nie ma już parametru, który ustawiono w przycisku."
    return None


async def _check_parent(s: AsyncSession, parent_id: str | None, page_id: str | None) -> None:
    """Strona nadrzędna istnieje, nie tworzy pętli i nie zagłębia podstron za bardzo."""

    def bad(message: str) -> ValidationFailed:
        return ValidationFailed(
            "Popraw stronę nadrzędną.", [Issue("pages.parent", message, "parent_id")]
        )

    if not parent_id:
        return
    parents = dict((await s.execute(select(Page.id, Page.parent_id))).all())
    if parent_id not in parents:
        raise bad("Strona nadrzędna już nie istnieje.")
    above = 0
    current: str | None = parent_id
    while current is not None:
        if current == page_id:
            raise bad("Strona nie może być podstroną samej siebie ani swojej podstrony.")
        above += 1
        if above >= MAX_DEPTH:
            break
        current = parents.get(current)

    def below(node: str, level: int) -> int:
        if level >= MAX_DEPTH:
            return level
        return max((below(k, level + 1) for k, v in parents.items() if v == node), default=level)

    if above + (below(page_id, 0) if page_id else 0) >= MAX_DEPTH:
        raise bad(f"Najwyżej {MAX_DEPTH} poziomów podstron.")


async def navigation(
    s: AsyncSession, actor: Principal | None, page: Page, only: set[str] | None = None
) -> dict[str, Any]:
    """Ścieżka powrotu, menu i strony otwierane przez komponenty: tylko te, które oglądający może zobaczyć."""
    rows = {r.id: r for r in await s.scalars(select(Page).order_by(func.lower(Page.name)))}
    visible: dict[str, bool] = {}

    async def shown(page_id: str) -> bool:
        if page_id not in visible:
            row = rows.get(page_id)
            seen_by_actor = row is not None and (
                page_id in only
                if only is not None
                else actor is not None and await can_view(s, actor, row)
            )
            visible[page_id] = (
                row is not None
                and (row.published_components is not None or row.id == page.id)
                and seen_by_actor
            )
        return visible[page_id]

    def item(row: Page) -> dict[str, Any]:
        return {"id": row.id, "name": row.name, "current": row.id == page.id}

    crumbs: list[dict[str, Any]] = []
    seen = {page.id}
    current = page.parent_id
    while current and current in rows and current not in seen:
        seen.add(current)
        if await shown(current):
            crumbs.insert(0, {"id": current, "name": rows[current].name})
        current = rows[current].parent_id

    async def children(parent_id: str) -> list[Page]:
        return [
            r for r in rows.values() if r.parent_id == parent_id and r.in_menu and await shown(r.id)
        ]

    # strona z podstronami pokazuje siebie i podstrony, podstrona pokazuje rodzica i rodzeństwo
    root: Page | None = page
    under = await children(page.id)
    if not under:
        root = rows.get(page.parent_id or "")
        under = await children(root.id) if root is not None and await shown(root.id) else []
    menu = [item(root), *map(item, under)] if root is not None and under else []
    targets = {}
    for c in page.published_components or []:
        linked = [str(c.get("open_page_id") or "")] + [
            str(i.get("link", "")).removeprefix(PAGE_PREFIX)
            for i in c.get("items") or []
            if str(i.get("link", "")).startswith(PAGE_PREFIX)
        ]
        for target in linked:
            if target and await shown(target):
                targets[target] = rows[target].name
    return {"crumbs": crumbs, "menu": menu, "targets": targets}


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
    await _check_parent(s, spec.parent_id, None)
    await _check_refs(s, spec, actor)
    page = Page(
        name=spec.name,
        description=spec.description,
        parent_id=spec.parent_id or None,
        in_menu=spec.in_menu,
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
    await _check_parent(s, spec.parent_id, page.id)
    await _check_refs(s, spec, actor, page)
    components = [c.model_dump() for c in spec.components]
    changed = components != page.components
    if changed:
        page.components = components
    page.name, page.description = spec.name, spec.description
    page.parent_id, page.in_menu = spec.parent_id or None, spec.in_menu
    await s.flush()
    _audit(s, actor, "page.update", page, changed_components=changed)
    return page


async def publish(s: AsyncSession, actor: Principal, page_id: str, note: str = "") -> Page:
    page = await get(s, page_id)
    await _check_refs(s, to_spec(page, draft=True), actor, page)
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


#: porty wołane po usunięciu strony (usługa „Strona” z A19), wpina je ``app.wiring``
DELETE_HOOKS: list[Callable[[AsyncSession, str], Awaitable[None]]] = []


async def delete(s: AsyncSession, actor: Principal, page_id: str) -> None:
    page = await get(s, page_id)
    _audit(s, actor, "page.delete", page)
    # podstrony zostają jako samodzielne strony
    for child in await s.scalars(select(Page).where(Page.parent_id == page.id)):
        child.parent_id = None
    await s.execute(sql_delete(PagePublication).where(PagePublication.page_id == page.id))
    await s.delete(page)
    for hook in DELETE_HOOKS:
        await hook(s, page.id)


# ---------------------------------------------------------------------------- style


def _own_style(components: list[dict[str, Any]] | None) -> tuple[str, bool]:
    """CSS i dziedziczenie z elementu „Style”. Bez elementu strona dziedziczy po nadrzędnej."""
    for c in components or []:
        if c.get("type") == "style":
            return str(c.get("css") or ""), c.get("style_inherit") is not False
    return "", True


async def inherited_css(s: AsyncSession, parent_id: str | None, skip: str = "") -> str:
    """Opublikowane style strony nadrzędnej i jej przodków (od najdalszego), dopóki dziedziczą."""
    chain: list[str] = []
    seen = {skip}
    while parent_id and parent_id not in seen and len(seen) <= MAX_DEPTH:
        seen.add(parent_id)
        parent = await s.get(Page, parent_id)
        if parent is None:
            break
        css, inherit = _own_style(parent.published_components)
        chain.insert(0, css)
        parent_id = parent.parent_id if inherit else None
    return "\n".join(x for x in chain if x)


def scoped_css(css: str, scope: str) -> str:
    """CSS gotowy do wstawienia w stronę: oczyszczony jeszcze raz i zawężony do jej kontenera."""
    try:
        return style.clean(css, scope, max_length=style.MAX_CSS * (MAX_DEPTH + 1)).css
    except ValueError:
        return ""


async def page_css(s: AsyncSession, page: Page) -> str:
    """Style opublikowanej strony razem z dziedziczonymi."""
    own, inherit = _own_style(page.published_components)
    above = await inherited_css(s, page.parent_id, page.id) if inherit else ""
    return scoped_css("\n".join(x for x in (above, own) if x), page.id)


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


def linked_processes(page: Page) -> set[str]:
    """Procesy przycisków szkicu i wersji opublikowanej (do sprawdzania zależności przy usuwaniu)."""
    used = [*(page.components or []), *(page.published_components or [])]
    return {str(c["process_id"]) for c in used if c.get("process_id")}


async def hidden_objects(s: AsyncSession, page: Page, actor: Principal | None) -> frozenset[str]:
    """Obiekty, których danych ta strona nie pokaże. Strona deleguje odczyt prawami autora, więc autor musi je
    widzieć. Kto ogląda ją tylko dzięki ``object.manage`` (nie jest autorem ani odbiorcą), sam też musi."""
    owner = await objects.access.principal(s, page.owner_id)
    hidden = await objects.access.hidden_from(s, owner)
    if actor is not None and page.owner_id != actor.user_id:
        shared = await shares_of(s, page.id)
        audience = actor.user_id in shared["users"] or bool(set(actor.roles) & set(shared["roles"]))
        if not audience:
            hidden |= await objects.access.hidden_from(s, actor)
    return hidden


def ensure_shown(component: Any, hidden: frozenset[str]) -> None:
    if hidden and objects.access.referenced(component) & hidden:
        raise DomainError(
            "pages.object_private",
            "Ten element korzysta z obiektu prywatnego dla innej osoby. Poproś właściciela obiektu o udostępnienie.",
            status_code=403,
        )


async def guard_component(
    s: AsyncSession, actor: Principal, page_id: str, component_id: str
) -> None:
    """Przed pracą elementu strony: dostęp do strony i do obiektów, z których element korzysta."""
    page = await view_for(s, actor, page_id)
    hidden = await hidden_objects(s, page, actor)
    objects.records.HIDDEN_OBJECTS.set(hidden)
    for c in [*(page.components or []), *(page.published_components or [])]:
        if c.get("id") == component_id:
            ensure_shown(c, hidden)


async def view_for(s: AsyncSession, actor: Principal, page_id: str) -> Page:
    """Strona do oglądania; brak dostępu wygląda jak brak strony (nie zdradza, że istnieje)."""
    page = await get(s, page_id)
    if not await can_view(s, actor, page):
        raise NotFound("strona", page_id)
    if page.published_components is None and not _can_manage(actor):
        raise NotFound("strona", page_id)  # nieopublikowana jest widoczna tylko dla edytujących
    return page


async def list_visible(
    s: AsyncSession,
    actor: Principal,
    q: str = "",
    limit: int = 50,
    offset: int = 0,
    ids: list[str] | None = None,
    exclude: list[str] | None = None,
) -> tuple[list[Page], int]:
    rows = list(await s.scalars(select(Page).order_by(func.lower(Page.name))))
    if q:
        rows = [r for r in rows if contains(r.name, q)]
    if ids is not None:
        rows = [r for r in rows if r.id in set(ids)]
    if exclude:
        rows = [r for r in rows if r.id not in set(exclude)]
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
