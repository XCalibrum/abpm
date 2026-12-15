# SPDX-License-Identifier: LicenseRef-ABPM
"""Przewodnik (lista kroków do wykonania w aplikacji) i postęp użytkownika."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, Boolean, ForeignKey, String, Text, UniqueConstraint, false
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, UTCDateTime, utcnow
from modules.identity import Audited, Foldered, Owned, Shared, new_id


class Guide(Audited, Owned, Shared, Foldered, Base):
    __tablename__ = "guides"
    __table_args__ = (UniqueConstraint("owner_id", "name"),)
    folder_scope = "guides"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", server_default="", nullable=False)
    #: kroki: ``[{id, kind, title, text, menu, item_id, item_name, agent_id, prompt}]``
    steps: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    #: wspólny stan: wszyscy z dostępem widzą ten sam postęp (zapisany pod właścicielem), inaczej każdy ma swój
    shared_progress: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=false(), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), default=utcnow, onupdate=utcnow, nullable=False
    )


class GuideProgress(Base):
    """Postęp jednego użytkownika w jednym przewodniku. Brak wiersza = do wykonania."""

    __tablename__ = "guide_progress"

    guide_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("guides.id", ondelete="CASCADE"), primary_key=True
    )
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    #: od tej chwili liczą się zmiany wychwytywane automatycznie
    started_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)
    #: identyfikatory wykonanych kroków
    done: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    #: kroki odznaczone ręcznie: automat ich nie zaznacza ponownie
    muted: Mapped[list[str]] = mapped_column(
        JSON, default=list, server_default="[]", nullable=False
    )
    finished_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
