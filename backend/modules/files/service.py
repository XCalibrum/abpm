# SPDX-License-Identifier: LicenseRef-ABPM
"""Magazyn plików w bazie: zapis bajtów z typem zawartości, odnośnik ``{"$file": {...}}`` dla procesów i rekordów.

Odnośnik zawiera tylko opis (id, nazwa, typ, rozmiar), bajty pobiera się przez ``GET /api/files/{id}``.
Dzięki temu wynik kroku procesu i odpowiedź dla agenta zostają małe.
"""

from __future__ import annotations

import hashlib
import json
import mimetypes
import re
from collections.abc import Awaitable, Callable
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import Issue, NotFound, ValidationFailed
from modules.files.models import StoredFile
from modules.identity import Permission, Principal, access

#: kto poza autorem pliku może go pobrać: moduły, w których plik się pojawia (np. zadanie z formularzem rekordu),
#: dopisują tu sprawdzenie (``app.wiring``), żeby moduł plików nie zależał od nich
FileReader = Callable[[AsyncSession, Principal, str], Awaitable[bool]]
READERS: list[FileReader] = []

MAX_FILE_BYTES = 10 * 1024 * 1024
#: typy pokazywane w przeglądarce (podgląd), reszta tylko do pobrania; SVG celowo poza listą (może zawierać skrypt)
INLINE_TYPES = frozenset(
    {
        "image/png",
        "image/jpeg",
        "image/gif",
        "image/webp",
        "image/bmp",
        "image/avif",
        "application/pdf",
    }
)
#: typy tekstowe: odpowiedź usługi z takim typem zostaje tekstem albo JSON, a nie plikiem
_TEXT_TYPES = ("text/", "application/json", "application/xml", "application/problem+json")
_BINARY_PREFIXES = ("image/", "audio/", "video/", "font/")
_BINARY_TYPES = frozenset(
    {
        "application/pdf",
        "application/octet-stream",
        "application/zip",
        "application/gzip",
        "application/x-gzip",
        "application/x-7z-compressed",
        "application/msword",
        "application/vnd.ms-excel",
    }
)
_UNSAFE_NAME = re.compile(r"[\\/:*?\"<>|\x00-\x1f]+")


def base_type(content_type: str) -> str:
    return content_type.split(";")[0].strip().lower()


def is_binary(content_type: str, data: bytes) -> bool:
    """Czy odpowiedź to plik (obraz, PDF, archiwum), a nie tekst. Bez typu decydują bajty (NUL, zły UTF-8)."""
    ctype = base_type(content_type)
    if ctype == "image/svg+xml":
        return True
    if ctype.startswith(_TEXT_TYPES) or ctype.endswith(("+json", "+xml")):
        return False
    if ctype.startswith(_BINARY_PREFIXES) or ctype in _BINARY_TYPES:
        return True
    if ctype.startswith("application/vnd.openxmlformats"):
        return True
    sample = data[:4096]
    if b"\x00" in sample:
        return True
    try:
        sample.decode("utf-8")
    except UnicodeDecodeError as exc:
        # ucięty znak wielobajtowy na końcu próbki to nadal tekst
        return exc.start < len(sample) - 3
    return False


def safe_name(name: str, content_type: str) -> str:
    """Nazwa pliku bez znaków ścieżki, z rozszerzeniem odpowiadającym typowi."""
    base = name.replace("\\", "/").rsplit("/", 1)[-1]  # sama nazwa, bez katalogów
    clean = _UNSAFE_NAME.sub("_", base).strip(" .") or "plik"
    clean = clean[:200]
    if "." not in clean:
        ext = mimetypes.guess_extension(base_type(content_type)) or ""
        clean += {".jpe": ".jpg", ".jfif": ".jpg"}.get(ext, ext)
    return clean


def ref(f: StoredFile) -> dict[str, Any]:
    return {"id": f.id, "name": f.name, "content_type": f.content_type, "size": f.size}


def file_id(value: Any) -> str | None:
    """Id pliku z wartości: odnośnik ``{"$file": {...}}``, opis ``{"id": ...}`` albo samo id.
    Odnośnik zapisany tekstem JSON (wartość przeszła przez szablon kroku) też jest rozpoznawany."""
    if isinstance(value, str) and value.lstrip().startswith("{"):
        try:
            value = json.loads(value)
        except ValueError:
            return None
    if isinstance(value, dict):
        inner = value.get("$file", value)
        if isinstance(inner, dict) and isinstance(inner.get("id"), str):
            return str(inner["id"])
        return None
    if isinstance(value, str) and re.fullmatch(r"[0-9a-f-]{32,36}", value.strip()):
        return value.strip()
    return None


async def save(
    s: AsyncSession, data: bytes, name: str, content_type: str, *, created_by: str = ""
) -> StoredFile:
    if len(data) > MAX_FILE_BYTES:
        raise ValidationFailed(
            "Plik jest zbyt duży.",
            [
                Issue(
                    "files.too_large",
                    f"Plik może mieć najwyżej {MAX_FILE_BYTES // (1024 * 1024)} MB.",
                    "file",
                )
            ],
        )
    ctype = base_type(content_type) or "application/octet-stream"
    f = StoredFile(
        name=safe_name(name, ctype),
        content_type=ctype[:120],
        size=len(data),
        sha256=hashlib.sha256(data).hexdigest(),
        data=data,
        created_by=created_by[:80],
    )
    s.add(f)
    await s.flush()
    return f


async def get(s: AsyncSession, file_id_: str) -> StoredFile:
    f = await s.get(StoredFile, file_id_)
    if f is None:
        raise NotFound("plik", file_id_)
    return f


async def can_read(s: AsyncSession, actor: Principal, f: StoredFile) -> bool:
    """Plik pobiera autor, administrator, osoba z dostępem do danych obiektów (rekordy z plikami) i ten, komu
    pokazuje go inny moduł (``READERS``). Sam identyfikator pliku nie daje dostępu."""
    if f.created_by == actor.user_id or access.is_admin(actor):
        return True
    if actor.can(Permission.OBJECT_MANAGE):
        return True
    for reader in READERS:
        if await reader(s, actor, f.id):
            return True
    return False


async def content_for(s: AsyncSession, actor: Principal, file_id_: str) -> tuple[StoredFile, bytes]:
    """Bajty pliku dla tej osoby. Plik bez dostępu wygląda jak nieistniejący (404)."""
    f = await get(s, file_id_)
    if not await can_read(s, actor, f):
        raise NotFound("plik", file_id_)
    await s.refresh(f, ["data"])
    return f, f.data


async def content(s: AsyncSession, file_id_: str) -> tuple[StoredFile, bytes]:
    f = await get(s, file_id_)
    await s.refresh(f, ["data"])
    return f, f.data
