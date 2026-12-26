# SPDX-License-Identifier: LicenseRef-ABPM
"""Przewidywania zapisane przed decyzją człowieka i kroki, które zawsze zostają przy człowieku."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, ForeignKey, Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, UTCDateTime, utcnow


class DecisionPrediction(Base):
    """Jedno zadanie, jedno przewidywanie. Decyzji tu nie ma: raport czyta ją z zadania, gdy człowiek już odpowie.
    Osoby odpowiadającej też nie ma i nie wolno jej tu dopisać."""

    __tablename__ = "autonomy_predictions"
    __table_args__ = (Index("ix_autonomy_predictions_step", "process_id", "step_id"),)

    task_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("human_tasks.id", ondelete="CASCADE"), primary_key=True
    )
    process_id: Mapped[str] = mapped_column(String(36), nullable=False)
    step_id: Mapped[str] = mapped_column(String(40), nullable=False)
    #: odcisk definicji (``definition.py``), z której pochodzi zadanie
    fingerprint: Mapped[str] = mapped_column(String(32), nullable=False)
    #: approve | changed | reject, puste = za mało historii
    predicted: Mapped[str | None] = mapped_column(String(12))
    #: najczęstsza decyzja z tej samej historii (punkt odniesienia)
    baseline: Mapped[str | None] = mapped_column(String(12))
    #: przedział cech: warunki ``model.Condition``
    rule: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    #: z ilu decyzji pochodzi przewidywanie
    learned_from: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    made_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)


class RequiredStep(Base):
    """Krok obowiązkowy dla człowieka (wymóg prawa albo zasada czterech oczu). Raport liczy go osobno."""

    __tablename__ = "autonomy_required_steps"

    process_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("processes.id", ondelete="CASCADE"), primary_key=True
    )
    step_id: Mapped[str] = mapped_column(String(40), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)
