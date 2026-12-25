# SPDX-License-Identifier: LicenseRef-ABPM
"""Encje rozmowy z agentem: rozmowa (sesja CLI, katalog roboczy) i załączniki."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, UTCDateTime, utcnow
from modules.identity import Owned, new_id


class Conversation(Owned, Base):
    __tablename__ = "conversations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    agent_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("agents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    #: rozmowa przy zadaniu manualnym (asystent): agent może czytać i wypełniać formularz, dopóki zadanie czeka
    task_id: Mapped[str | None] = mapped_column(String(36), index=True)
    #: rozmowa z edytora procesu: agent z pełnym zakresem Budowniczego zmienia szkic tego procesu
    process_id: Mapped[str | None] = mapped_column(String(36), index=True)
    #: rozmowa z komponentu „Chat z agentem” strony: dostęp do agenta daje udostępnienie strony
    page_id: Mapped[str | None] = mapped_column(String(36), index=True)
    page_component: Mapped[str | None] = mapped_column(String(40))
    #: sesja Claude CLI całej rozmowy (``--session-id``, potem ``--resume``)
    session_id: Mapped[str] = mapped_column(String(36), nullable=False, default=new_id)
    #: ulubiona rozmowa: widać ją w oknie ulubionych agenta i nie znika przy czyszczeniu starej historii
    favorite: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), default=utcnow, onupdate=utcnow, nullable=False
    )


class ConversationTag(Base):
    """Tag rozmowy. Rozmowę widzi tylko jej właściciel, więc i tagi są prywatne dla tej osoby."""

    __tablename__ = "conversation_tags"

    conversation_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("conversations.id", ondelete="CASCADE"), primary_key=True
    )
    tag: Mapped[str] = mapped_column(String(40), primary_key=True, index=True)


class Attachment(Base):
    """Plik dołączony do rozmowy — leży w ``<katalog rozmowy>/attachments/``."""

    __tablename__ = "chat_attachments"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    conversation_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    size: Mapped[int] = mapped_column(Integer, nullable=False)
    content_type: Mapped[str] = mapped_column(String(120), default="application/octet-stream")
    #: uruchomienie (wiadomość), z którą wysłano plik; ``None`` = jeszcze nie wysłany
    run_id: Mapped[str | None] = mapped_column(String(36))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)
