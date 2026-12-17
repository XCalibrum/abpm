# SPDX-License-Identifier: LicenseRef-ABPM
"""Szybka akcja obiektu: proces uruchamiany jednym kliknięciem z widoku rekordu."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, UTCDateTime, utcnow
from modules.identity import new_id


class QuickAction(Base):
    """Etykieta, opis i ikona w menu rekordu, proces z danymi wejściowymi z pól rekordu albo stałymi i reguła
    widoczności (filtr na polach rekordu)."""

    __tablename__ = "object_quick_actions"
    __table_args__ = (UniqueConstraint("object_id", "label"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    object_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("object_defs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    label: Mapped[str] = mapped_column(String(80), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    icon: Mapped[str] = mapped_column(String(30), default="zap", nullable=False)
    #: bez klucza obcego: usunięty proces zostawia akcję z uwagą do poprawy
    process_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    #: ``[{key, source, field, value}]``: parametr wejściowy procesu i skąd jego wartość
    params: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    #: drzewo ``FilterGroup`` na polach rekordu (puste: akcja widoczna zawsze)
    visibility: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    position: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), default=utcnow, onupdate=utcnow, nullable=False
    )
