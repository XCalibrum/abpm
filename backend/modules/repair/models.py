# SPDX-License-Identifier: LicenseRef-ABPM
"""Sprawa naprawy: błąd procesu (przy starcie ze zdarzenia albo w trakcie przebiegu) z propozycją asystenta AI."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, UTCDateTime, utcnow
from modules.identity import Owned, new_id

KINDS = ("start", "step")
#: analysing → awaiting (zadanie czeka na człowieka) → resolved | discarded
OPEN_STATUSES = ("analysing", "awaiting")


class RepairCase(Owned, Base):
    __tablename__ = "repair_cases"
    __table_args__ = (Index("ix_repair_cases_open", "fingerprint", "status"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    #: ``start`` (zdarzenie nie wystartowało procesu) albo ``step`` (przebieg stanął na kroku)
    kind: Mapped[str] = mapped_column(String(8), nullable=False)
    status: Mapped[str] = mapped_column(String(12), default="analysing", nullable=False)
    process_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    process_name: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    run_id: Mapped[str | None] = mapped_column(String(36), index=True)
    step_id: Mapped[str] = mapped_column(String(40), default="", nullable=False)
    step_title: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    #: proces + kody uwag (start) albo przebieg (krok): jedna otwarta sprawa na odcisk
    fingerprint: Mapped[str] = mapped_column(String(300), nullable=False)
    error: Mapped[str] = mapped_column(Text, default="", nullable=False)
    #: uwagi walidacji: ``[{code, message, path}]``
    issues: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    #: zdarzenia czekające na tę sprawę (start): ``[{event_id, payload, text, source, values}]``
    events: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    #: propozycja AI po sprawdzeniu przez serwer (pola, pewność, ostrzeżenia, łatka procesu)
    proposal: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    resume_task_id: Mapped[str | None] = mapped_column(String(36))
    process_task_id: Mapped[str | None] = mapped_column(String(36))
    resolution: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)
    resolved_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
