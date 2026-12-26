# SPDX-License-Identifier: LicenseRef-ABPM
"""Encje śladów: odczyt „w toku” albo „widziane”, trwający zapis w usłudze i licznik trafień operacji."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, UTCDateTime
from modules.identity import new_id


class Trace(Base):
    """Jeden odczyt. Bez ``content`` jest „w toku”, z ``content`` „widziane”. Zapis w usłudze usuwa oba rodzaje."""

    __tablename__ = "traces"
    __table_args__ = (
        Index("ix_traces_service", "service_id", "read_at"),
        Index("ix_traces_expires", "expires_at"),
        Index("ix_traces_run", "run_id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    #: skrót: właściciel przebiegu, usługa, operacja, argumenty, wersja definicji i poświadczenia
    key: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    service_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("services.id", ondelete="CASCADE"), nullable=False
    )
    operation: Mapped[str] = mapped_column(String(64), nullable=False)
    #: przebieg, który zapytał usługę (usunięcie przebiegu usuwa jego ślady)
    run_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("agent_runs.id", ondelete="CASCADE"), nullable=False
    )
    #: wynik po redakcji, zaszyfrowany kluczem instalacji (``app.core.crypto``)
    content: Mapped[str | None] = mapped_column(Text)
    #: czas ważności w sekundach z chwili pytania
    ttl: Mapped[int] = mapped_column(Integer, nullable=False)
    #: chwila zadania pytania usłudze (od niej liczy się wiek i ważność)
    read_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    #: „w toku”: do kiedy inni na niego czekają, „widziane”: do kiedy wynik jest ważny
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)


class TraceWrite(Base):
    """Zapis w toku albo o niepewnym wyniku. Dopóki trwa, odczyty tej usługi nie zostawiają śladów."""

    __tablename__ = "trace_writes"
    __table_args__ = (Index("ix_trace_writes_service", "service_id", "until"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    service_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("services.id", ondelete="CASCADE"), nullable=False
    )
    until: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)


class TraceCounter(Base):
    """Ile odczytów operacji obsłużyły ślady, a ile usługa (tylko przy ustawionym czasie ważności)."""

    __tablename__ = "trace_counters"

    service_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("services.id", ondelete="CASCADE"), primary_key=True
    )
    operation: Mapped[str] = mapped_column(String(64), primary_key=True)
    hits: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    reads: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
