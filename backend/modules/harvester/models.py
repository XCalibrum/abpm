# SPDX-License-Identifier: LicenseRef-ABPM
"""Encja zadania agenta w tle: jeden wiersz na przeczytaną rozmowę, przebieg procesu albo uruchomienie."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import JSON, Index, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, UTCDateTime, utcnow
from modules.identity import new_id


class KnowledgeHarvest(Base):
    """Bez treści i tytułów: historię widzi administrator, który nie ma dostępu do cudzych rozmów."""

    __tablename__ = "knowledge_harvests"
    __table_args__ = (
        UniqueConstraint("unit_kind", "unit_id", name="uq_knowledge_harvests_unit"),
        Index("ix_knowledge_harvests_updated", "updated_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    #: process (przebieg procesu), conversation (rozmowa), run (uruchomienie agenta)
    unit_kind: Mapped[str] = mapped_column(String(16), nullable=False)
    unit_id: Mapped[str] = mapped_column(String(36), nullable=False)
    #: czyja to praca: tylko ta osoba widzi treść dopisanych powiązań
    owner_id: Mapped[str] = mapped_column(String(36), nullable=False)
    #: dokąd przeczytano (rozmowa: chwila ostatniej wiadomości), żeby nie czytać drugi raz tego samego
    mark: Mapped[str] = mapped_column(String(40), default="", nullable=False)
    #: running, succeeded, failed
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    #: ile powiązań dopisano łącznie
    added: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    #: skróty tego, co już dopisano z tej pracy (usunięte przez człowieka nie wraca)
    keys: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    error: Mapped[str] = mapped_column(String(300), default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)
