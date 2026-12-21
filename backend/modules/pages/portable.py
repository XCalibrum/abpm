# SPDX-License-Identifier: LicenseRef-ABPM
"""Eksport i import stron (``abpm.page/1``).

W pliku obiekty są wskazane kluczem (``object_key``), a agenci czatu nazwą (``agent_name``), a nie id, więc strona
przenosi się między instalacjami.
"""

from __future__ import annotations

from typing import Any

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import Issue, ValidationFailed
from modules import agents, objects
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
    for c in spec["components"]:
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
    body = {k: v for k, v in payload.items() if k != "format"}
    for i, c in enumerate(body.get("components", [])):
        if not isinstance(c, dict):
            continue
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
