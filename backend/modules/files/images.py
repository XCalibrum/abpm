# SPDX-License-Identifier: LicenseRef-ABPM
"""Biblioteka zdjęć: obrazy wspólne dla formularzy, obiektów i stron, zawsze publiczne.

Zdjęcie ma nazwę, typ po bajtach (PNG, JPEG, WebP, GIF, SVG odrzucane) i wymiary odczytane z nagłówka.
Kadr i rozmiar wyświetlenia nie zmieniają oryginału, trzyma je element, który zdjęcia używa.
"""

from __future__ import annotations

import struct
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import Forbidden, Issue, NotFound, ValidationFailed
from app.core.text import contains
from modules.files.icons import sniff_image
from modules.files.models import ImageLibraryItem
from modules.identity import Principal, access

MAX_IMAGE_BYTES = 10 * 1024 * 1024


def _fail(code: str, message: str, path: str = "file") -> ValidationFailed:
    return ValidationFailed("Nie można zapisać zdjęcia.", [Issue(f"images.{code}", message, path)])


def dimensions(ctype: str, d: bytes) -> tuple[int, int]:
    """Szerokość i wysokość z nagłówka obrazu, ``(0, 0)`` gdy nie da się odczytać."""
    try:
        if ctype == "image/png":
            return struct.unpack(">II", d[16:24])
        if ctype == "image/gif":
            return struct.unpack("<HH", d[6:10])
        if ctype == "image/webp":
            kind = d[12:16]
            if kind == b"VP8X":
                return (
                    1 + int.from_bytes(d[24:27], "little"),
                    1 + int.from_bytes(d[27:30], "little"),
                )
            if kind == b"VP8L":
                bits = int.from_bytes(d[21:25], "little")
                return (bits & 0x3FFF) + 1, ((bits >> 14) & 0x3FFF) + 1
            if kind == b"VP8 ":
                w, h = struct.unpack("<HH", d[26:30])
                return w & 0x3FFF, h & 0x3FFF
        if ctype == "image/jpeg":
            i = 2
            while i + 9 < len(d):
                if d[i] != 0xFF:
                    i += 1
                    continue
                marker = d[i + 1]
                if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:
                    i += 2
                    continue
                if marker in (
                    0xC0,
                    0xC1,
                    0xC2,
                    0xC3,
                    0xC5,
                    0xC6,
                    0xC7,
                    0xC9,
                    0xCA,
                    0xCB,
                    0xCD,
                    0xCE,
                    0xCF,
                ):
                    h, w = struct.unpack(">HH", d[i + 5 : i + 9])
                    return w, h
                i += 2 + struct.unpack(">H", d[i + 2 : i + 4])[0]
    except (struct.error, IndexError):
        pass
    return 0, 0


def describe(row: ImageLibraryItem) -> dict[str, Any]:
    return {
        "id": row.id,
        "name": row.name,
        "content_type": row.content_type,
        "size": row.size,
        "width": row.width,
        "height": row.height,
        "owner": row.owner,
        "created_at": row.created_at.isoformat(),
        "version": int(row.updated_at.timestamp() * 1000),
    }


def _name(name: str, fallback: str = "Zdjęcie") -> str:
    clean = " ".join(name.replace("\x00", "").split())[:200]
    return clean or fallback


async def add(s: AsyncSession, data: bytes, name: str, owner: str) -> ImageLibraryItem:
    if not data:
        raise _fail("empty", "Wybierz zdjęcie.")
    if len(data) > MAX_IMAGE_BYTES:
        raise _fail(
            "too_large", f"Zdjęcie może mieć najwyżej {MAX_IMAGE_BYTES // 1024 // 1024} MB."
        )
    ctype = sniff_image(data)
    if ctype is None:
        raise _fail("not_image", "To nie jest obraz PNG, JPEG, WebP ani GIF.")
    w, h = dimensions(ctype, data)
    stem = name.rsplit(".", 1)[0] if "." in name else name
    row = ImageLibraryItem(
        name=_name(stem),
        content_type=ctype,
        size=len(data),
        width=w,
        height=h,
        data=data,
        owner=owner,
    )
    s.add(row)
    await s.flush()
    return row


async def get(s: AsyncSession, image_id: str) -> ImageLibraryItem:
    row = await s.get(ImageLibraryItem, image_id)
    if row is None:
        raise NotFound("zdjęcie", image_id)
    return row


async def search(
    s: AsyncSession, q: str = "", limit: int = 24, offset: int = 0
) -> tuple[list[dict[str, Any]], int]:
    cond = []
    if q.strip():
        cond.append(contains(ImageLibraryItem.name, q))
    total = (
        await s.execute(select(func.count()).select_from(ImageLibraryItem).where(*cond))
    ).scalar_one()
    rows = (
        (
            await s.execute(
                select(ImageLibraryItem)
                .where(*cond)
                .order_by(ImageLibraryItem.created_at.desc(), ImageLibraryItem.id)
                .limit(limit)
                .offset(offset)
            )
        )
        .scalars()
        .all()
    )
    return [describe(r) for r in rows], total


async def rename(s: AsyncSession, image_id: str, name: str, who: Principal) -> ImageLibraryItem:
    row = await get(s, image_id)
    _check_owner(row, who)
    clean = _name(name, "")
    if not clean:
        raise _fail("name", "Nazwa nie może być pusta.", "name")
    row.name = clean
    await s.flush()
    return row


def _check_owner(row: ImageLibraryItem, who: Principal) -> None:
    if not access.can_edit(who, row.owner):
        raise Forbidden("Zdjęcie może zmienić tylko jego autor albo administrator.")


async def delete(s: AsyncSession, image_id: str, who: Principal) -> None:
    """Usunięcie nie sprawdza użycia: element ze zdjęciem pokaże wtedy puste miejsce z opisem."""
    row = await get(s, image_id)
    _check_owner(row, who)
    await s.delete(row)
    await s.flush()


__all__ = ["MAX_IMAGE_BYTES", "add", "delete", "describe", "dimensions", "get", "rename", "search"]
