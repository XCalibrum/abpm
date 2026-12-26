# SPDX-License-Identifier: LicenseRef-ABPM
"""Ślady obecności („X edytuje”) i ostatnia zmiana elementu (do odświeżania u innych)."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import Index, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, UTCDateTime, utcnow


class ElementPresence(Base):
    """Jeden wiersz na element i osobę. Wygasa sam: liczy się tylko ``seen_at`` z ostatnich sekund."""

    __tablename__ = "element_presence"

    kind: Mapped[str] = mapped_column(String(24), primary_key=True)
    element_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    user_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    since: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)
    seen_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)


class ElementChange(Base):
    """Czas ostatniej zmiany elementu. Jeden wiersz na element, więc tabela nie rośnie z liczbą zapisów."""

    __tablename__ = "element_changes"
    __table_args__ = (Index("ix_element_changes_stamp", "stamp"),)

    kind: Mapped[str] = mapped_column(String(24), primary_key=True)
    element_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    stamp: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)
