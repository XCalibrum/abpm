# SPDX-License-Identifier: LicenseRef-ABPM
"""Zgody aplikacji zewnętrznych (OAuth 2.0 Authorization Code + PKCE).

W bazie są tylko skróty kodów i tokenów odświeżających (SHA-256, bo token to 256 bitów losowości). Token dostępu
to krótki JWT i nie jest zapisywany. Usunięcie zgody (``ExtGrant``) od razu odcina aplikację, bo każde żądanie
sprawdza, czy zgoda istnieje.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, Boolean, ForeignKey, Index, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, UTCDateTime, utcnow
from modules.identity import new_id


class ExtAuthCode(Base):
    """Jednorazowy kod autoryzacji (ważny kilka minut). Po wymianie zostaje z ``grant_id``, żeby powtórne użycie
    kodu unieważniło wydaną nim zgodę (RFC 6749 §4.1.2)."""

    __tablename__ = "ext_auth_codes"

    code_digest: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    client_id: Mapped[str] = mapped_column(String(40), nullable=False)
    redirect_uri: Mapped[str] = mapped_column(String(500), nullable=False)
    scopes: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    #: ``code_challenge`` PKCE (S256)
    challenge: Mapped[str] = mapped_column(String(128), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    used: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    grant_id: Mapped[str | None] = mapped_column(String(36))


class ExtGrant(Base):
    """Zgoda użytkownika dla jednej instalacji aplikacji (każde logowanie z innego komputera to osobna zgoda)."""

    __tablename__ = "ext_grants"
    __table_args__ = (Index("ix_ext_grants_refresh", "refresh_digest", unique=True),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    client_id: Mapped[str] = mapped_column(String(40), nullable=False)
    scopes: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    refresh_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    #: poprzedni token odświeżający: jego ponowne użycie znaczy, że wyciekł, więc zgoda przepada (RFC 9700 §4.14)
    previous_digest: Mapped[str | None] = mapped_column(String(64), index=True)
    #: odcisk hasła z chwili zgody: zmiana hasła unieważnia zgodę
    password_tag: Mapped[str] = mapped_column(String(64), nullable=False)
    #: adres IP i opis urządzenia z chwili zgody (lista „Połączone aplikacje”)
    meta: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)
    last_used_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    refresh_expires_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)


class ExtPushDevice(Base):
    """Telefon z aplikacją XBPM Mobile, który chce dostawać powiadomienia push (token Expo). Jedna instalacja to
    jedna zgoda, więc usunięcie zgody usuwa urządzenie. ``seen_tasks`` to otwarte zadania znane przy ostatnim
    przeglądzie (``None`` = jeszcze nie przejrzane, pierwszy przegląd niczego nie wysyła)."""

    __tablename__ = "ext_push_devices"

    token: Mapped[str] = mapped_column(String(200), primary_key=True)
    grant_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("ext_grants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    platform: Mapped[str] = mapped_column(String(10), nullable=False)
    locale: Mapped[str] = mapped_column(String(10), nullable=False, default="pl")
    seen_tasks: Mapped[list[str] | None] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)


class ExtPushWatch(Base):
    """Przebieg uruchomiony z telefonu: gdy się skończy albo zaczeka na osobę, telefon dostaje powiadomienie."""

    __tablename__ = "ext_push_watches"

    run_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    grant_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("ext_grants.id", ondelete="CASCADE"), primary_key=True
    )
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)


class ExtApiClient(Base):
    """Klient API danych (OAuth 2.0 client credentials): inny system pobiera rekordy wybranych obiektów.
    W bazie jest tylko skrót sekretu (SHA-256, sekret to 256 bitów losowości)."""

    __tablename__ = "ext_api_clients"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    name: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    client_id: Mapped[str] = mapped_column(String(60), unique=True, nullable=False)
    secret_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    #: obiekty, które klient może czytać (tylko te z włączonym API)
    object_ids: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    created_by: Mapped[str] = mapped_column(String(36), nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)
    last_used_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
