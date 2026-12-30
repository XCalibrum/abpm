# SPDX-License-Identifier: LicenseRef-ABPM
"""Usługa „Strona”: link publiczny, zgoda na to, co widzi gość, ramka i urządzenia (``/trigger-services/{id}/…``).

Reguły mieszkają w module ``pages``. Tu tylko dostęp: ``object.manage`` i własność usługi (właściciel albo
administrator), także do odczytu, bo odpowiedź niesie link. Narzędzia agentów tych tras nie mają.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFound
from app.deps import db_session, get_container, page_params
from modules import pages, settings
from modules.identity import Permission, Principal, access, audited_route
from modules.identity.deps import require
from modules.triggers import service
from modules.triggers.models import TriggerService

router = APIRouter(route_class=audited_route(TriggerService))


@dataclass
class Owned:
    actor: Principal
    page_id: str
    s: AsyncSession


async def page_service(
    service_id: str,
    p: Principal = Depends(require(Permission.OBJECT_MANAGE)),
    s: AsyncSession = Depends(db_session),
) -> Owned:
    svc = await service.get(s, service_id)
    access.ensure_edit(p, svc, "usługa wyzwalająca")
    if svc.kind != service.PAGE or not svc.page_id:
        raise NotFound("usługa „Strona”", service_id)
    return Owned(p, svc.page_id, s)


async def _preview(request: Request, own: Owned = Depends(page_service)) -> None:
    request.state.preview = own.page_id
    request.state.preview_actor = own.actor.user_id


#: strona tak, jak zobaczy ją gość, także przed zapisaniem udostępnienia (tylko odczyt)
router.include_router(pages.preview_routes(_preview), prefix="/{service_id}/preview")


async def _package_address(request: Request, s: AsyncSession, external: bool) -> str:
    """Adres XBPM, z którym ma działać paczka. Bez wyboru: most dla linku dostępnego z internetu, adres z Ustawień
    przy włączonym API dla aplikacji zewnętrznych, a pusty napis to adres, pod którym człowiek właśnie pracuje."""
    if external and await settings.get_value(s, settings.BRIDGE_ENABLED):
        url = str(await settings.get_value(s, settings.BRIDGE_URL) or "")
        if url := url or get_container(request).settings.bridge_public_url:
            return url.rstrip("/")
    if await settings.get_value(s, settings.EXT_ENABLED):
        return str(await settings.get_value(s, settings.EXT_WEB_URL) or "").strip().rstrip("/")
    return ""


async def _publication(request: Request, s: AsyncSession, page_id: str) -> dict[str, Any]:
    view = await pages.publication_preview(s, page_id)
    return {
        **view,
        "page_id": page_id,
        "bridge": bool(await settings.get_value(s, settings.BRIDGE_ENABLED)),
        "package_address": await _package_address(request, s, view["external"]),
    }


@router.get("/{service_id}/public")
async def get_publication(request: Request, own: Owned = Depends(page_service)) -> dict[str, Any]:
    """Link publiczny strony i to, co widzi (albo mógłby zobaczyć) gość."""
    return await _publication(request, own.s, own.page_id)


@router.put("/{service_id}/public")
async def put_publication(
    request: Request, body: pages.PublicationIn, own: Owned = Depends(page_service)
) -> dict[str, Any]:
    await pages.save_publication(own.s, own.actor, own.page_id, body)
    await own.s.commit()
    return await _publication(request, own.s, own.page_id)


@router.post("/{service_id}/public/rotate")
async def rotate_publication(
    request: Request, own: Owned = Depends(page_service)
) -> dict[str, Any]:
    await pages.rotate_publication(own.s, own.actor, own.page_id)
    await own.s.commit()
    return await _publication(request, own.s, own.page_id)


@router.get("/{service_id}/devices")
async def list_devices(
    q: str = "", limit: int = 24, offset: int = 0, own: Owned = Depends(page_service)
) -> dict[str, Any]:
    """Urządzenia (tablety) strony i dane jej aplikacji."""
    limit, offset = page_params(limit, offset, 100)
    out = await pages.device_overview(own.s, own.page_id, q[:80], limit, offset)
    await own.s.commit()
    return out


@router.post("/{service_id}/devices", status_code=201)
async def add_device(body: pages.DeviceIn, own: Owned = Depends(page_service)) -> dict[str, Any]:
    """Nowe urządzenie i jednorazowy kod (pokazywany tylko w tej odpowiedzi)."""
    out = await pages.add_device(own.s, own.actor, own.page_id, body)
    await own.s.commit()
    return out


@router.get("/{service_id}/devices/{device_id}")
async def get_device(device_id: str, own: Owned = Depends(page_service)) -> dict[str, Any]:
    out = await pages.get_device(own.s, own.page_id, device_id)
    await own.s.commit()
    return out


@router.put("/{service_id}/devices/{device_id}")
async def change_device(
    device_id: str, body: pages.DeviceIn, own: Owned = Depends(page_service)
) -> dict[str, Any]:
    out = await pages.change_device(own.s, own.actor, own.page_id, device_id, body)
    await own.s.commit()
    return out


@router.post("/{service_id}/devices/{device_id}/code")
async def device_code(device_id: str, own: Owned = Depends(page_service)) -> dict[str, Any]:
    out = await pages.new_device_code(own.s, own.actor, own.page_id, device_id)
    await own.s.commit()
    return out


@router.delete("/{service_id}/devices/{device_id}", status_code=204)
async def revoke_device(device_id: str, own: Owned = Depends(page_service)) -> None:
    """Odwołanie: token przestaje działać od następnego żądania."""
    await pages.revoke_device(own.s, own.actor, own.page_id, device_id)
    await own.s.commit()


@router.put("/{service_id}/app-icon")
async def put_app_icon(body: pages.IconIn, own: Owned = Depends(page_service)) -> dict[str, str]:
    version = await pages.set_app_icon(own.s, own.actor, own.page_id, body.png)
    await own.s.commit()
    return {"icon": version}


@router.delete("/{service_id}/app-icon")
async def delete_app_icon(own: Owned = Depends(page_service)) -> dict[str, str]:
    version = await pages.set_app_icon(own.s, own.actor, own.page_id, None)
    await own.s.commit()
    return {"icon": version}
