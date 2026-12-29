# SPDX-License-Identifier: LicenseRef-ABPM
"""Encje czatu na ekranie: rozmowa z panelu, stan ekranu przy wiadomości i działania agenta."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, UTCDateTime, utcnow
from modules.identity import new_id


class ViewChat(Base):
    """Znacznik: rozmowa założona w panelu na ekranie. Jedna rozmowa idzie z człowiekiem przez ekrany."""

    __tablename__ = "view_chats"

    conversation_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("conversations.id", ondelete="CASCADE"), primary_key=True
    )
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)


class ViewMessage(Base):
    """Ekran, z którego wyszła wiadomość. ``origin`` nie zmienia się (na nim wolno zapisywać i usuwać),
    ``screen`` to ekran bieżący, który agent mógł sam otworzyć albo przefiltrować."""

    __tablename__ = "view_messages"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    conversation_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[str] = mapped_column(String(36), nullable=False)
    #: karta przeglądarki, z której wyszła wiadomość: tylko ona wykonuje działania na ekranie
    tab: Mapped[str] = mapped_column(String(40), nullable=False)
    origin: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    screen: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)


class ViewAction(Base):
    """Działanie agenta. ``type="screen"``: czeka na wykonanie przez kartę (``pending`` → ``done``, ``failed``,
    ``expired``). ``type="change"``: zapisana już zmiana danych z danymi do cofnięcia (``applied`` → ``undone``)."""

    __tablename__ = "view_actions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    message_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("view_messages.id", ondelete="CASCADE"), nullable=False, index=True
    )
    conversation_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[str] = mapped_column(String(36), nullable=False)
    tab: Mapped[str] = mapped_column(String(40), nullable=False)
    type: Mapped[str] = mapped_column(String(10), nullable=False)
    op: Mapped[str] = mapped_column(String(20), nullable=False)
    status: Mapped[str] = mapped_column(String(10), nullable=False)
    payload: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    result: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)
