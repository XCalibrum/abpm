# SPDX-License-Identifier: LicenseRef-ABPM
"""API poświadczeń. Sekret jest tylko do zapisu — odpowiedzi zawierają wyłącznie metadane."""

from __future__ import annotations

from typing import Any
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, Request
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import Conflict, DomainError
from app.deps import db_session, get_container, page_params
from modules.credentials import Credential, oauth_login, service
from modules.identity import (
    Permission,
    Principal,
    ResourceMeta,
    access,
    audited_route,
    move_to_folder,
)
from modules.identity.deps import require, resource_guard

router = APIRouter(
    prefix="/credentials",
    tags=["credentials"],
    route_class=audited_route(Credential),
    dependencies=[Depends(resource_guard(Credential, "cred_id", "poświadczenie"))],
)
manage = require(Permission.CREDENTIAL_MANAGE)
view = require(Permission.CREDENTIAL_VIEW)


async def _with_usage(
    request: Request, s: AsyncSession, cred: Credential, p: Principal
) -> dict[str, Any]:
    used_by: list[str] = []
    # nazwy miejsc użycia (mogą być prywatne) widzi tylko ten, kto może zmieniać poświadczenie
    if access.can_edit(p, cred.owner_id):
        for check in get_container(request).credential_usage:
            used_by.extend(await check(s, cred.id))
    used_by.sort()
    return {
        **service.to_dict(cred),
        "used_by": used_by,
        "used_to": [getattr(u, "to", None) for u in used_by],
    }


class CredentialIn(BaseModel):
    name: str = Field(max_length=200)
    kind: str = Field(max_length=40)
    secret: dict[str, str] = Field(max_length=10)
    meta: dict[str, str] = Field(default_factory=dict, max_length=10)


class RotateIn(BaseModel):
    secret: dict[str, str] = Field(max_length=10)
    meta: dict[str, str] | None = None
    kind: str | None = Field(default=None, max_length=40)


class RenameIn(BaseModel):
    name: str = Field(max_length=200)


@router.get("")
async def list_credentials(
    request: Request,
    q: str = "",
    kind: str | None = None,
    limit: int = 50,
    offset: int = 0,
    scope: str = "all",
    p: Principal = Depends(view),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    limit, offset = page_params(limit, offset, 100)
    rows, total = await service.search(s, q[:100], kind, limit, offset, actor=p, scope=scope)
    return {"items": [await _with_usage(request, s, c, p) for c in rows], "total": total}


@router.get("/kinds")
async def list_kinds(_: Principal = Depends(view)) -> dict[str, Any]:
    return {
        "items": [
            {
                "kind": k,
                "secret_fields": sorted(v[0]),
                "meta_required": sorted(v[2]),
                "meta_optional": sorted(v[3]),
            }
            for k, v in service.KINDS.items()
        ]
    }


@router.post("", status_code=201)
async def create_credential(
    body: CredentialIn, p: Principal = Depends(manage), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    cred = await service.create(
        s, name=body.name, kind=body.kind, secret=body.secret, meta=body.meta, actor=p
    )
    await s.commit()
    return service.to_dict(cred)


class OAuthStartIn(BaseModel):
    """Logowanie w przeglądarce. ``origin`` to adres, pod którym użytkownik otworzył XBPM."""

    origin: str = Field(max_length=300)
    name: str = Field(default="", max_length=200)
    url: str = Field(default="", max_length=2000)
    scope: str = Field(default="", max_length=2000)
    client_id: str = Field(default="", max_length=1000)
    client_secret: str = Field(default="", max_length=4000)
    authorization_url: str = Field(default="", max_length=2000)
    token_url: str = Field(default="", max_length=2000)
    folder_id: str | None = Field(default=None, max_length=40)


@router.post("/oauth/start")
async def oauth_start(
    body: OAuthStartIn,
    request: Request,
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, str]:
    """Nowe poświadczenie: zwraca adres logowania. Zapis następuje dopiero po powrocie."""
    name = service.clean_name(body.name)
    if await service.name_taken(s, name):
        raise Conflict("credential.exists", "Poświadczenie o tej nazwie już istnieje.")
    url = await get_container(request).oauth_login.start(
        user_id=p.user_id,
        callback=oauth_login.redirect_uri(body.origin),
        url=body.url,
        scope=body.scope,
        client_id=body.client_id.strip(),
        client_secret=body.client_secret.strip(),
        authorization_url=body.authorization_url,
        token_url=body.token_url,
        name=name,
        folder_id=body.folder_id,
    )
    return {"authorize_url": url}


@router.post("/{cred_id}/oauth/start")
async def oauth_reconnect(
    cred_id: str,
    body: OAuthStartIn,
    request: Request,
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, str]:
    """Ponowne logowanie do istniejącego poświadczenia, z tym samym klientem."""
    cred = await service.get(s, cred_id)
    if cred.kind != oauth_login.KIND:
        raise DomainError("credential.kind", "To poświadczenie nie loguje się w przeglądarce.")
    callback = oauth_login.redirect_uri(body.origin)
    secret, meta = service.open_secret(cred), cred.meta
    # klient jest zarejestrowany pod tym adresem (szablon z pliku nie ma jeszcze klienta, podaje go formularz)
    same = bool(secret) and meta.get("redirect_uri") == callback
    given_id, given_secret = body.client_id.strip(), body.client_secret.strip()
    # klient podany w formularzu zastępuje zapisanego (inny identyfikator albo nowy sekret), adresy zostają
    replaced = bool(secret) and bool(given_id or given_secret)
    client_id = given_id or (secret.get("client_id", "") if same or replaced else "")
    client_secret = given_secret or (
        secret.get("client_secret", "") if same and not given_id else ""
    )
    keep_urls = same or replaced or not secret
    url = await get_container(request).oauth_login.start(
        user_id=p.user_id,
        callback=callback,
        url=meta.get("resource_url") or meta["token_url"],
        scope=meta.get("scope", ""),
        client_id=client_id if secret else given_id,
        client_secret=client_secret if secret else given_secret,
        client_auth=meta.get("client_auth", "") if keep_urls else "",
        authorization_url=meta.get("authorization_url", "") if keep_urls else "",
        token_url=meta["token_url"] if keep_urls else "",
        credential_id=cred.id,
    )
    return {"authorize_url": url}


@router.get("/oauth/callback")
async def oauth_callback(
    request: Request,
    state: str = "",
    code: str = "",
    error: str = "",
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> RedirectResponse:
    """Powrót z serwera logowania: wymiana kodu, zapis, przejście na ekran poświadczenia."""
    login = get_container(request).oauth_login
    pending = login.take(state, p.user_id)
    target = "/config/credentials/new"

    def back(path: str, **query: str) -> RedirectResponse:
        return RedirectResponse(f"{path}?{urlencode(query)}", status_code=303)

    if pending is None:
        return back(target, oauth="expired")
    if pending.credential_id:
        target = f"/config/credentials/{pending.credential_id}"
    if error or not code:
        return back(target, oauth="denied")
    try:
        secret = await login.exchange(pending, code)
        if pending.credential_id:
            cred = await service.get(s, pending.credential_id)
            if not access.can_edit(p, cred.owner_id):
                return back(target, oauth="denied")
            await service.rotate(s, cred.id, secret, p, pending.meta)
        else:
            cred = await service.create(
                s,
                name=pending.name,
                kind=oauth_login.KIND,
                secret=secret,
                meta=pending.meta,
                actor=p,
            )
            if pending.folder_id:
                await move_to_folder(s, p, cred, ResourceMeta(folder_id=pending.folder_id))
        await s.commit()
    except DomainError:
        await s.rollback()
        return back(target, oauth="failed")
    return back(f"/config/credentials/{cred.id}", oauth="connected")


@router.get("/{cred_id}")
async def get_credential(
    cred_id: str,
    request: Request,
    p: Principal = Depends(view),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    return await _with_usage(request, s, await service.get(s, cred_id), p)


@router.patch("/{cred_id}/meta")
async def credential_meta(
    cred_id: str,
    body: ResourceMeta,
    request: Request,
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Folder poświadczenia (przeciągnięcie kafelka) i widoczność."""
    cred = await service.get(s, cred_id)
    await move_to_folder(s, p, cred, body)
    await s.commit()
    return await _with_usage(request, s, cred, p)


@router.patch("/{cred_id}")
async def rename_credential(
    cred_id: str,
    body: RenameIn,
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    cred = await service.rename(s, cred_id, body.name, p)
    await s.commit()
    return service.to_dict(cred)


@router.post("/{cred_id}/oauth/disconnect")
async def oauth_disconnect(
    cred_id: str,
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    """Odbiera zapisane logowanie (tokeny), zostaje klient i adresy: ponowne logowanie odtworzy dostęp."""
    cred = await service.get(s, cred_id)
    if not access.can_edit(p, cred.owner_id):
        raise DomainError(
            "credential.forbidden", "Nie możesz odłączyć cudzego poświadczenia.", status_code=403
        )
    cred = await service.disconnect(s, cred_id, p)
    await s.commit()
    return service.to_dict(cred)


@router.put("/{cred_id}/secret")
async def rotate_credential(
    cred_id: str,
    body: RotateIn,
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    cred = await service.rotate(s, cred_id, body.secret, p, body.meta, body.kind)
    await s.commit()
    return service.to_dict(cred)


@router.delete("/{cred_id}", status_code=204)
async def delete_credential(
    cred_id: str,
    request: Request,
    p: Principal = Depends(manage),
    s: AsyncSession = Depends(db_session),
) -> None:
    await service.delete(s, cred_id, p, get_container(request).credential_usage)
    await s.commit()
