# SPDX-License-Identifier: LicenseRef-ABPM
"""Encja skutku: jedno wywołanie operacji zapisu usługi z przebiegu agenta albo procesu."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, Boolean, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, UTCDateTime
from modules.identity import new_id


class Effect(Base):
    __tablename__ = "effects"
    __table_args__ = (
        Index("ix_effects_process_run", "process_run_id", "started_at"),
        Index("ix_effects_agent_run", "agent_run_id", "started_at"),
        Index("ix_effects_outcome", "outcome", "send_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    #: przebieg agenta (brak, gdy operację wywołał krok „Wywołaj usługę”)
    agent_run_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("agent_runs.id", ondelete="CASCADE")
    )
    #: przebieg procesu (brak dla rozmowy i agenta uruchomionego poza procesem)
    process_run_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("process_runs.id", ondelete="CASCADE")
    )
    #: krok procesu z chwili wywołania
    step_id: Mapped[str | None] = mapped_column(String(40))
    step_title: Mapped[str | None] = mapped_column(String(160))
    #: bez klucza obcego: wpis zostaje po usunięciu usługi (nazwy są zapisane)
    service_id: Mapped[str] = mapped_column(String(36), nullable=False)
    service_name: Mapped[str] = mapped_column(String(200), nullable=False)
    operation: Mapped[str] = mapped_column(String(64), nullable=False)
    #: środowisko usługi wskazane przy wywołaniu (puste = domyślne)
    environment: Mapped[str] = mapped_column(String(16), default="", nullable=False)
    #: środowisko, do którego wywołanie naprawdę poszło
    used_environment: Mapped[str] = mapped_column(String(16), default="", nullable=False)
    title: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    #: klasa operacji z chwili wywołania (``services.EffectClass``)
    effect_class: Mapped[str] = mapped_column(String(16), nullable=False)
    #: done | uncertain
    #: waiting | sending | stopped | unsent (tylko poczekalnia)
    outcome: Mapped[str] = mapped_column(String(12), nullable=False)
    #: kod HTTP odpowiedzi (brak, gdy odpowiedzi nie było albo to wiadomość brokera)
    status: Mapped[int | None] = mapped_column(Integer)
    error: Mapped[str | None] = mapped_column(Text)
    #: argumenty jako JSON po redakcji sekretów, najwyżej ``service.MAX_ARGS`` znaków
    args: Mapped[str] = mapped_column(Text, default="", nullable=False)
    args_truncated: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    started_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    duration_ms: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    #: service | mail (wiadomość agenta)
    kind: Mapped[str] = mapped_column(String(12), default="service", nullable=False)
    #: rekord kroku procesu, z którego wyszło wywołanie (bez klucza obcego)
    step_run_id: Mapped[str | None] = mapped_column(String(36))
    #: skutek przeszedł przez poczekalnię
    held: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    #: najwcześniejsza chwila wysłania
    send_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    #: zaszyfrowane argumenty, tylko dopóki skutek czeka
    payload: Mapped[dict[str, Any] | None] = mapped_column(JSON(none_as_null=True))
    #: zaszyfrowana odpowiedź, dopóki nie przejmie jej krok procesu
    result: Mapped[dict[str, Any] | None] = mapped_column(JSON(none_as_null=True))
    #: odcisk usługi i operacji z chwili odłożenia
    scope: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    #: węzeł, który wysyła, i ważność jego dzierżawy (ADR-005)
    owner_node: Mapped[str | None] = mapped_column(String(40))
    lease_until: Mapped[datetime | None] = mapped_column(UTCDateTime())
    #: kto zatrzymał skutek albo rozstrzygnął niepewny
    decided_by: Mapped[str | None] = mapped_column(String(36))
    decided_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
