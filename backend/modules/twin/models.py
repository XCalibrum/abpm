# SPDX-License-Identifier: LicenseRef-ABPM
"""Encje bliźniaka: świat próby i warstwa zmian w rekordach (prawdziwe rekordy zostają nietknięte)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, Boolean, ForeignKey, Index, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, UTCDateTime, utcnow
from modules.identity import Owned, new_id


class TwinWorld(Owned, Base):
    """Zamknięty świat jednej próby: zegar i stan. Przebiegi wskazują go przez ``ProcessRun.world_id``."""

    __tablename__ = "twin_worlds"
    __table_args__ = (Index("ix_twin_worlds_status", "status", "finished_at"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    #: bez klucza obcego: próba zostaje po usunięciu procesu
    process_id: Mapped[str] = mapped_column(String(36), index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    #: chwila na wirtualnym zegarze: na początku próby i teraz
    clock_start: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    clock: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    #: open | finished | refused | cancelled
    status: Mapped[str] = mapped_column(String(12), default="open", nullable=False)
    #: powód odmowy: ``{"code", "door", "message"}`` (puste, gdy odmowy nie było)
    refusal: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    #: prawdziwy czas, nie wirtualny
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)
    finished_at: Mapped[datetime | None] = mapped_column(UTCDateTime())


class TwinRecord(Base):
    """Rekord obiektu utworzony, zmieniony albo usunięty w próbie."""

    __tablename__ = "twin_records"
    __table_args__ = (
        UniqueConstraint("world_id", "record_id", name="uq_twin_records_record"),
        Index("ix_twin_records_object", "world_id", "object_id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    world_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("twin_worlds.id", ondelete="CASCADE"), nullable=False
    )
    #: bez kluczy obcych: rekord z próby nie istnieje w ``object_records``
    object_id: Mapped[str] = mapped_column(String(36), nullable=False)
    record_id: Mapped[str] = mapped_column(String(36), nullable=False)
    #: pola poufne zaszyfrowane tak samo jak w ``object_records``
    data: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    def_version: Mapped[int] = mapped_column(Integer, nullable=False)
    created_by: Mapped[str] = mapped_column(String(64), nullable=False)
    #: czas wirtualny
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    created: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
