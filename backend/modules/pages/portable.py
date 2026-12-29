# SPDX-License-Identifier: LicenseRef-ABPM
"""Eksport i import stron (``abpm.page/1``).

W pliku obiekty są wskazane kluczem (``object_key``), agenci czatu i procesy przycisków nazwą (``agent_name``,
``process_name``), a strony (nadrzędna i otwierane kliknięciem) tylko nazwą (``parent_name``, ``open_page_name``),
więc strona przenosi się między instalacjami. Strony mogą wskazywać na siebie nawzajem, dlatego brakująca strona nie
zatrzymuje importu: odwołanie zostaje puste, a import wielu stron naraz uzupełnia je na końcu (``link_imported``).
"""

from __future__ import annotations

import copy
from typing import Any

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import Issue, ValidationFailed
from modules import agents, identity, objects, processes
from modules.identity import Principal
from modules.pages import service
from modules.pages.models import Page
from modules.pages.spec import PageSpec

FORMAT = "abpm.page/1"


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
        if c.get("process_id"):
            c["process_name"] = runs.get(c["process_id"], "")
        if c.get("agent_id"):
            c["agent_name"] = names.get(c["agent_id"], "")
        if c.get("object_id"):
            c["object_key"] = keys.get(c["object_id"], "")
        for rel in c.get("related", []):
            rel["object_key"] = keys.get(rel["object_id"], "")
    return {"format": FORMAT, **spec}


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
    pages = dict((await s.execute(select(Page.name, Page.id))).all())
    if parent := body.pop("parent_name", None):
        body["parent_id"] = pages.get(str(parent))
    runs: dict[str, str] | None = None
    for i, c in enumerate(body.get("components", [])):
        if not isinstance(c, dict):
            continue
        if target := c.pop("open_page_name", None):
            c["open_page_id"] = pages.get(str(target), "")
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
    if components != page.components:
        page.components = components
    await s.flush()
