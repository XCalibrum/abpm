# SPDX-License-Identifier: LicenseRef-ABPM
"""Pamięć agenta: zapisane wnioski z poprzednich zadań i ręczne notatki."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, UTCDateTime, utcnow
from modules.identity import Owned, new_id


class MemoryItem(Owned, Base):
    __tablename__ = "memory_items"
    __table_args__ = (Index("ix_memory_agent", "agent_id", "created_at"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    agent_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("agents.id", ondelete="CASCADE"), nullable=False
    )
    #: uruchomienie, z którego pochodzi wpis (puste — notatka)
    run_id: Mapped[str | None] = mapped_column(String(36), index=True)
    #: run — po zadaniu, note — zapisane przez człowieka albo przez agenta (`memory_save`)
    kind: Mapped[str] = mapped_column(String(8), default="note", nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)
