# SPDX-License-Identifier: LicenseRef-ABPM
"""Własne ikony elementów: mały kwadratowy obraz na kafelek, oryginał i kadr do ponownej edycji.

Element wskazuje para ``(kind, element_id)``, np. ``("agent", "<id>")``. Moduł nie zna rodzajów elementów,
sprawdza tylko format. Obraz przygotowuje przeglądarka (kadrowanie i zmniejszenie w edytorze),
serwer pilnuje typu po bajtach i rozmiaru. SVG nie jest przyjmowane (może zawierać skrypt).
"""

from __future__ import annotations

import json
import re
from collections.abc import Awaitable, Callable
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import Forbidden, Issue, NotFound, ValidationFailed
from modules.files.models import ElementIcon, StoredFile
from modules.identity import Principal, access

#: kto zmienia ikonę elementu: strażnik zna rodzaje elementów i ich właścicieli, więc dopisuje go ``app.wiring``
#: (moduł plików nie zależy od modułów elementów). Zgłasza 404 albo 403, gdy osoba nie może edytować elementu.
IconGuard = Callable[[AsyncSession, Principal, str, str], Awaitable[None]]
GUARDS: list[IconGuard] = []

#: gotowa ikona (np. 128x128 WebP ma kilka KB), ikona z narzędzia bez edytora może być większa
MAX_ICON_BYTES = 256 * 1024
#: oryginał przechowywany do ponownego kadrowania (przeglądarka zmniejsza go przed wysłaniem)
MAX_SOURCE_BYTES = 4 * 1024 * 1024
MAX_CROP_CHARS = 2000

_KIND = re.compile(r"[a-z][a-z_]{1,39}")
_ELEMENT_ID = re.compile(r"[A-Za-z0-9_-]{1,64}")


def sniff_image(data: bytes) -> str | None:
    """Typ obrazu rastrowego rozpoznany po bajtach (nagłówek pliku), ``None`` dla innych danych."""
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    if data.startswith((b"GIF87a", b"GIF89a")):
        return "image/gif"
    return None


def _fail(code: str, message: str, path: str) -> ValidationFailed:
    return ValidationFailed("Nie można zapisać ikony.", [Issue(f"icons.{code}", message, path)])


def check_target(kind: str, element_id: str) -> None:
    if not _KIND.fullmatch(kind) or not _ELEMENT_ID.fullmatch(element_id):
        raise NotFound("ikona", f"{kind}/{element_id}")


async def ensure_can_edit(s: AsyncSession, actor: Principal, kind: str, element_id: str) -> None:
    """Ikonę zmienia ten, kto może edytować element. Bez strażnika tylko administrator."""
    check_target(kind, element_id)
    if not GUARDS:
        if not access.is_admin(actor):
            raise Forbidden()
        return
    for guard in GUARDS:
        await guard(s, actor, kind, element_id)


def _image(data: bytes, limit: int, path: str) -> str:
    if not data:
        raise _fail("empty", "Wybierz obraz.", path)
    if len(data) > limit:
        raise _fail("too_large", f"Obraz może mieć najwyżej {limit // 1024} KB.", path)
    ctype = sniff_image(data)
    if ctype is None:
        raise _fail("not_image", "To nie jest obraz PNG, JPEG, WebP ani GIF.", path)
    return ctype


def _crop(crop: str) -> str:
    if not crop:
        return ""
    if len(crop) > MAX_CROP_CHARS:
        raise _fail("crop", "Kadr jest zbyt długi.", "crop")
    try:
        parsed = json.loads(crop)
    except ValueError:
        raise _fail("crop", "Kadr musi być obiektem JSON.", "crop") from None
    if not isinstance(parsed, dict):
        raise _fail("crop", "Kadr musi być obiektem JSON.", "crop")
    return crop


async def versions(s: AsyncSession, kind: str | None = None) -> dict[str, int]:
    """Mapa ``"kind:id" -> znacznik zmiany`` (do adresu obrazu, który przeglądarka może trzymać w pamięci)."""
    q = select(ElementIcon.kind, ElementIcon.element_id, ElementIcon.updated_at)
    if kind:
        q = q.where(ElementIcon.kind == kind)
    rows = (await s.execute(q)).all()
    return {f"{k}:{i}": int(at.timestamp() * 1000) for k, i, at in rows}


async def save_icon(
    s: AsyncSession,
    kind: str,
    element_id: str,
    icon: bytes,
    *,
    source: bytes = b"",
    crop: str = "",
    updated_by: str = "",
) -> ElementIcon:
    check_target(kind, element_id)
    icon_type = _image(icon, MAX_ICON_BYTES, "icon")
    source_type = _image(source, MAX_SOURCE_BYTES, "source") if source else ""
    crop = _crop(crop)
    row = await s.get(ElementIcon, (kind, element_id))
    if row is None:
        row = ElementIcon(kind=kind, element_id=element_id)
        s.add(row)
    row.content_type = icon_type
    row.data = icon
    row.source_type = source_type
    row.source = source
    row.crop = crop
    row.updated_by = updated_by[:80]
    await s.flush()
    return row


async def set_from_file(
    s: AsyncSession, kind: str, element_id: str, file_id_: str, *, updated_by: str = ""
) -> ElementIcon:
    """Ikona z pliku z magazynu (np. załącznika rozmowy). Plik zostaje też oryginałem do kadrowania."""
    f = await s.get(StoredFile, file_id_)
    if f is None:
        raise NotFound("plik", file_id_)
    await s.refresh(f, ["data"])
    if len(f.data) > MAX_ICON_BYTES:
        raise _fail(
            "too_large",
            f"Plik na ikonę może mieć najwyżej {MAX_ICON_BYTES // 1024} KB. "
            "Większy obraz przytnij w edytorze ikony.",
            "file_id",
        )
    return await save_icon(
        s, kind, element_id, f.data, source=f.data, crop="", updated_by=updated_by
    )


async def _row(s: AsyncSession, kind: str, element_id: str) -> ElementIcon:
    check_target(kind, element_id)
    row = await s.get(ElementIcon, (kind, element_id))
    if row is None:
        raise NotFound("ikona", f"{kind}/{element_id}")
    return row


async def icon_bytes(s: AsyncSession, kind: str, element_id: str) -> tuple[str, bytes]:
    row = await _row(s, kind, element_id)
    await s.refresh(row, ["data"])
    return row.content_type, row.data


async def source_bytes(s: AsyncSession, kind: str, element_id: str) -> tuple[str, bytes]:
    row = await _row(s, kind, element_id)
    await s.refresh(row, ["source"])
    if not row.source:
        await s.refresh(row, ["data"])
        return row.content_type, row.data
    return row.source_type, row.source


async def describe(s: AsyncSession, kind: str, element_id: str) -> dict[str, Any] | None:
    check_target(kind, element_id)
    row = await s.get(ElementIcon, (kind, element_id))
    if row is None:
        return None
    return {
        "kind": row.kind,
        "id": row.element_id,
        "version": int(row.updated_at.timestamp() * 1000),
        "crop": json.loads(row.crop) if row.crop else None,
    }


async def delete_icon(s: AsyncSession, kind: str, element_id: str) -> bool:
    check_target(kind, element_id)
    row = await s.get(ElementIcon, (kind, element_id))
    if row is None:
        return False
    await s.delete(row)
    await s.flush()
    return True
