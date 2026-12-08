# SPDX-License-Identifier: LicenseRef-ABPM
"""API tożsamości: logowanie, bieżący użytkownik i (dla administratora) użytkownicy z uprawnieniami."""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import utcnow
from app.core.errors import DomainError, NotFound
from app.deps import client_ip, db_session, get_container
from modules import audit
from modules.identity import folders, service, sessions
from modules.identity.deps import COOKIE, current_user, require, session_token
from modules.identity.library import audited_route
from modules.identity.models import Folder, User
from modules.identity.service import Permission, Principal, Role

router = APIRouter(tags=["identity"], route_class=audited_route(Folder))
manage_users = require(Permission.USER_MANAGE)


def _me(p: Principal, auth_enabled: bool) -> dict[str, Any]:
    return {
        "id": p.user_id,
        "username": p.username,
        "display_name": p.display_name,
        "is_technical": p.is_technical,
        "permissions": sorted(p.permissions),
        "roles": sorted(p.roles),
        "auth_enabled": auth_enabled,
    }


@router.get("/me")
async def me(request: Request, p: Principal = Depends(current_user)) -> dict[str, Any]:
    return _me(p, get_container(request).settings.auth_enabled)


@router.get("/me/permissions")
async def my_permissions(p: Principal = Depends(current_user)) -> dict[str, Any]:
    """Role i uprawnienia bieżącego użytkownika (UI pokazuje tylko to, co serwer i tak dopuści)."""
    return {"roles": sorted(p.roles), "permissions": sorted(p.permissions)}


class LoginIn(BaseModel):
    username: str = Field(min_length=1, max_length=80)
    password: str = Field(min_length=1, max_length=200)


class PasswordIn(BaseModel):
    current_password: str = Field(max_length=200)
    new_password: str = Field(min_length=1, max_length=200)


@router.get("/auth/status")
async def auth_status(request: Request) -> dict[str, Any]:
    """Publiczne: czy UI ma pokazać logowanie."""
    return {"auth_enabled": get_container(request).settings.auth_enabled}


@router.post("/auth/login")
async def login(
    body: LoginIn, request: Request, response: Response, s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    settings = get_container(request).settings
    try:
        token, user = await sessions.login(s, settings, body.username, body.password)
    except DomainError as exc:
        audit.record(
            s,
            action="user.login_failed",
            actor_type=audit.ActorType.USER,
            outcome="failure",
            target_type="user",
            data={"username": body.username[:80], "code": exc.code},
            ip=client_ip(request),
        )
        await s.commit()
        raise
    audit.record(
        s,
        action="user.login",
        actor_type=audit.ActorType.USER,
        actor_id=user.id,
        target_type="user",
        target_id=user.id,
        ip=client_ip(request),
    )
    await s.commit()
    response.set_cookie(
        COOKIE,
        token,
        max_age=settings.session_hours * 3600,
        httponly=True,
        samesite="lax",
        secure=settings.env == "prod",
        path="/",
    )
    principal = await service.principal_for(s, user)
    return {**_me(principal, True), "token": token}


@router.post("/auth/logout", status_code=204)
async def logout(
    request: Request, response: Response, s: AsyncSession = Depends(db_session)
) -> None:
    await sessions.logout(s, get_container(request).settings, session_token(request))
    await s.commit()
    response.delete_cookie(COOKIE, path="/")


@router.post("/auth/password", status_code=204)
async def change_password(
    body: PasswordIn,
    request: Request,
    p: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
) -> None:
    user = await _get_user(s, p.user_id)
    settings = get_container(request).settings
    await sessions.change_password(
        s, user, body.current_password, body.new_password, session_token(request), settings
    )
    audit.record(
        s,
        action="user.password_change",
        actor_type=audit.ActorType.USER,
        actor_id=p.user_id,
        target_type="user",
        target_id=p.user_id,
    )
    await s.commit()


class UserIn(BaseModel):
    username: str = Field(min_length=2, max_length=80, pattern=r"^[a-zA-Z0-9._-]+$")
    display_name: str = Field(default="", max_length=160)
    roles: list[Role] = Field(default_factory=lambda: [Role.EXECUTOR])
    password: str | None = Field(default=None, max_length=200)


class RolesIn(BaseModel):
    roles: list[Role]


class UserUpdate(BaseModel):
    display_name: str | None = Field(default=None, max_length=160)
    is_active: bool | None = None
    #: nowy szablon ról (nadpisuje uprawnienia ustawione ręcznie)
    roles: list[Role] | None = None
    #: zestaw uprawnień konta (zastępuje szablon ról)
    permissions: list[str] | None = None


async def _user(s: AsyncSession, u: User) -> dict[str, Any]:
    principal = await service.principal_for(s, u)
    return {
        "id": u.id,
        "username": u.username,
        "display_name": u.display_name,
        "is_active": u.is_active,
        "locked": bool(u.locked_until and u.locked_until > utcnow()),
        "has_password": bool(u.password_hash),
        "roles": sorted(principal.roles),
        "permissions": sorted(principal.permissions),
        "custom_permissions": u.custom_permissions,
    }


def _audit(s: AsyncSession, actor: Principal, action: str, target: User, **data: Any) -> None:
    audit.record(
        s,
        action=action,
        actor_type=audit.ActorType.USER,
        actor_id=actor.user_id,
        target_type="user",
        target_id=target.id,
        data={"username": target.username, **data},
    )


async def _get_user(s: AsyncSession, user_id: str) -> User:
    user = await s.get(User, user_id)
    if user is None:
        raise NotFound("użytkownik", user_id)
    return user


@router.get("/roles")
async def list_roles(_: Principal = Depends(manage_users)) -> dict[str, Any]:
    """Szablony ról z uprawnieniami (administrator nakłada je na konto jednym kliknięciem)."""
    return {
        "items": [
            {"role": r.value, "permissions": sorted(service.ROLE_PERMISSIONS[r])} for r in Role
        ]
    }


@router.get("/permissions")
async def list_permissions(_: Principal = Depends(manage_users)) -> dict[str, Any]:
    return {
        "groups": [
            {"group": g, "permissions": [p.value for p in perms]}
            for g, perms in service.PERMISSION_GROUPS.items()
        ]
    }


@router.get("/users")
async def list_users(
    q: str = "", _: Principal = Depends(manage_users), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    users = [u for u, _roles in await service.list_users(s)]
    needle = q.strip().lower()
    if needle:
        users = [u for u in users if needle in u.username or needle in u.display_name.lower()]
    return {"items": [await _user(s, u) for u in users]}


@router.get("/users/{user_id}")
async def get_user(
    user_id: str, _: Principal = Depends(manage_users), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    return await _user(s, await _get_user(s, user_id))


@router.post("/users", status_code=201)
async def create_user(
    body: UserIn, p: Principal = Depends(manage_users), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    """Bez hasła w ciele konto dostaje hasło tymczasowe (wraca raz w odpowiedzi)."""
    user = await service.create_user(
        s, body.username, body.display_name, [r.value for r in body.roles]
    )
    temp: str | None = None
    if body.password:
        await sessions.set_password(s, user, body.password)
    else:
        temp = await sessions.reset_password(s, user)
    _audit(s, p, "user.create", user, roles=[r.value for r in body.roles])
    await s.commit()
    out = await _user(s, user)
    return {**out, "temporary_password": temp} if temp else out


@router.put("/users/{user_id}/roles")
async def set_roles(
    user_id: str,
    body: RolesIn,
    p: Principal = Depends(manage_users),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    roles = await service.set_roles(s, user_id, [r.value for r in body.roles])
    if user_id != p.user_id:
        await sessions.end_sessions(s, user_id)
    _audit(s, p, "user.update", await _get_user(s, user_id), roles=sorted(roles))
    await s.commit()
    return {"id": user_id, "roles": sorted(roles)}


@router.patch("/users/{user_id}")
async def update_user(
    user_id: str,
    body: UserUpdate,
    p: Principal = Depends(manage_users),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    user = await _get_user(s, user_id)
    changed: list[str] = []
    if body.display_name is not None:
        user.display_name = body.display_name.strip() or user.username
        changed.append("display_name")
    if body.is_active is not None and body.is_active != user.is_active:
        if not body.is_active:
            if user_id == p.user_id:
                raise DomainError(
                    "identity.self_disable", "Nie możesz wyłączyć własnego konta.", status_code=400
                )
            await service.ensure_not_last_admin(s, user_id)
            await sessions.end_sessions(s, user_id)
        user.is_active = body.is_active
        changed.append("is_active")
    if body.roles is not None:
        if user_id == p.user_id and Role.ADMINISTRATOR not in body.roles:
            raise DomainError(
                "identity.self_demote",
                "Nie możesz odebrać sobie roli administratora.",
                status_code=400,
            )
        await service.set_roles(s, user_id, [r.value for r in body.roles])
        changed.append("roles")
    if body.permissions is not None:
        await service.set_permissions(s, user_id, body.permissions)
        changed.append("permissions")
    if {"roles", "permissions"} & set(changed) and user_id != p.user_id:
        await sessions.end_sessions(s, user_id)
    await s.flush()
    _audit(s, p, "user.update", user, fields=changed)
    out = await _user(s, user)
    await s.commit()
    return out


@router.post("/users/{user_id}/unlock", status_code=204)
async def unlock_user(
    user_id: str, p: Principal = Depends(manage_users), s: AsyncSession = Depends(db_session)
) -> None:
    user = await _get_user(s, user_id)
    user.failed_logins = 0
    user.locked_until = None
    _audit(s, p, "user.unlock", user)
    await s.commit()


@router.post("/users/{user_id}/reset-password")
async def reset_password(
    user_id: str, p: Principal = Depends(manage_users), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    """Hasło tymczasowe wraca raz w odpowiedzi i nie trafia do audytu ani logów."""
    if user_id == p.user_id:
        raise DomainError(
            "identity.self_reset", "Własne hasło zmieniasz w profilu.", status_code=400
        )
    user = await _get_user(s, user_id)
    temp = await sessions.reset_password(s, user)
    _audit(s, p, "user.reset_password", user)
    await s.commit()
    return {"temporary_password": temp}


# --- foldery -----------------------------------------------------------------------------------


class FolderIn(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    #: każdy rodzaj zasobów ma własne drzewo folderów
    scope: Literal[
        "agents",
        "processes",
        "skills",
        "knowledge",
        "services",
        "credentials",
        "mcp",
        "triggers",
        "objects",
        "pages",
    ]
    parent_id: str | None = Field(default=None, max_length=36)


class FolderUpdate(BaseModel):
    """Zmiana nazwy i/albo przeniesienie (``parent_id`` albo ``to_root``)."""

    name: str | None = Field(default=None, min_length=1, max_length=60)
    parent_id: str | None = Field(default=None, max_length=36)
    to_root: bool = False


@router.get("/folders")
async def list_folders(
    scope: str | None = None,
    p: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    return {"items": [folders.to_dict(f) for f in await folders.list_for(s, p, scope)]}


@router.post("/folders", status_code=201)
async def create_folder(
    body: FolderIn, p: Principal = Depends(current_user), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    folder = await folders.create(s, p, body.name, body.scope, body.parent_id)
    await s.commit()
    return folders.to_dict(folder)


@router.put("/folders/{folder_id}")
async def update_folder(
    folder_id: str,
    body: FolderUpdate,
    p: Principal = Depends(current_user),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    folder = await folders.update(
        s, p, folder_id, name=body.name, parent_id=body.parent_id, to_root=body.to_root
    )
    await s.commit()
    return folders.to_dict(folder)


@router.delete("/folders/{folder_id}", status_code=204)
async def delete_folder(
    folder_id: str, p: Principal = Depends(current_user), s: AsyncSession = Depends(db_session)
) -> None:
    """Usuwa folder; jego zasoby wracają do katalogu głównego (nic poza folderem nie jest usuwane)."""
    await folders.delete(s, p, folder_id)
    await s.commit()
