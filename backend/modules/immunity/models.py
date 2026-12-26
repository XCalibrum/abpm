# SPDX-License-Identifier: LicenseRef-ABPM
"""Encja obserwacji: obca wartość trafiła do argumentu sterującego narzędzia."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import JSON, Boolean, ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, UTCDateTime, utcnow
from modules.identity import new_id


class TaintFinding(Base):
    """Jeden argument jednego wywołania. Zaufane i wewnętrzne wartości nie zostawiają wpisu."""

    __tablename__ = "taint_findings"
    __table_args__ = (
        Index("ix_taint_findings_process_run", "process_run_id", "created_at"),
        Index("ix_taint_findings_agent_run", "agent_run_id", "created_at"),
        Index("ix_taint_findings_created", "created_at"),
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
    #: proces i krok z chwili wywołania, bez kluczy obcych (raport grupuje po nich)
    process_id: Mapped[str | None] = mapped_column(String(36))
    process_name: Mapped[str | None] = mapped_column(String(120))
    step_id: Mapped[str | None] = mapped_column(String(40))
    step_title: Mapped[str | None] = mapped_column(String(160))
    #: step | gateway | cli | mcp (``services.Via``)
    via: Mapped[str] = mapped_column(String(8), nullable=False)
    service_id: Mapped[str | None] = mapped_column(String(36))
    service_name: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    tool: Mapped[str] = mapped_column(String(160), nullable=False)
    title: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    #: ścieżka argumentu, np. ``body.to``
    argument: Mapped[str] = mapped_column(String(200), nullable=False)
    #: ``services.ControlArg.kind``
    kind: Mapped[str] = mapped_column(String(12), nullable=False)
    #: wartość po redakcji sekretów, skrócona
    value: Mapped[str] = mapped_column(Text, default="", nullable=False)
    #: obce źródła ``[{kind, name}]``
    sources: Mapped[list[dict[str, str]]] = mapped_column(JSON, default=list, nullable=False)
    #: wartość widział i zatwierdził człowiek w kroku procesu
    confirmed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)
