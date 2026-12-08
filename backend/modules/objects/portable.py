# SPDX-License-Identifier: LicenseRef-ABPM
"""Eksport i import definicji obiektu jako JSON (bez rekordów). Format ``abpm.object/1``."""

from __future__ import annotations

from typing import Any

from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import Issue, ValidationFailed
from modules.identity import Principal
from modules.objects import service
from modules.objects.models import ObjectDef
from modules.objects.spec import ObjectSpec

FORMAT = "abpm.object/1"


def export_object(obj: ObjectDef) -> dict[str, Any]:
    spec = service.to_spec(obj)
    return {"format": FORMAT, **spec.model_dump(), "key": obj.key}


def parse(payload: dict[str, Any]) -> ObjectSpec:
    if payload.get("format") != FORMAT:
        raise ValidationFailed(
            "Popraw plik importu.",
            [Issue("objects.bad_format", f"Oczekiwano formatu {FORMAT}.", "format")],
        )
    body = {k: v for k, v in payload.items() if k not in ("format", "key")}
    try:
        return ObjectSpec.model_validate(body)
    except ValidationError as exc:
        raise ValidationFailed(
            "Popraw plik importu.",
            [
                Issue("objects.invalid", str(e["msg"]), ".".join(str(x) for x in e["loc"]))
                for e in exc.errors()
            ],
        ) from None


async def import_object(s: AsyncSession, actor: Principal, payload: dict[str, Any]) -> ObjectDef:
    """Tworzy nowy obiekt z pliku. Obiekt o tej samej nazwie już istnieje = konflikt (nic nie nadpisujemy)."""
    return await service.create(s, actor, parse(payload))
