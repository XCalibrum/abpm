# SPDX-License-Identifier: LicenseRef-ABPM
"""Encje tożsamości: użytkownik i domieszka ``Owned`` (``owner_id``) dla encji biznesowych."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import JSON, Boolean, ForeignKey, Index, Integer, String, UniqueConstraint
from sqlalchemy import false as sa_false
from sqlalchemy.orm import Mapped, declared_attr, mapped_column

from app.core.db import Base, UTCDateTime, utcnow


def new_id() -> str:
    return str(uuid.uuid4())


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        Index("ix_users_external_id", "external_id", unique=True),
        Index("ix_users_email", "email", unique=True),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    username: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    display_name: Mapped[str] = mapped_column(String(160), nullable=False)
    #: małymi literami; drugi sposób logowania obok ``username`` i adres na link do ustawienia hasła
    email: Mapped[str | None] = mapped_column(String(254), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    # konto techniczne widzi szczegóły techniczne błędów (``technical``)
    is_technical: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)
    password_hash: Mapped[str | None] = mapped_column(String(255), nullable=True)
    failed_logins: Mapped[int] = mapped_column(
        Integer, default=0, server_default="0", nullable=False
    )
    #: hasło nadane przez administratora: po zalogowaniu nim trzeba ustawić własne
    must_change_password: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=sa_false(), nullable=False
    )
    locked_until: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    #: false = uprawnienia wynikają z ról (szablony); true = administrator ustawił je na koncie (``UserPermission``)
    custom_permissions: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=sa_false(), nullable=False
    )

    #: ``local`` = hasło w XBPM; ``domain`` = tylko logowanie domenowe (konto JIT albo wymuszone przez administratora).
    #: Konto lokalne z ``external_id`` może logować się obiema drogami.
    auth_source: Mapped[str] = mapped_column(
        String(8), default="local", server_default="local", nullable=False
    )
    auth_domain: Mapped[str | None] = mapped_column(String(120), nullable=True)
    #: trwały identyfikator z IdP (objectGUID, entryUUID albo ``sub``)
    external_id: Mapped[str | None] = mapped_column(String(255), nullable=True)


class IdentityProvider(Base):
    """Konfiguracja logowania domenowego (jeden wiersz). Sekret klienta zaszyfrowany."""

    __tablename__ = "identity_providers"

    id: Mapped[str] = mapped_column(String(16), primary_key=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    kind: Mapped[str] = mapped_column(String(8), nullable=False)
    domain: Mapped[str] = mapped_column(String(120), nullable=False)
    default_role: Mapped[str] = mapped_column(String(36), nullable=False)
    config: Mapped[dict[str, str]] = mapped_column(JSON, default=dict, nullable=False)
    secret: Mapped[dict[str, str] | None] = mapped_column(JSON(none_as_null=True), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)


class UserPermission(Base):
    """Uprawnienie nadane na koncie (obowiązuje, gdy ``User.custom_permissions``)."""

    __tablename__ = "user_permissions"

    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    permission: Mapped[str] = mapped_column(String(40), primary_key=True)


class AuthSession(Base):
    """Sesja logowania: w bazie tylko HMAC tokenu, nigdy sam token."""

    __tablename__ = "auth_sessions"

    token_digest: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    #: logowanie domenowe nie używa hasła w XBPM, więc nie wymusza jego zmiany
    domain: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=sa_false(), nullable=False
    )


class PasswordToken(Base):
    """Jednorazowy link do ustawienia hasła: w bazie tylko HMAC, sam token jest wyłącznie w wiadomości."""

    __tablename__ = "password_tokens"

    token_digest: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)


class RoleDef(Base):
    """Rola własna albo zmiana roli wbudowanej (``roles.py``)."""

    __tablename__ = "roles"

    key: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    name: Mapped[str] = mapped_column(String(80), default="", nullable=False)
    description: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    #: ``None`` = zestaw roli wbudowanej z kodu
    permissions: Mapped[list[str] | None] = mapped_column(JSON(none_as_null=True))
    deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), default=utcnow, onupdate=utcnow, nullable=False
    )


class UserRole(Base):
    """Przypisanie roli użytkownikowi (klucz roli: wbudowanej z ``service.Role`` albo z ``RoleDef``; użytkownik może mieć kilka)."""

    __tablename__ = "user_roles"
    __table_args__ = (Index("ix_user_roles_role", "role"),)

    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    role: Mapped[str] = mapped_column(String(36), primary_key=True)


class ResourceShare(Base):
    """Dostęp do prywatnego zasobu nadany wskazanemu użytkownikowi (oglądanie i używanie, edytuje tylko właściciel)."""

    __tablename__ = "resource_shares"
    __table_args__ = (Index("ix_resource_shares_user", "user_id"),)

    resource_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    #: rodzaj zasobu (agent, process, skill, knowledge, service, mcp, trigger, credential, form_template)
    kind: Mapped[str] = mapped_column(String(24), nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)
    #: kto nadał dostęp (puste dla nadań sprzed zapisywania autora)
    granted_by: Mapped[str | None] = mapped_column(String(36), nullable=True)


class UserGroup(Base):
    """Grupa użytkowników: do niej można przypisać zadanie człowieka (widzą je wszyscy jej członkowie)."""

    __tablename__ = "user_groups"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    name: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    description: Mapped[str] = mapped_column(
        String(300), default="", server_default="", nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)


class UserGroupMember(Base):
    """Członkostwo użytkownika w grupie."""

    __tablename__ = "user_group_members"
    __table_args__ = (Index("ix_user_group_members_user", "user_id"),)

    group_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("user_groups.id", ondelete="CASCADE"), primary_key=True
    )
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )


class ResourceGroupShare(Base):
    """Dostęp do prywatnego zasobu nadany grupie: mają go wszyscy jej obecni członkowie."""

    __tablename__ = "resource_group_shares"
    __table_args__ = (Index("ix_resource_group_shares_group", "group_id"),)

    resource_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    group_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("user_groups.id", ondelete="CASCADE"), primary_key=True
    )
    kind: Mapped[str] = mapped_column(String(24), nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)
    granted_by: Mapped[str | None] = mapped_column(String(36), nullable=True)


class Audited:
    """Domieszka elementu konfiguracji: twórca i ostatni edytujący z datami.

    Pola ustawia jedno miejsce (``identity.library.stamp_session``, zdarzenie ``before_flush``), aktor pochodzi z
    ``session.info["actor_id"]`` (``current_user``, ``builder.actor_for``). Bez klucza obcego (dodanie go w SQLite wymaga przebudowy tabel); użytkownik nieistniejący = ``null`` w API."""

    @declared_attr
    def created_by(cls) -> Mapped[str | None]:
        return mapped_column(String(36), nullable=True)

    @declared_attr
    def updated_by(cls) -> Mapped[str | None]:
        return mapped_column(String(36), nullable=True)

    @declared_attr
    def updated_at(cls) -> Mapped[datetime]:
        return mapped_column(UTCDateTime(), default=utcnow, onupdate=utcnow, nullable=False)


class Folder(Audited, Base):
    """Folder użytkownika (hierarchia); mieści zasoby różnych typów. Usunięcie folderu nie usuwa zasobów."""

    __tablename__ = "folders"
    __table_args__ = (UniqueConstraint("owner_id", "parent_id", "name"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    owner_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    parent_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("folders.id", ondelete="SET NULL"), index=True
    )
    name: Mapped[str] = mapped_column(String(60), nullable=False)
    #: ``public`` widzą wszyscy (domyślnie), ``private`` właściciel, administrator i wskazani (``resource_shares``).
    #: Folder prywatny ukrywa przed pozostałymi także publiczne elementy, które w nim leżą
    visibility: Mapped[str] = mapped_column(
        String(8), default="public", server_default="public", nullable=False
    )
    #: do jakiego rodzaju zasobów należy drzewo (agents | processes | skills | knowledge) — każdy ma własną strukturę
    scope: Mapped[str] = mapped_column(
        String(16), default="agents", server_default="agents", nullable=False, index=True
    )
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)


class Foldered:
    """Domieszka zasobu układanego w folderach (``folder_id``); podklasa ustawia ``folder_scope`` — z którego drzewa
    folderów korzysta (każdy rodzaj zasobów ma własne)."""

    folder_scope: str = "agents"

    @declared_attr
    def folder_id(cls) -> Mapped[str | None]:
        return mapped_column(String(36), ForeignKey("folders.id", ondelete="SET NULL"), index=True)


class Shared:
    """Domieszka zasobu, który właściciel może udostępnić (``private`` / ``public``)."""

    @declared_attr
    def visibility(cls) -> Mapped[str]:
        return mapped_column(
            String(8), default="private", server_default="private", nullable=False, index=True
        )


class Classified(Shared, Foldered):
    """Domieszka zasobu współdzielonego: widoczność, folder i tagi (obok ``Owned``)."""

    @declared_attr
    def tags(cls) -> Mapped[list[str]]:
        return mapped_column(JSON, default=list, server_default="[]", nullable=False)


class Owned:
    """Domieszka dla encji biznesowych: właściciel rekordu (użytkownik)."""

    @declared_attr
    def owner_id(cls) -> Mapped[str]:
        return mapped_column(
            String(36), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True
        )
