# SPDX-License-Identifier: LicenseRef-ABPM
"""Narzędzia Budowniczego: biblioteka zdjęć (dodanie z pliku i lista), do elementu „Grafika” formularzy."""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.errors import DomainError
from modules import files, identity, mcp_gateway
from modules.builder.helpers import actor_for, audit_write, ensure_quota, explain

ADD_IMAGE_TOOL = "builder_add_image"
LIST_IMAGES_TOOL = "builder_list_images"
IMAGE_TOOLS = (ADD_IMAGE_TOOL, LIST_IMAGES_TOOL)


def image_tools(
    sessionmaker: async_sessionmaker[AsyncSession],
) -> dict[str, mcp_gateway.BuiltinTool]:
    async def add_image(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        file_ref = args.get("file")
        fid = files.file_id(file_ref) if file_ref is not None else None
        if not fid:
            raise DomainError("builder.bad_args", 'file to id pliku albo odnośnik {"$file": …}.')
        name = args.get("name")
        async with sessionmaker() as s:
            actor = await actor_for(s, grant, identity.Permission.FORM_USE)
            await ensure_quota(s, grant)
            stored, data = await files.content(s, fid)
            try:
                row = await files.images.add(
                    s,
                    data,
                    name if isinstance(name, str) and name.strip() else stored.name,
                    actor.user_id,
                )
            except DomainError as exc:
                raise explain(exc) from None
            audit_write(s, grant, "builder.image.add", "image", row.id, file_id=fid)
            await s.commit()
            return files.images.describe(row)

    async def list_images(_grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        q = args.get("q")
        limit = args.get("limit")
        async with sessionmaker() as s:
            items, total = await files.images.search(
                s,
                q.strip()[:100] if isinstance(q, str) else "",
                max(1, min(int(limit), 100)) if isinstance(limit, int) else 24,
            )
        return {"items": items, "total": total}

    return {
        ADD_IMAGE_TOOL: mcp_gateway.BuiltinTool(
            name=ADD_IMAGE_TOOL,
            description=(
                "Dodaje zdjęcie do biblioteki zdjęć z pliku PNG, JPEG, WebP albo GIF do 10 MB (np. załącznika rozmowy). "
                "Zwraca id zdjęcia, które trafia do pola image_id elementu formularza typu image (Grafika). "
                "Zdjęcia w bibliotece są zawsze publiczne. Kadr i szerokość ustawia się w polach crop i width elementu."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "file": {
                        "description": 'id pliku albo odnośnik {"$file": {"id": …}}',
                        "type": ["string", "object"],
                    },
                    "name": {
                        "type": "string",
                        "description": "nazwa w bibliotece (domyślnie nazwa pliku)",
                    },
                },
                "required": ["file"],
            },
            handler=add_image,
        ),
        LIST_IMAGES_TOOL: mcp_gateway.BuiltinTool(
            name=LIST_IMAGES_TOOL,
            description="Lista zdjęć z biblioteki (id, nazwa, wymiary), najnowsze pierwsze. q szuka po nazwie.",
            input_schema={
                "type": "object",
                "properties": {"q": {"type": "string"}, "limit": {"type": "integer"}},
            },
            handler=list_images,
            read_only=True,
        ),
    }
