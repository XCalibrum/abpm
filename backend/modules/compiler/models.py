# SPDX-License-Identifier: LicenseRef-ABPM
"""Ślady udanych kroków agenta i programy, które próbują je powtórzyć w cieniu."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, Boolean, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, UTCDateTime, utcnow
from modules.identity import new_id


class StepTrace(Base):
    __tablename__ = "compiler_traces"
    __table_args__ = (
        Index("ix_compiler_traces_group", "process_id", "version", "step_id", "shape"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    process_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("processes.id", ondelete="CASCADE"), nullable=False
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    step_id: Mapped[str] = mapped_column(String(40), nullable=False)
    shape: Mapped[str] = mapped_column(String(64), nullable=False)
    run_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("process_runs.id", ondelete="CASCADE"), index=True, nullable=False
    )
    inputs: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    output: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    tokens: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    #: wynik próby w cieniu: match, mismatch, guard, error, puste = programu jeszcze nie było
    shadow: Mapped[str] = mapped_column(String(8), default="", nullable=False)
    note: Mapped[str] = mapped_column(String(300), default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)


class StepProgram(Base):
    __tablename__ = "compiler_programs"
    __table_args__ = (UniqueConstraint("process_id", "version", "step_id", "shape"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    process_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("processes.id", ondelete="CASCADE"), nullable=False
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    step_id: Mapped[str] = mapped_column(String(40), nullable=False)
    shape: Mapped[str] = mapped_column(String(64), nullable=False)
    #: writing (AI pisze), shadow (liczy w cieniu), broken (rozjazd), rejected (nie odtworzył śladów)
    state: Mapped[str] = mapped_column(String(10), nullable=False)
    script: Mapped[str] = mapped_column(Text, default="", nullable=False)
    guards: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    #: człowiek włączył: program liczy zamiast agenta (poza kontrolą losową i sprawami spoza strażników)
    active: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0", nullable=False)
    #: ile razy program zastąpił agenta
    used: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    #: pola wyniku agenta, które program ma oddać
    keys: Mapped[list[str]] = mapped_column(JSON, default=list, server_default="[]", nullable=False)
    #: z ilu śladów powstał
    learned_from: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    reason: Mapped[str] = mapped_column(String(300), default="", nullable=False)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)
