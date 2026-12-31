# SPDX-License-Identifier: LicenseRef-ABPM
"""Eksport i import stron (``abpm.page/1``).

W pliku obiekty są wskazane kluczem (``object_key``), agenci czatu i procesy przycisków nazwą (``agent_name``,
``process_name``), a strony (nadrzędna i otwierane kliknięciem) tylko nazwą (``parent_name``, ``open_page_name``),
więc strona przenosi się między instalacjami. Strony mogą wskazywać na siebie nawzajem, dlatego brakująca strona nie
zatrzymuje importu: odwołanie zostaje puste, a import wielu stron naraz uzupełnia je na końcu (``link_imported``).
"""

from __future__ import annotations

import base64
import copy
from typing import Any

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import Issue, NotFound, ValidationFailed
from modules import agents, files, identity, objects, processes
from modules.identity import Principal
from modules.pages import service
from modules.pages.models import Page
from modules.pages.spec import PAGE_PREFIX, PageSpec

FORMAT = "abpm.page/1"
#: w pliku link pozycji wskazuje stronę nazwą (identyfikatory są inne w każdej instalacji)
PAGE_NAME = "page-name:"
MAX_IMAGES = 100


async def _keys_by_id(s: AsyncSession) -> dict[str, str]:
    return {o.id: o.key for o in await s.scalars(select(objects.ObjectDef))}


async def export_page(s: AsyncSession, page: Page) -> dict[str, Any]:
    keys = await _keys_by_id(s)
    names = {a.id: a.name for a in await s.scalars(select(agents.Agent))}
    spec = service.to_spec(page).model_dump()
    pages = dict((await s.execute(select(Page.id, Page.name))).all())
    if parent := spec.pop("parent_id", None):
        spec["parent_name"] = pages.get(parent, "")
    runs = {p.id: p.name for p in await s.scalars(select(processes.Process))}
    for c in spec["components"]:
        if target := c.pop("open_page_id", ""):
            c["open_page_name"] = pages.get(target, "")
        for item in c.get("items") or []:
            if item["link"].startswith(PAGE_PREFIX):
                item["link"] = PAGE_NAME + pages.get(item["link"].removeprefix(PAGE_PREFIX), "")
        if c.get("process_id"):
            c["process_name"] = runs.get(c["process_id"], "")
        c["item_id"] = ""  # element dodatku istnieje tylko w tej instalacji
        if c.get("agent_id"):
            c["agent_name"] = names.get(c["agent_id"], "")
        if c.get("object_id"):
            c["object_key"] = keys.get(c["object_id"], "")
        for rel in c.get("related", []):
            rel["object_key"] = keys.get(rel["object_id"], "")
    out: dict[str, Any] = {"format": FORMAT, **spec}
    used: set[str] = set()
    for component in service.to_spec(page).components:
        used |= component.image_ids()
    if used:
        out["images"] = {i: data for i in sorted(used) if (data := await _packed(s, i))}
    return out


async def _packed(s: AsyncSession, image_id: str) -> dict[str, str] | None:
    """Zdjęcie z biblioteki w pliku strony, żeby wizytówka przeniosła się razem z obrazkami."""
    try:
        row = await files.images.get(s, image_id)
    except NotFound:
        return None
    await s.refresh(row, ["data"])
    return {"name": row.name, "data": base64.b64encode(row.data).decode("ascii")}


async def _unpack_images(s: AsyncSession, actor: Principal, body: dict[str, Any]) -> None:
    """Wgrywa do biblioteki zdjęcia z pliku (takie same już obecne wykorzystuje) i podmienia identyfikatory."""
    packed = body.pop("images", None)
    if not isinstance(packed, dict):
        return
    ids: dict[str, str] = {}
    for old, image in list(packed.items())[:MAX_IMAGES]:
        try:
            data = base64.b64decode(str(image["data"]), validate=True)
        except (KeyError, TypeError, ValueError):
            raise ValidationFailed(
                "Popraw plik importu.",
                [Issue("pages.bad_image", "Zdjęcie w pliku jest uszkodzone.", "images")],
            ) from None
        same = await s.scalars(
            select(files.ImageLibraryItem).where(files.ImageLibraryItem.size == len(data))
        )
        found = None
        for row in same:
            await s.refresh(row, ["data"])
            if row.data == data:
                found = row
                break
        if found is None:
            found = await files.images.add(s, data, str(image.get("name", "")), actor.user_id)
        ids[str(old)] = found.id
    for c in body.get("components") or []:
        if not isinstance(c, dict):
            continue
        for holder in [c, *(i for i in c.get("items") or [] if isinstance(i, dict))]:
            if holder.get("image_id") in ids:
                holder["image_id"] = ids[holder["image_id"]]


async def import_page(s: AsyncSession, actor: Principal, payload: dict[str, Any]) -> Page:
    """Tworzy stronę z pliku, odnajdując obiekty po kluczu. Brakujące obiekty = lista do zaimportowania wcześniej."""
    if payload.get("format") != FORMAT:
        raise ValidationFailed(
            "Popraw plik importu.",
            [Issue("pages.bad_format", f"Oczekiwano formatu {FORMAT}.", "format")],
        )
    ids = await objects.ids_by_key(s)
    by_name = {a.name: a.id for a in await agents.list_agents(s, actor)}
    issues: list[Issue] = []
    # kopia: plik czyta jeszcze ``link_imported``
    body = copy.deepcopy({k: v for k, v in payload.items() if k != "format"})
    await _unpack_images(s, actor, body)
    pages = dict((await s.execute(select(Page.name, Page.id))).all())
    if parent := body.pop("parent_name", None):
        body["parent_id"] = pages.get(str(parent))
    runs: dict[str, str] | None = None
    for i, c in enumerate(body.get("components", [])):
        if not isinstance(c, dict):
            continue
        if target := c.pop("open_page_name", None):
            c["open_page_id"] = pages.get(str(target), "")
        for item in c.get("items") or []:
            link = str(item.get("link", "")) if isinstance(item, dict) else ""
            if link.startswith(PAGE_NAME):
                target = pages.get(link.removeprefix(PAGE_NAME))
                item["link"] = PAGE_PREFIX + target if target else ""
        process_name = c.pop("process_name", None)
        if process_name is not None:
            if runs is None:
                runs = {
                    p.name: p.id
                    for p in await processes.list_processes(s)
                    if identity.access.can_view(actor, p.owner_id, p.visibility, p.id)
                }
            if process_name in runs:
                c["process_id"] = runs[process_name]
            else:
                issues.append(
                    Issue(
                        "pages.process_missing",
                        f"Brakuje procesu „{process_name}”. Utwórz albo zaimportuj go najpierw.",
                        f"components.{i}.process_name",
                    )
                )
        agent_name = c.pop("agent_name", None)
        if agent_name is not None:
            if agent_name in by_name:
                c["agent_id"] = by_name[agent_name]
            else:
                issues.append(
                    Issue(
                        "pages.agent_missing",
                        f"Brakuje agenta „{agent_name}”. Utwórz albo zaimportuj go najpierw.",
                        f"components.{i}.agent_name",
                    )
                )
        refs = [(f"components.{i}", c)] + [
            (f"components.{i}.related.{n}", r)
            for n, r in enumerate(c.get("related", []) or [])
            if isinstance(r, dict)
        ]
        for path, holder in refs:
            key = holder.pop("object_key", None)
            if key is None:
                continue
            if key in ids:
                holder["object_id"] = ids[key]
            else:
                issues.append(
                    Issue(
                        "pages.object_missing",
                        f"Brakuje obiektu „{key}”. Zaimportuj go najpierw.",
                        f"{path}.object_key",
                    )
                )
    if issues:
        raise ValidationFailed("Nie da się zaimportować strony.", issues)
    try:
        spec = PageSpec.model_validate(body)
    except ValidationError as exc:
        raise ValidationFailed(
            "Popraw plik importu.",
            [
                Issue("pages.invalid", str(e["msg"]), ".".join(str(x) for x in e["loc"]))
                for e in exc.errors()
            ],
        ) from None
    return await service.create(s, actor, spec)


async def link_imported(s: AsyncSession, page_id: str, payload: dict[str, Any]) -> None:
    """Uzupełnia w szkicu świeżo zaimportowanej strony odwołania do stron, które powstały później niż ona."""
    page = await service.get(s, page_id)
    pages = dict((await s.execute(select(Page.name, Page.id))).all())
    parent = pages.get(str(payload.get("parent_name") or ""))
    if parent and not page.parent_id and parent != page.id:
        page.parent_id = parent
    targets = {
        str(c.get("id")): pages.get(str(c.get("open_page_name") or ""), "")
        for c in payload.get("components") or []
        if isinstance(c, dict)
    }
    components = [
        {**c, "open_page_id": targets[c["id"]]}
        if targets.get(c["id"]) and not c.get("open_page_id")
        else c
        for c in page.components
    ]
    # linki pozycji do stron, które powstały później, też dopiero teraz mają cel
    links = {
        (str(c.get("id")), str(i.get("id"))): PAGE_PREFIX + found
        for c in payload.get("components") or []
        if isinstance(c, dict)
        for i in c.get("items") or []
        if str(i.get("link", "")).startswith(PAGE_NAME)
        and (found := pages.get(str(i["link"]).removeprefix(PAGE_NAME)))
    }
    components = [
        {
            **c,
            "items": [
                {**i, "link": links.get((c["id"], i["id"]), i["link"])} for i in c.get("items", [])
            ],
        }
        if c.get("items")
        else c
        for c in components
    ]
    if components != page.components:
        page.components = components
    await s.flush()
