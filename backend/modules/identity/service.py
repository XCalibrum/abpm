# SPDX-License-Identifier: LicenseRef-ABPM
"""Tożsamość bez logowania (ADR-001 D9): jeden użytkownik „admin” jako ``current_user``.

Włączenie logowania = nowa implementacja ``resolve_principal`` (sesja/token zamiast stuba);
routery i encje (``owner_id``) zostają bez zmian.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field, replace
from enum import StrEnum
from typing import Any

from sqlalchemy import delete, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import Base
from app.core.errors import Conflict, DomainError, Forbidden, NotFound
from modules.identity.models import (
    Folder,
    Foldered,
    ResourceGroupShare,
    ResourceShare,
    RoleDef,
    User,
    UserGroupMember,
    UserPermission,
    UserRole,
)

DEFAULT_USERNAME = "admin"
DEFAULT_DISPLAY_NAME = "Administrator"


class Permission(StrEnum):
    """Uprawnienia ``<zasób>.<akcja>``; moduły dopisują swoje przy dodawaniu endpointów."""

    AUDIT_READ = "audit.read"
    SETTINGS_MANAGE = "settings.manage"
    CREDENTIAL_MANAGE = "credential.manage"
    SERVICE_MANAGE = "service.manage"
    MCP_MANAGE = "mcp.manage"
    AGENT_MANAGE = "agent.manage"
    AGENT_RUN = "agent.run"
    PROCESS_MANAGE = "process.manage"
    PROCESS_PUBLISH = "process.publish"
    PROCESS_RUN = "process.run"
    TASK_WORK = "task.work"
    FORM_USE = "form.use"
    SKILL_MANAGE = "skill.manage"
    USER_MANAGE = "user.manage"
    #: katalog gości i grup oraz ustawienia kodów
    GUEST_MANAGE = "guest.manage"
    OBJECT_MANAGE = "object.manage"
    GUIDE_MANAGE = "guide.manage"
    GUIDE_USE = "guide.use"
    MONITOR_VIEW = "monitor.view"
    PAGE_USE = "page.use"
    #: komendy lokalne uruchamiane przez agentów: tylko administrator (rola z "*")
    COMMAND_MANAGE = "command.manage"
    #: zdolność powłoki (Bash) w skillach agentów: daje wykonanie poleceń na serwerze, tylko administrator
    AGENT_SHELL = "agent.shell"
    #: programy uruchamiane na serwerze (serwery MCP stdio, ścieżki CLI, aktualizacja aplikacji): tylko administrator
    SERVER_EXECUTE = "server.execute"
    #: katalogi serwera jako źródła wiedzy (bez listy ``ABPM_KNOWLEDGE_DIRS``): tylko administrator
    SERVER_FILES = "server.files"
    #: klucz podpisujący tokeny OAuth wydawane przez XBPM: tylko administrator
    SECURITY_KEYS = "security.keys"
    # Podgląd osobno od zmian: ``*.manage`` zawsze obejmuje też ``*.view`` (``Principal.can``), odwrotnie nie.
    SKILL_VIEW = "skill.view"
    SERVICE_VIEW = "service.view"
    MCP_VIEW = "mcp.view"
    CREDENTIAL_VIEW = "credential.view"
    OBJECT_VIEW = "object.view"
    #: rekordy obiektów (konkretne instancje): podgląd i tworzenie/zmiana/usuwanie
    RECORD_VIEW = "record.view"
    RECORD_MANAGE = "record.manage"
    #: usługi wyzwalające (Konfiguracja → Wyzwalacze)
    TRIGGER_VIEW = "trigger.view"
    TRIGGER_MANAGE = "trigger.manage"
    #: współdzielenie paczek: eksport i podgląd, import
    SHARING_VIEW = "sharing.view"
    SHARING_MANAGE = "sharing.manage"
    #: wykorzystanie AI (zużycie, koszty, modele)
    USAGE_VIEW = "usage.view"
    #: biblioteka plików wytworzonych przez agentów: podgląd i pobieranie, zmiany (foldery, usuwanie, udostępnianie)
    LIBRARY_VIEW = "library.view"
    LIBRARY_MANAGE = "library.manage"
    #: piloty (dodatek Pilot): podgląd i naciskanie, tworzenie i zmiany
    REMOTE_VIEW = "remote.view"
    REMOTE_MANAGE = "remote.manage"
    #: rozmowy głosowe (dodatek Talker): podgląd z dziennikiem, tworzenie i zmiany
    TALKER_VIEW = "talker.view"
    TALKER_MANAGE = "talker.manage"
    #: testy wymagań (dodatek Tester): podgląd z wynikami, tworzenie i zmiany, wykonywanie
    TESTER_VIEW = "tester.view"
    TESTER_MANAGE = "tester.manage"
    TESTER_RUN = "tester.run"
    #: dopuszczanie komputerów, na których testy klikają same
    TESTER_MACHINES = "tester.machines"


class Role(StrEnum):
    """Szablony ról. Uprawnienia sprawdza serwer, ukrycie przycisku w UI niczego nie zabezpiecza."""

    EXECUTOR = "executor"
    SKILL_AUTHOR = "skill_author"
    PROCESS_AUTHOR = "process_author"
    AGENT_AUTHOR = "agent_author"
    CONFIGURATOR = "configurator"
    AUDITOR = "auditor"
    ADMINISTRATOR = "administrator"


_RUN = {
    Permission.AGENT_RUN,
    Permission.PROCESS_RUN,
    Permission.TASK_WORK,
    Permission.FORM_USE,
    Permission.GUIDE_USE,
    Permission.PAGE_USE,
    Permission.LIBRARY_VIEW,
    Permission.LIBRARY_MANAGE,
    Permission.REMOTE_VIEW,
}
ROLE_PERMISSIONS: dict[Role, frozenset[str]] = {
    # uruchamia procesy i wykonuje zadania, niczego nie tworzy
    Role.EXECUTOR: frozenset(str(p) for p in _RUN),
    Role.SKILL_AUTHOR: frozenset(str(p) for p in _RUN | {Permission.SKILL_MANAGE}),
    Role.PROCESS_AUTHOR: frozenset(
        str(p)
        for p in _RUN
        | {
            Permission.PROCESS_MANAGE,
            Permission.PROCESS_PUBLISH,
            Permission.AGENT_MANAGE,
            Permission.OBJECT_MANAGE,
            Permission.GUEST_MANAGE,
            Permission.RECORD_MANAGE,
            Permission.GUIDE_MANAGE,
            Permission.SHARING_MANAGE,
            Permission.REMOTE_MANAGE,
            Permission.TALKER_MANAGE,
            Permission.TESTER_MANAGE,
            Permission.TESTER_RUN,
        }
    ),
    Role.AGENT_AUTHOR: frozenset(
        str(p)
        for p in _RUN | {Permission.AGENT_MANAGE, Permission.SKILL_MANAGE, Permission.REMOTE_MANAGE}
    ),
    Role.CONFIGURATOR: frozenset(
        str(p)
        for p in _RUN
        | {
            Permission.SETTINGS_MANAGE,
            Permission.SERVICE_MANAGE,
            Permission.MCP_MANAGE,
            Permission.CREDENTIAL_MANAGE,
            Permission.TRIGGER_MANAGE,
            Permission.GUEST_MANAGE,
            Permission.SHARING_MANAGE,
            Permission.USAGE_VIEW,
            Permission.REMOTE_MANAGE,
        }
    ),
    Role.AUDITOR: frozenset(
        str(p)
        for p in {
            Permission.AUDIT_READ,
            Permission.TASK_WORK,
            Permission.FORM_USE,
            Permission.GUIDE_USE,
            Permission.PAGE_USE,
        }
    ),
    Role.ADMINISTRATOR: frozenset({"*"}),
}

#: katalog uprawnień dla UI administratora: grupa (jak w menu) → uprawnienia (etykiety PL w frontendzie)
PERMISSION_GROUPS: dict[str, tuple[Permission, ...]] = {
    "system": (
        Permission.PROCESS_RUN,
        Permission.PROCESS_MANAGE,
        Permission.PROCESS_PUBLISH,
        Permission.AGENT_RUN,
        Permission.AGENT_MANAGE,
        Permission.TASK_WORK,
        Permission.REMOTE_VIEW,
        Permission.REMOTE_MANAGE,
        Permission.TALKER_VIEW,
        Permission.TALKER_MANAGE,
    ),
    "work": (
        Permission.FORM_USE,
        Permission.PAGE_USE,
        Permission.GUIDE_USE,
        Permission.GUIDE_MANAGE,
        Permission.LIBRARY_VIEW,
        Permission.LIBRARY_MANAGE,
        Permission.TESTER_VIEW,
        Permission.TESTER_MANAGE,
        Permission.TESTER_RUN,
    ),
    "monitoring": (Permission.MONITOR_VIEW, Permission.AUDIT_READ, Permission.USAGE_VIEW),
    "configuration": (
        Permission.SKILL_VIEW,
        Permission.SKILL_MANAGE,
        Permission.SERVICE_VIEW,
        Permission.SERVICE_MANAGE,
        Permission.CREDENTIAL_VIEW,
        Permission.CREDENTIAL_MANAGE,
        Permission.MCP_VIEW,
        Permission.MCP_MANAGE,
        Permission.TRIGGER_VIEW,
        Permission.TRIGGER_MANAGE,
        Permission.GUEST_MANAGE,
        Permission.OBJECT_VIEW,
        Permission.OBJECT_MANAGE,
        Permission.RECORD_VIEW,
        Permission.RECORD_MANAGE,
        Permission.SHARING_VIEW,
        Permission.SHARING_MANAGE,
    ),
    "admin": (
        Permission.SETTINGS_MANAGE,
        Permission.USER_MANAGE,
        Permission.COMMAND_MANAGE,
        Permission.AGENT_SHELL,
        Permission.SERVER_EXECUTE,
        Permission.SERVER_FILES,
        Permission.SECURITY_KEYS,
        Permission.TESTER_MACHINES,
    ),
}


def permissions_for(roles: set[str] | frozenset[str]) -> frozenset[str]:
    """Suma uprawnień ról (nieznane role są ignorowane)."""
    out: set[str] = set()
    for r in roles:
        if r in Role._value2member_map_:
            out |= ROLE_PERMISSIONS[Role(r)]
    return frozenset(out)


@dataclass(frozen=True)
class Principal:
    user_id: str
    username: str
    display_name: str
    is_technical: bool = False
    permissions: frozenset[str] = field(default_factory=frozenset)
    roles: frozenset[str] = field(default_factory=frozenset)
    source: str = "local"
    must_change_password: bool = False
    #: id prywatnych zasobów udostępnionych temu użytkownikowi (``resource_shares``)
    shared_ids: frozenset[str] = field(default_factory=frozenset)
    #: foldery i elementy ukryte przed kontem, bo leżą w cudzym prywatnym folderze
    hidden_ids: frozenset[str] = field(default_factory=frozenset)
    #: grupy użytkowników, do których należy konto (zadania przypisane grupie)
    group_ids: frozenset[str] = field(default_factory=frozenset)

    def can(self, permission: Permission | str) -> bool:
        perm = str(permission)
        if "*" in self.permissions or perm in self.permissions:
            return True
        # zmiana zawsze obejmuje podgląd tego samego zasobu
        return perm.endswith(".view") and f"{perm[:-5]}.manage" in self.permissions

    def require(self, permission: Permission | str) -> None:
        if not self.can(permission):
            raise Forbidden(
                f"Brak uprawnień do tej operacji. Potrzebne uprawnienie „{permission}”, "
                "nadaje je administrator w Użytkownicy."
            )

    @classmethod
    def from_user(
        cls, user: User, permissions: frozenset[str], roles: frozenset[str] = frozenset()
    ) -> Principal:
        return cls(
            roles=roles,
            user_id=user.id,
            username=user.username,
            display_name=user.display_name,
            is_technical=user.is_technical,
            permissions=permissions,
            source=user.auth_source or "local",
            must_change_password=user.must_change_password,
        )


async def ensure_default_user(session: AsyncSession) -> User:
    """Użytkownik stuba; tworzony przy pierwszym użyciu (bez commita — robi to wywołujący)."""
    user = await session.scalar(select(User).where(User.username == DEFAULT_USERNAME))
    if user is None:
        user = User(username=DEFAULT_USERNAME, display_name=DEFAULT_DISPLAY_NAME, is_technical=True)
        session.add(user)
        await session.flush()
    return user


async def roles_of(session: AsyncSession, user_id: str) -> frozenset[str]:
    rows = await session.scalars(select(UserRole.role).where(UserRole.user_id == user_id))
    return frozenset(rows)


async def _role_rows(session: AsyncSession, keys: list[str] | None = None) -> dict[str, RoleDef]:
    stmt = select(RoleDef)
    if keys is not None:
        stmt = stmt.where(RoleDef.key.in_(keys))
    return {r.key: r for r in await session.scalars(stmt)}


async def role_permissions(session: AsyncSession, roles: frozenset[str]) -> frozenset[str]:
    """Suma uprawnień ról z uwzględnieniem ról własnych i zmienionych wbudowanych."""
    rows = await _role_rows(session, list(roles))
    out: set[str] = set()
    for key in roles:
        row = rows.get(key)
        if row is not None and row.deleted:
            continue
        if row is not None and row.permissions is not None:
            out |= set(row.permissions) & KNOWN_PERMISSIONS
        else:
            out |= permissions_for({key})
    return frozenset(out)


async def known_role_keys(session: AsyncSession) -> frozenset[str]:
    rows = await _role_rows(session)
    keys = set(Role._value2member_map_) | set(rows)
    return frozenset(k for k in keys if not (k in rows and rows[k].deleted))


async def permissions_of(
    session: AsyncSession, user: User, roles: frozenset[str]
) -> frozenset[str]:
    """Konto nieaktywne nie ma uprawnień; administrator ma ``*``; reszta: zestaw z konta albo szablony ról."""
    if not user.is_active:
        return frozenset()
    if Role.ADMINISTRATOR.value in roles:
        return frozenset({"*"})
    if user.custom_permissions:
        rows = await session.scalars(
            select(UserPermission.permission).where(UserPermission.user_id == user.id)
        )
        return frozenset(rows)
    return await role_permissions(session, roles)


async def principal_for(session: AsyncSession, user: User) -> Principal:
    roles = await roles_of(session, user.id)
    principal = Principal.from_user(user, await permissions_of(session, user, roles), roles)
    shared: list[str] = list(
        await session.scalars(
            select(ResourceShare.resource_id).where(ResourceShare.user_id == user.id)
        )
    )
    groups = await session.scalars(
        select(UserGroupMember.group_id).where(UserGroupMember.user_id == user.id)
    )
    group_ids = frozenset(groups)
    if group_ids:  # zasoby udostępnione grupom, do których należy konto
        via_groups = await session.scalars(
            select(ResourceGroupShare.resource_id).where(ResourceGroupShare.group_id.in_(group_ids))
        )
        shared.extend(via_groups)
    principal = replace(principal, shared_ids=frozenset(shared), group_ids=group_ids)
    if principal.can("user.manage"):
        return principal
    return replace(principal, hidden_ids=await _hidden_ids(session, principal))


async def _hidden_ids(session: AsyncSession, p: Principal) -> frozenset[str]:
    """Cudze prywatne foldery (bez udostępnienia) z poddrzewami oraz cudze elementy, które w nich leżą."""
    closed = await session.scalar(
        select(Folder.id)
        .where(Folder.visibility != "public", Folder.owner_id != p.user_id)
        .limit(1)
    )
    if closed is None:
        return frozenset()
    rows = {
        r.id: r
        for r in await session.execute(
            select(Folder.id, Folder.parent_id, Folder.owner_id, Folder.visibility)
        )
    }
    hidden: set[str] = set()
    for folder_id, row in rows.items():
        if row.owner_id == p.user_id:
            continue
        current: Any = row
        seen: set[str] = set()
        while current is not None and current.id not in seen:
            seen.add(current.id)
            if (
                current.visibility != "public"
                and current.owner_id != p.user_id
                and current.id not in p.shared_ids
            ):
                hidden.add(folder_id)
                break
            current = rows.get(current.parent_id)
    if not hidden:
        return frozenset()
    items: set[str] = set()
    # zasoby z domieszką ``Foldered`` (agenci, procesy…): moduł nie zna ich z nazwy
    for mapper in list(Base.registry.mappers):
        model: Any = mapper.class_
        if issubclass(model, Foldered) and hasattr(model, "owner_id"):
            items.update(
                await session.scalars(
                    select(model.id).where(model.folder_id.in_(hidden), model.owner_id != p.user_id)
                )
            )
    return frozenset(hidden | items)


async def resolve_principal(session: AsyncSession) -> Principal:
    """Bieżący użytkownik. Stub (auth wyłączone): „admin” z rolą administratora — wszystkie uprawnienia."""
    user = await ensure_default_user(session)
    if Role.ADMINISTRATOR not in await roles_of(session, user.id):
        session.add(UserRole(user_id=user.id, role=Role.ADMINISTRATOR.value))
        await session.flush()
    return await principal_for(session, user)


async def ensure_email_free(session: AsyncSession, email: str, user_id: str | None = None) -> None:
    """E-mail jest loginem, więc nie może należeć do innego konta (także jako jego nazwa)."""
    taken = await session.scalars(
        select(User.id).where(or_(User.email == email, User.username == email))
    )
    if any(found != user_id for found in taken):
        raise Conflict("identity.email_taken", "Ten adres e-mail ma już inne konto.")


async def username_from_email(session: AsyncSession, email: str) -> str:
    """Wolna nazwa użytkownika z części adresu przed ``@``."""
    base = re.sub(r"[^a-z0-9._-]+", "", email.split("@", 1)[0].lower())[:70]
    if len(base) < 2:
        base = f"user.{base}".rstrip(".")
    for candidate in [base, *(f"{base}.{i}" for i in range(2, 1000))]:
        if await session.scalar(select(User.id).where(User.username == candidate)) is None:
            return candidate
    raise Conflict("identity.exists", "Podaj nazwę użytkownika.")


async def create_user(
    session: AsyncSession,
    username: str,
    display_name: str,
    roles: list[str],
    email: str | None = None,
) -> User:
    if email:
        await ensure_email_free(session, email)
    username = username.strip().lower() or await username_from_email(session, email or "")
    if await session.scalar(select(User).where(User.username == username)):
        raise Conflict("identity.exists", "Użytkownik o tej nazwie już istnieje.")
    user = User(username=username, display_name=display_name.strip() or username, email=email)
    session.add(user)
    await session.flush()
    await set_roles(session, user.id, roles)
    return user


KNOWN_PERMISSIONS = frozenset(str(p) for p in Permission)


async def _active_admin_ids(session: AsyncSession, *, excluding: str | None = None) -> set[str]:
    rows = await session.execute(
        select(UserRole.user_id)
        .join(User, User.id == UserRole.user_id)
        .where(UserRole.role == Role.ADMINISTRATOR.value, User.is_active.is_(True))
    )
    return {r[0] for r in rows} - ({excluding} if excluding else set())


async def ensure_not_last_admin(session: AsyncSession, user_id: str) -> None:
    """Nikt nie może zdegradować, wyłączyć ani zablokować jedynego aktywnego administratora."""
    if user_id in await _active_admin_ids(session) and not await _active_admin_ids(
        session, excluding=user_id
    ):
        raise Conflict(
            "identity.last_admin", "To ostatni aktywny administrator. Najpierw wskaż innego."
        )


async def ensure_local_admin_remains(session: AsyncSession, user_id: str) -> None:
    """Przy awarii domeny ktoś musi móc wejść hasłem: zostaje co najmniej jeden taki administrator."""
    admins = await _active_admin_ids(session)
    if user_id not in admins:
        return
    others = await session.scalars(
        select(User.id).where(
            User.id.in_(admins - {user_id}),
            User.auth_source == "local",
            User.password_hash.is_not(None),
        )
    )
    if not list(others):
        raise Conflict(
            "identity.last_local_admin",
            "Zostaw przynajmniej jednego administratora z hasłem w XBPM na wypadek awarii domeny.",
        )


async def set_permissions(
    session: AsyncSession, user_id: str, permissions: list[str]
) -> frozenset[str]:
    """Ustawia zestaw uprawnień konta (zastępuje szablon ról)."""
    unknown = [p for p in permissions if p not in KNOWN_PERMISSIONS]
    if unknown:
        raise DomainError(
            "identity.bad_permission", f"Nieznane uprawnienie: {unknown[0]}.", status_code=422
        )
    user = await session.get(User, user_id)
    if user is None:
        raise NotFound("użytkownik", user_id)
    await session.execute(delete(UserPermission).where(UserPermission.user_id == user_id))
    for p in sorted(set(permissions)):
        session.add(UserPermission(user_id=user_id, permission=p))
    user.custom_permissions = True
    await session.flush()
    return frozenset(permissions)


async def set_role_sync(session: AsyncSession, user_id: str, sync: bool) -> None:
    """Synchronizacja z rolą: włączona kasuje zestaw z konta, wyłączona zapisuje na koncie to, co dają role."""
    user = await session.get(User, user_id)
    if user is None:
        raise NotFound("użytkownik", user_id)
    if sync == (not user.custom_permissions):
        return
    if sync:
        await session.execute(delete(UserPermission).where(UserPermission.user_id == user_id))
        user.custom_permissions = False
        await session.flush()
        return
    held = await role_permissions(session, await roles_of(session, user_id))
    await set_permissions(session, user_id, sorted(held & KNOWN_PERMISSIONS))


async def set_roles(session: AsyncSession, user_id: str, roles: list[str]) -> frozenset[str]:
    """Zastępuje role użytkownika. Nie da się odebrać roli ostatniemu administratorowi."""
    known = await known_role_keys(session)
    unknown = [r for r in roles if r not in known]
    if unknown:
        raise DomainError("identity.bad_role", f"Nieznana rola: {unknown[0]}.", status_code=422)
    user = await session.get(User, user_id)
    if user is None:
        raise NotFound("użytkownik", user_id)
    wanted = set(roles)
    if Role.ADMINISTRATOR.value not in wanted:
        await ensure_not_last_admin(session, user_id)
    await session.execute(delete(UserRole).where(UserRole.user_id == user_id))
    for r in sorted(wanted):
        session.add(UserRole(user_id=user_id, role=r))
    # nowy szablon ról nadpisuje uprawnienia ustawione ręcznie
    await session.execute(delete(UserPermission).where(UserPermission.user_id == user_id))
    user.custom_permissions = False
    await session.flush()
    return frozenset(wanted)
