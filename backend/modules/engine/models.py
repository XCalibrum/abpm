# SPDX-License-Identifier: LicenseRef-ABPM
"""Encje wykonania procesu: przebieg (z migawką definicji) i rekordy kroków."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, UTCDateTime, utcnow
from modules.identity import Owned, new_id

#: przebieg „w toku” = ktoś nad nim pracuje (silnik, agent, człowiek albo zegar)
OPEN_STATUSES = ("running", "waiting_human", "waiting_time")


class ProcessRun(Owned, Base):
    __tablename__ = "process_runs"
    __table_args__ = (Index("ix_process_runs_created", "created_at"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    #: bez klucza obcego — historia przebiegów przeżywa usunięcie procesu (jest migawka ``spec``)
    process_id: Mapped[str | None] = mapped_column(String(36), index=True)
    process_version: Mapped[int] = mapped_column(Integer, nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    #: ``ProcessSpec`` z chwili startu — przebieg nie zmienia się razem z edytorem
    spec: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    #: running | waiting_human | waiting_time | succeeded | failed | cancelled
    status: Mapped[str] = mapped_column(String(16), default="running", nullable=False)
    current_step: Mapped[str | None] = mapped_column(String(40))
    #: dane wejściowe od człowieka (np. z rozmowy w czacie)
    input: Mapped[str] = mapped_column(Text, default="", nullable=False)
    #: krótkie podsumowanie podane przez człowieka albo wygenerowane przez AI z danych wejściowych
    summary: Mapped[str] = mapped_column(Text, default="", nullable=False)
    #: ``results`` (wyniki kroków po kolei), ``rounds``, ``notes`` (uwagi do poprawy), ``pending`` (na co czeka)
    state: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    error: Mapped[str | None] = mapped_column(Text)
    wake_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)
    finished_at: Mapped[datetime | None] = mapped_column(UTCDateTime())


class StepRun(Base):
    """Jedno wejście w krok (kroki w pętli poprawek mają kilka rekordów)."""

    __tablename__ = "process_step_runs"
    __table_args__ = (Index("ix_step_runs_run", "run_id", "seq"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    run_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("process_runs.id", ondelete="CASCADE"), nullable=False
    )
    seq: Mapped[int] = mapped_column(Integer, nullable=False)
    step_id: Mapped[str] = mapped_column(String(40), nullable=False)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    kind: Mapped[str] = mapped_column(String(12), nullable=False)
    #: running | waiting | done | rejected | failed
    status: Mapped[str] = mapped_column(String(12), default="running", nullable=False)
    #: uruchomienie agenta (A09) — ostatnie w tym kroku
    agent_run_id: Mapped[str | None] = mapped_column(String(36))
    output: Mapped[str] = mapped_column(Text, default="", nullable=False)
    #: uwagi (odrzucenia), wybrana gałąź bramki, komunikat błędu
    note: Mapped[str] = mapped_column(Text, default="", nullable=False)
    started_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)
    finished_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
