# SPDX-License-Identifier: LicenseRef-ABPM
"""Kiosk i urządzenia: tablet przy salce albo recepcji pokazuje jedną stronę jako aplikację.

Urządzenie widzi dokładnie to, co gość (zgoda z ``publication``), niezależnie od tego, czy link dla wszystkich jest
włączony. Łączy się jednorazowym kodem wymienianym na token w ciasteczku ``HttpOnly``. Dodaje, zmienia i odwołuje
urządzenia wyłącznie człowiek z ``object.manage``: narzędzia agentów tego nie mają.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import secrets
import struct
from datetime import timedelta
from typing import Any

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import utcnow
from app.core.errors import DomainError, Issue, NotFound, ValidationFailed
from modules import audit
from modules.identity import Principal
from modules.pages import publication, service
from modules.pages.models import Page, PageDevice, PageKiosk

#: ciasteczko z tokenem urządzenia, osobne dla każdej aplikacji (``Path=/api/kiosk/<slug>``)
COOKIE = "xbpm_kiosk"
#: przeglądarki skracają dłuższe ciasteczka do 400 dni, odnawiamy je przy każdym wejściu
COOKIE_AGE = 400 * 24 * 3600
CODE_TTL = timedelta(minutes=15)
#: bez znaków mylących się przy przepisywaniu (0/O, 1/I/L)
ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
CODE_LENGTH = 8
MAX_DEVICES = 200
MAX_ICON = 1_000_000
ICON_SIZE = 512
SEEN_EVERY = timedelta(minutes=1)

BAD_CODE = "Ten kod nie działa albo stracił ważność. Poproś o nowy kod."


class DeviceIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=80)
    #: po ilu sekundach bez dotyku wracamy na stronę startową (0 = nie wracamy)
    idle_seconds: int = Field(default=60, ge=0, le=3600)
    refresh_seconds: int = Field(default=60, ge=15, le=3600)


class IconIn(BaseModel):
    #: PNG 512×512 w base64 (przygotowuje go przeglądarka)
    png: str = Field(min_length=1, max_length=MAX_ICON * 2)


def digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def normalize_code(raw: str) -> str:
    return "".join(ch for ch in raw.upper() if ch in ALPHABET)


def pretty(code: str) -> str:
    return f"{code[:4]}-{code[4:]}"


async def kiosk_of(s: AsyncSession, page_id: str) -> PageKiosk:
    """Aplikacja strony (stały, niesekretny adres i ikona). Powstaje przy pierwszym użyciu."""
    row = await s.get(PageKiosk, page_id)
    if row is None:
        row = PageKiosk(page_id=page_id, slug=secrets.token_hex(8))
        s.add(row)
        await s.flush()
    return row


async def by_slug(s: AsyncSession, slug: str) -> tuple[PageKiosk, Page]:
    row = await s.scalar(select(PageKiosk).where(PageKiosk.slug == slug[:32]))
    page = await s.get(Page, row.page_id) if row else None
    if row is None or page is None:
        raise NotFound("strona", "-")
    return row, page


def unpaired() -> DomainError:
    return DomainError(
        "kiosk.unpaired",
        "To urządzenie nie jest połączone. Wpisz kod z XBPM.",
        status_code=401,
    )


async def authenticate(s: AsyncSession, slug: str, token: str) -> tuple[PageDevice, Page]:
    """Urządzenie z tokenem tej aplikacji. Odwołane nie istnieje, więc przestaje działać od razu."""
    _, page = await by_slug(s, slug)
    device = None
    if token:
        device = await s.scalar(
            select(PageDevice).where(
                PageDevice.token_hash == digest(token), PageDevice.page_id == page.id
            )
        )
    if device is None:
        raise unpaired()
    now = utcnow()
    if device.last_seen_at is None or now - device.last_seen_at > SEEN_EVERY:
        device.last_seen_at = now
        await s.commit()
    return device, page


async def _issue_code(s: AsyncSession, device: PageDevice) -> str:
    code = "".join(secrets.choice(ALPHABET) for _ in range(CODE_LENGTH))
    device.code_hash = digest(code)
    device.code_expires_at = utcnow() + CODE_TTL
    await s.flush()
    return code


async def pair(s: AsyncSession, raw: str, ip: str) -> tuple[str, str]:
    """Wymienia kod na token: ``(slug aplikacji, token)``. Kod działa raz, nowy token zastępuje poprzedni."""
    code = normalize_code(raw)
    bad = DomainError("kiosk.bad_code", BAD_CODE, status_code=404)
    if len(code) != CODE_LENGTH:
        raise bad
    device = await s.scalar(select(PageDevice).where(PageDevice.code_hash == digest(code)))
    if device is None or device.code_expires_at is None or device.code_expires_at < utcnow():
        raise bad
    token = secrets.token_urlsafe(32)
    now = utcnow()
    used = await s.execute(
        update(PageDevice)
        .where(PageDevice.id == device.id, PageDevice.code_hash == digest(code))
        .values(
            token_hash=digest(token),
            code_hash=None,
            code_expires_at=None,
            paired_at=now,
            last_seen_at=now,
        )
    )
    if used.rowcount != 1:  # type: ignore[attr-defined]
        raise bad
    kiosk = await kiosk_of(s, device.page_id)
    audit.record(
        s,
        action="page.device_pair",
        actor_type=audit.ActorType.API,
        actor_id=f"device:{device.id}",
        target_type="page",
        target_id=device.page_id,
        data={"device": device.name},
        ip=ip,
    )
    return kiosk.slug, token


def to_dict(device: PageDevice) -> dict[str, Any]:
    pending = bool(device.code_expires_at and device.code_expires_at > utcnow())
    return {
        "id": device.id,
        "name": device.name,
        "idle_seconds": device.idle_seconds,
        "refresh_seconds": device.refresh_seconds,
        "paired": device.token_hash is not None,
        "paired_at": device.paired_at,
        "last_seen_at": device.last_seen_at,
        "code_expires_at": device.code_expires_at if pending else None,
    }


async def _device(s: AsyncSession, page_id: str, device_id: str) -> PageDevice:
    device = await s.get(PageDevice, device_id)
    if device is None or device.page_id != page_id:
        raise NotFound("urządzenie", device_id)
    return device


async def overview(
    s: AsyncSession, page_id: str, q: str, limit: int, offset: int
) -> dict[str, Any]:
    page = await service.get(s, page_id)
    kiosk = await kiosk_of(s, page.id)
    where = [PageDevice.page_id == page.id]
    if q.strip():
        where.append(PageDevice.name.icontains(q.strip(), autoescape=True))
    total = await s.scalar(select(func.count()).select_from(PageDevice).where(*where)) or 0
    rows = await s.scalars(
        select(PageDevice)
        .where(*where)
        .order_by(func.lower(PageDevice.name), PageDevice.id)
        .limit(limit)
        .offset(offset)
    )
    pub = await publication.find(s, page.id)
    return {
        "page": page.name,
        "published": page.published_components is not None,
        #: czy właściciel wybrał cokolwiek do pokazywania (bez tego tablet ma pustą stronę)
        "consent": bool(pub and any((pub.grants or {}).values())),
        "slug": kiosk.slug,
        "icon": icon_version(kiosk),
        "items": [to_dict(d) for d in rows],
        "total": total,
    }


async def get(s: AsyncSession, page_id: str, device_id: str) -> dict[str, Any]:
    device = await _device(s, page_id, device_id)
    kiosk = await kiosk_of(s, page_id)
    return {**to_dict(device), "slug": kiosk.slug}


async def add(s: AsyncSession, actor: Principal, page_id: str, body: DeviceIn) -> dict[str, Any]:
    page = await service.get(s, page_id)
    count = await s.scalar(
        select(func.count()).select_from(PageDevice).where(PageDevice.page_id == page.id)
    )
    if (count or 0) >= MAX_DEVICES:
        raise ValidationFailed(
            "Za dużo urządzeń.",
            [Issue("pages.devices", f"Najwyżej {MAX_DEVICES} urządzeń na stronę.", "name")],
        )
    device = PageDevice(
        page_id=page.id,
        name=_name(body.name),
        idle_seconds=body.idle_seconds,
        refresh_seconds=body.refresh_seconds,
        created_by=actor.user_id,
    )
    s.add(device)
    code = await _issue_code(s, device)
    kiosk = await kiosk_of(s, page.id)
    _audit(s, actor, "page.device_create", page, device=device.name, device_id=device.id)
    return {**to_dict(device), "slug": kiosk.slug, "code": pretty(code)}


def _name(raw: str) -> str:
    name = raw.strip()
    if not name:
        raise ValidationFailed(
            "Popraw dane.", [Issue("pages.device_name", "Wpisz nazwę urządzenia.", "name")]
        )
    return name


async def change(
    s: AsyncSession, actor: Principal, page_id: str, device_id: str, body: DeviceIn
) -> dict[str, Any]:
    page = await service.get(s, page_id)
    device = await _device(s, page_id, device_id)
    device.name = _name(body.name)
    device.idle_seconds, device.refresh_seconds = body.idle_seconds, body.refresh_seconds
    await s.flush()
    _audit(s, actor, "page.device_update", page, device=device.name, device_id=device.id)
    return await get(s, page_id, device_id)


async def new_code(
    s: AsyncSession, actor: Principal, page_id: str, device_id: str
) -> dict[str, Any]:
    """Kod do ponownego połączenia. Dotychczasowy token działa, dopóki ktoś nie użyje kodu."""
    page = await service.get(s, page_id)
    device = await _device(s, page_id, device_id)
    code = await _issue_code(s, device)
    _audit(s, actor, "page.device_code", page, device=device.name, device_id=device.id)
    return {**await get(s, page_id, device_id), "code": pretty(code)}


async def revoke(s: AsyncSession, actor: Principal, page_id: str, device_id: str) -> None:
    page = await service.get(s, page_id)
    device = await _device(s, page_id, device_id)
    await s.delete(device)
    await s.flush()
    _audit(s, actor, "page.device_revoke", page, device=device.name, device_id=device_id)


def icon_version(kiosk: PageKiosk) -> str:
    """Skrót własnej ikony (do adresu z pamięcią podręczną), pusty = ikona XBPM."""
    return kiosk.icon_hash or ""


def _png(raw: str) -> bytes:
    bad = ValidationFailed(
        "Popraw ikonę.",
        [Issue("pages.icon", f"Ikona to obraz PNG {ICON_SIZE}×{ICON_SIZE}, do 1 MB.", "png")],
    )
    try:
        data = base64.b64decode(raw, validate=True)
    except (binascii.Error, ValueError):
        raise bad from None
    header = data[:24]
    if len(data) > MAX_ICON or len(header) < 24 or header[:8] != b"\x89PNG\r\n\x1a\n":
        raise bad
    if header[12:16] != b"IHDR" or struct.unpack(">II", header[16:24]) != (ICON_SIZE, ICON_SIZE):
        raise bad
    return data


async def set_icon(s: AsyncSession, actor: Principal, page_id: str, raw: str | None) -> str:
    page = await service.get(s, page_id)
    kiosk = await kiosk_of(s, page.id)
    data = None if raw is None else _png(raw)
    kiosk.icon = data
    kiosk.icon_hash = None if data is None else hashlib.sha256(data).hexdigest()[:12]
    await s.flush()
    _audit(s, actor, "page.device_icon", page, custom=data is not None)
    return icon_version(kiosk)


async def list_names(s: AsyncSession, page_id: str, limit: int = 50) -> list[dict[str, Any]]:
    """Informacja dla Budowniczego: jakie tablety pokazują stronę (bez kodów i tokenów)."""
    rows = await s.scalars(
        select(PageDevice)
        .where(PageDevice.page_id == page_id)
        .order_by(func.lower(PageDevice.name))
        .limit(limit)
    )
    return [{"name": d.name, "paired": d.token_hash is not None} for d in rows]


def _audit(s: AsyncSession, actor: Principal, action: str, page: Page, **data: Any) -> None:
    audit.record(
        s,
        action=action,
        actor_type=audit.ActorType.USER,
        actor_id=actor.user_id,
        target_type="page",
        target_id=page.id,
        data={"name": page.name, **data},
    )
