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
from modules.identity import folders, idp, service, sessions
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
        "source": p.source,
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
    #: true = hasło sprawdza dostawca tożsamości (logowanie domenowe)
    domain: bool = False


class PasswordIn(BaseModel):
    current_password: str = Field(max_length=200)
    new_password: str = Field(min_length=1, max_length=200)


@router.get("/auth/status")
async def auth_status(request: Request, s: AsyncSession = Depends(db_session)) -> dict[str, Any]:
    """Publiczne: czy UI ma pokazać logowanie i czy jest logowanie domenowe (tylko nazwa domeny)."""
    enabled = get_container(request).settings.auth_enabled
    domain = await idp.enabled_domain(s) if enabled else None
    return {"auth_enabled": enabled, **({"domain": domain} if domain else {})}


def _throttle(request: Request) -> idp.Throttle:
    throttle: idp.Throttle | None = getattr(request.app.state, "idp_throttle", None)
    if throttle is None:
        throttle = request.app.state.idp_throttle = idp.Throttle()
    return throttle


async def _domain_login(request: Request, s: AsyncSession, body: LoginIn) -> tuple[str, User]:
    container = get_container(request)
    settings = container.settings
    row = await idp.get_row(s)
    if row is None or not row.enabled:
        raise DomainError("auth.no_domain", "Logowanie domenowe jest wyłączone.", status_code=400)
    cfg = idp.snapshot(row)
    await s.commit()  # nie trzymamy transakcji, gdy czekamy na IdP

    # limit liczony po znormalizowanym loginie: „jan”, „jan@domena” i „DOMENA\jan” to jedna osoba
    throttle, key = _throttle(request), idp.throttle_key(body.username, cfg.domain)
    window = settings.login_lock_minutes * 60
    if throttle.blocked(key, settings.login_max_failures, window):
        raise DomainError(
            "auth.locked",
            f"Za dużo błędnych prób. Spróbuj za {settings.login_lock_minutes} minut.",
            status_code=429,
        )
    # próbę liczymy przed pytaniem do IdP, żeby równoległe żądania nie omijały limitu
    throttle.failure(key, window)
    try:
        found = await idp.authenticate(cfg, body.username, body.password, container.http)
    except idp.BadCredentials:
        raise sessions.AuthRequired(sessions.BAD_LOGIN) from None
    except DomainError:
        throttle.undo(key)  # awaria IdP to nie błędne hasło
        raise
    throttle.clear(key)
    user, created = await idp.provision(s, cfg, found)
    if not user.is_active:
        raise sessions.AuthRequired("Konto jest nieaktywne.")
    if created:
        audit.record(
            s,
            action="user.provision",
            actor_type=audit.ActorType.USER,
            actor_id=user.id,
            target_type="user",
            target_id=user.id,
            data={"username": user.username, "domain": cfg.domain, "role": cfg.default_role},
            ip=client_ip(request),
        )
    return await sessions.start_session(s, settings, user), user


@router.post("/auth/login")
async def login(
    body: LoginIn, request: Request, response: Response, s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    settings = get_container(request).settings
    try:
        if body.domain:
            token, user = await _domain_login(request, s, body)
        else:
            token, user = await sessions.login(s, settings, body.username, body.password)
    except DomainError as exc:
        audit.record(
            s,
            action="user.login_failed",
            actor_type=audit.ActorType.USER,
            outcome="failure",
            target_type="user",
            data={"username": body.username[:80], "code": exc.code, "domain": body.domain},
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
        data={"domain": body.domain},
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


class ProviderIn(BaseModel):
    """Zapis częściowy: tylko przysłane pola. ``client_secret`` pusty usuwa sekret."""

    enabled: bool | None = None
    kind: Literal["ldap", "oidc"] | None = None
    domain: str | None = Field(default=None, max_length=120, pattern=r"^[\w. -]*$")
    default_role: Role | None = None
    url: str | None = Field(default=None, max_length=300)
    user_template: str | None = Field(default=None, max_length=300)
    base_dn: str | None = Field(default=None, max_length=300)
    issuer: str | None = Field(default=None, max_length=300)
    client_id: str | None = Field(default=None, max_length=200)
    client_secret: str | None = Field(default=None, max_length=1000)
    ca_cert: str | None = Field(default=None, max_length=20000)


@router.get("/auth/provider")
async def get_provider(
    _: Principal = Depends(manage_users), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    return idp.to_dict(await idp.get_row(s))


@router.put("/auth/provider")
async def put_provider(
    body: ProviderIn, p: Principal = Depends(manage_users), s: AsyncSession = Depends(db_session)
) -> dict[str, Any]:
    row, changed = await idp.save(s, body.model_dump(mode="json", exclude_none=True))
    audit.record(
        s,
        action="identity_provider.update",
        actor_type=audit.ActorType.USER,
        actor_id=p.user_id,
        target_type="identity_provider",
        target_id=row.id,
        data={"fields": changed, "enabled": row.enabled, "domain": row.domain},
    )
    out = idp.to_dict(row)
    await s.commit()
    return out


@router.post("/auth/provider/test", status_code=204)
async def test_provider(
    request: Request, _: Principal = Depends(manage_users), s: AsyncSession = Depends(db_session)
) -> None:
    row = await idp.get_row(s)
    if row is None:
        raise DomainError(
            "identity.bad_provider", "Najpierw uzupełnij konfigurację.", status_code=422
        )
    cfg = idp.snapshot(row)
    await s.commit()
    await idp.check(cfg, get_container(request).http)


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
        "source": u.auth_source,
        "domain": u.auth_domain,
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
