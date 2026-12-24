# SPDX-License-Identifier: LicenseRef-ABPM
"""Role jako encje: lista, tworzenie, edycja i usuwanie.

Role wbudowane (``service.Role``) są w kodzie. Tabela ``roles`` trzyma role własne oraz zmiany wbudowanych:
``permissions = None`` oznacza zestaw z kodu (nowe uprawnienia dochodzą same), ``deleted`` usuniętą wbudowaną.
"""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import Conflict, DomainError, Forbidden, NotFound
from modules.identity.models import IdentityProvider, RoleDef, UserRole, new_id
from modules.identity.service import (
    KNOWN_PERMISSIONS,
    PERMISSION_GROUPS,
    ROLE_PERMISSIONS,
    Principal,
    Role,
)

#: administrator ma zawsze wszystko; wykonawca to rola domyślna nowych kont
UNDELETABLE = (Role.ADMINISTRATOR.value, Role.EXECUTOR.value)
#: nazwy wbudowanych dla komunikatów i narzędzi (UI tłumaczy je po kluczu)
BUILTIN_NAMES: dict[str, str] = {
    Role.EXECUTOR.value: "Wykonawca",
    Role.SKILL_AUTHOR.value: "Autor skilli",
    Role.PROCESS_AUTHOR.value: "Autor procesów",
    Role.AGENT_AUTHOR.value: "Autor agentów",
    Role.CONFIGURATOR.value: "Konfigurator",
    Role.AUDITOR.value: "Audytor",
    Role.ADMINISTRATOR.value: "Administrator",
}


@dataclass(frozen=True)
class RoleInfo:
    key: str
    #: pusta nazwa = wbudowana bez własnej nazwy (UI tłumaczy po kluczu)
    name: str
    description: str
    permissions: frozenset[str]
    builtin: bool
    #: wbudowana ze zmienioną nazwą, opisem albo uprawnieniami
    changed: bool = False

    @property
    def label(self) -> str:
        return self.name or BUILTIN_NAMES.get(self.key, self.key)


def _merge(key: str, row: RoleDef | None) -> RoleInfo:
    builtin = key in ROLE_PERMISSIONS
    if row is None:
        return RoleInfo(key, "", "", ROLE_PERMISSIONS[Role(key)], True)
    permissions = (
        ROLE_PERMISSIONS[Role(key)]
        if builtin and row.permissions is None
        else frozenset(row.permissions or ()) & (KNOWN_PERMISSIONS | {"*"})
    )
    return RoleInfo(key, row.name, row.description, permissions, builtin, builtin)


async def list_roles(s: AsyncSession) -> list[RoleInfo]:
    """Wbudowane w kolejności z kodu, potem własne po nazwie."""
    rows = {r.key: r for r in await s.scalars(select(RoleDef))}
    builtin = [
        _merge(r.value, rows.get(r.value))
        for r in Role
        if not (r.value in rows and rows[r.value].deleted)
    ]
    own = [_merge(k, r) for k, r in rows.items() if k not in ROLE_PERMISSIONS and not r.deleted]
    return builtin + sorted(own, key=lambda r: r.name.lower())


async def get_role(s: AsyncSession, key: str) -> RoleInfo:
    row = await s.get(RoleDef, key)
    if (row is None and key not in ROLE_PERMISSIONS) or (row is not None and row.deleted):
        raise NotFound("rola", key)
    return _merge(key, row)


async def user_counts(s: AsyncSession) -> dict[str, int]:
    rows = await s.execute(select(UserRole.role, func.count()).group_by(UserRole.role))
    return {role: count for role, count in rows}


def ensure_can_grant(actor: Principal, permissions: frozenset[str] | set[str]) -> None:
    """Nikt nie nada (ani nie odbierze przez edycję roli) uprawnienia, którego sam nie ma."""
    missing = sorted(p for p in permissions if not actor.can(p))
    if missing:
        raise Forbidden(f"Nie masz uprawnienia {missing[0]}, więc nie możesz go nadać ani zmienić.")


def _clean_permissions(permissions: list[str]) -> list[str]:
    unknown = [p for p in permissions if p not in KNOWN_PERMISSIONS]
    if unknown:
        raise DomainError(
            "identity.bad_permission", f"Nieznane uprawnienie: {unknown[0]}.", status_code=422
        )
    return sorted(set(permissions))


async def _clean_name(s: AsyncSession, name: str, key: str | None = None) -> str:
    name = " ".join(name.split())
    if not name or len(name) > 80:
        raise DomainError("identity.role_name", "Podaj nazwę roli (do 80 znaków).", status_code=422)
    taken = {r.label.lower() for r in await list_roles(s) if r.key != key}
    if name.lower() in taken:
        raise Conflict("identity.role_exists", "Rola o tej nazwie już istnieje.")
    return name


async def _domain_default(s: AsyncSession) -> str | None:
    return await s.scalar(select(IdentityProvider.default_role))


def is_administrative(permissions: frozenset[str] | set[str]) -> bool:
    return "*" in permissions or bool(set(permissions) & set(PERMISSION_GROUPS["admin"]))


async def ensure_domain_default(s: AsyncSession, key: str) -> None:
    """Rola nowych kont domenowych: istnieje i nie daje uprawnień administracyjnych."""
    try:
        role = await get_role(s, key)
    except NotFound:
        raise DomainError("identity.bad_role", f"Nieznana rola: {key}.", status_code=422) from None
    if is_administrative(role.permissions):
        raise DomainError(
            "identity.bad_role",
            "Nowe konta domenowe nie mogą dostać roli z uprawnieniami administracyjnymi.",
            status_code=422,
        )


async def create_role(
    s: AsyncSession, actor: Principal, name: str, description: str, permissions: list[str]
) -> RoleInfo:
    wanted = _clean_permissions(permissions)
    ensure_can_grant(actor, set(wanted))
    row = RoleDef(
        key=new_id(),
        name=await _clean_name(s, name),
        description=description.strip()[:500],
        permissions=wanted,
        deleted=False,
    )
    s.add(row)
    await s.flush()
    return _merge(row.key, row)


async def update_role(
    s: AsyncSession,
    actor: Principal,
    key: str,
    *,
    name: str | None = None,
    description: str | None = None,
    permissions: list[str] | None = None,
    reset: bool = False,
) -> RoleInfo:
    """``reset`` przywraca wbudowanej nazwę, opis i uprawnienia z kodu."""
    current = await get_role(s, key)
    if key == Role.ADMINISTRATOR.value:
        raise Conflict("identity.role_locked", "Roli administratora nie można zmienić.")
    ensure_can_grant(actor, current.permissions)
    row = await s.get(RoleDef, key)
    if reset:
        if not current.builtin:
            raise Conflict("identity.role_reset", "Przywrócić można tylko rolę wbudowaną.")
        ensure_can_grant(actor, ROLE_PERMISSIONS[Role(key)])
        if row is not None:
            await s.delete(row)
            await s.flush()
        return _merge(key, None)
    if row is None:
        row = RoleDef(key=key, name="", description="", permissions=None, deleted=False)
        s.add(row)
    if name is not None:
        # pusta nazwa wbudowanej wraca do nazwy z tłumaczeń
        row.name = "" if current.builtin and not name.strip() else await _clean_name(s, name, key)
    if description is not None:
        row.description = description.strip()[:500]
    if permissions is not None:
        wanted = _clean_permissions(permissions)
        ensure_can_grant(actor, set(wanted))
        if await _domain_default(s) == key and is_administrative(set(wanted)):
            raise Conflict(
                "identity.role_domain",
                "To rola nowych kont domenowych, nie może mieć uprawnień administracyjnych.",
            )
        row.permissions = wanted
    await s.flush()
    return _merge(key, row)


async def delete_role(s: AsyncSession, actor: Principal, key: str) -> int:
    """Usuwa rolę i zdejmuje ją z kont. Zwraca, ilu kont dotyczyła."""
    current = await get_role(s, key)
    if key in UNDELETABLE:
        raise Conflict("identity.role_locked", "Tej roli nie można usunąć.")
    ensure_can_grant(actor, current.permissions)
    if await _domain_default(s) == key:
        raise Conflict(
            "identity.role_domain",
            "To rola nowych kont domenowych. Najpierw wybierz inną w logowaniu domenowym.",
        )
    affected = (await user_counts(s)).get(key, 0)
    await s.execute(delete(UserRole).where(UserRole.role == key))
    row = await s.get(RoleDef, key)
    if current.builtin:
        if row is None:
            row = RoleDef(key=key, name="", description="", permissions=None, deleted=True)
            s.add(row)
        row.deleted = True
    elif row is not None:
        await s.delete(row)
    await s.flush()
    return affected
