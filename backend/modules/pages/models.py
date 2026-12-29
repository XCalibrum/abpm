# SPDX-License-Identifier: LicenseRef-ABPM
"""Strony użytkownika (jak Flexi Page): układ z komponentów pokazujących rekordy obiektów."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    ForeignKey,
    Integer,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, UTCDateTime, utcnow
from modules.identity import Audited, Foldered, Owned, new_id


class Page(Audited, Owned, Foldered, Base):
    __tablename__ = "pages"
    folder_scope = "pages"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    #: strona nadrzędna i widoczność w menu strony (zmieniają się od razu, jak nazwa). Spójność pilnuje ``service``
    parent_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    in_menu: Mapped[bool] = mapped_column(Boolean, default=True, server_default="1", nullable=False)
    #: ``PageSpec.components`` jako JSON
    #: SZKIC komponentów (edytuje człowiek). Oglądający widzą ``published_components``
    components: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    #: numer ostatniej opublikowanej wersji (0 = nic nie opublikowano)
    version: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    published_version: Mapped[int | None] = mapped_column(Integer, nullable=True)
    published_components: Mapped[list[dict[str, Any]] | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), default=utcnow, onupdate=utcnow, nullable=False
    )


class PageVersion(Base):
    __tablename__ = "page_versions"
    __table_args__ = (UniqueConstraint("page_id", "version"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    page_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("pages.id", ondelete="CASCADE"), nullable=False, index=True
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    components: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    note: Mapped[str] = mapped_column(Text, default="", server_default="", nullable=False)
    created_by: Mapped[str] = mapped_column(String(36), nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)


class PageShare(Base):
    """Udostępnienie strony do oglądania: konkretnemu użytkownikowi (``user``) albo roli (``role``)."""

    __tablename__ = "page_shares"
    __table_args__ = (UniqueConstraint("page_id", "subject_type", "subject_id"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    page_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("pages.id", ondelete="CASCADE"), nullable=False, index=True
    )
    subject_type: Mapped[str] = mapped_column(String(8), nullable=False)
    subject_id: Mapped[str] = mapped_column(String(64), nullable=False)
    created_by: Mapped[str] = mapped_column(String(36), nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)


class PagePublication(Base):
    """Udostępnienie strony pod adresem ``/public/page/<token>``. ``grants`` to zgoda człowieka: które strony i które
    komponenty w jakiej postaci (skrót) i z jakimi działaniami widzi gość (``pages.public``)."""

    __tablename__ = "page_publications"

    page_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("pages.id", ondelete="CASCADE"), primary_key=True
    )
    enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    login_required: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    #: tylko goście z kodem jednorazowym (A52)
    guest_required: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    #: przez most z internetu (``/api/bridge/…``)
    external: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    #: strony, które mogą osadzić tę w ramce (``schemat://host[:port]``)
    origins: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    token_sealed: Mapped[str] = mapped_column(Text, nullable=False)
    #: ``{id strony: {id komponentu: {"fp": skrót, "actions": [...]}}}``
    grants: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    updated_by: Mapped[str] = mapped_column(String(36), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), default=utcnow, onupdate=utcnow, nullable=False
    )


class PageKiosk(Base):
    """Strona jako aplikacja (``/kiosk/<slug>/``): stały, niesekretny adres i własna ikona."""

    __tablename__ = "page_kiosks"

    page_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("pages.id", ondelete="CASCADE"), primary_key=True
    )
    slug: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    #: PNG 512×512 albo brak (wtedy ikona XBPM)
    icon: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True)
    icon_hash: Mapped[str | None] = mapped_column(String(12), nullable=True)


class PageDevice(Base):
    """Urządzenie (tablet) z dostępem do jednej strony. Odwołanie to usunięcie wiersza (``pages.devices``)."""

    __tablename__ = "page_devices"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    page_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("pages.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    idle_seconds: Mapped[int] = mapped_column(Integer, default=60, nullable=False)
    refresh_seconds: Mapped[int] = mapped_column(Integer, default=60, nullable=False)
    token_hash: Mapped[str | None] = mapped_column(String(64), unique=True, nullable=True)
    #: jednorazowy kod parowania (skrót) i koniec jego ważności
    code_hash: Mapped[str | None] = mapped_column(String(64), unique=True, nullable=True)
    code_expires_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    paired_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    last_seen_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    created_by: Mapped[str] = mapped_column(String(36), nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)
