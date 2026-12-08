# SPDX-License-Identifier: LicenseRef-ABPM
"""Encje procesu: szkic (``Process.spec``) i opublikowane wersje (silnik A15 przypina wersję)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, UTCDateTime, utcnow
from modules.identity import Audited, Classified, Owned, new_id


class Process(Audited, Owned, Classified, Base):
    __tablename__ = "processes"
    folder_scope = "processes"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    #: ``ProcessSpec`` (JSON): SZKIC, który edytuje człowiek. Przebiegi i wyzwalacze używają ``published_version``
    spec: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    #: numer ostatniej opublikowanej wersji (0 = nic jeszcze nie opublikowano)
    version: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    #: wersja, według której działają przebiegi i wyzwalacze (``null`` = proces nieopublikowany, nie startuje)
    published_version: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), default=utcnow, onupdate=utcnow, nullable=False
    )


class ProcessVersion(Base):
    """Opublikowana wersja definicji. ``created_by`` i ``created_at`` to publikujący i czas publikacji."""

    __tablename__ = "process_versions"
    __table_args__ = (UniqueConstraint("process_id", "version"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    process_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("processes.id", ondelete="CASCADE"), nullable=False, index=True
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    spec: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)
    created_by: Mapped[str | None] = mapped_column(String(36))
    #: komentarz do publikacji
    note: Mapped[str] = mapped_column(Text, default="", server_default="", nullable=False)
