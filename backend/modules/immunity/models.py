# SPDX-License-Identifier: LicenseRef-ABPM
"""Encje: obserwacja obcej wartości w argumencie sterującym i wywołanie wstrzymane przez barierę."""

from __future__ import annotations

from datetime import datetime
from typing import Any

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
    #: bariera: warned (ostrzeżenie), held (wstrzymane), released (zgoda człowieka), puste: sama obserwacja
    verdict: Mapped[str | None] = mapped_column(String(10))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)


class TaintHold(Base):
    """Wywołanie wstrzymane przez barierę i decyzja człowieka o nim (bariera, etap 2)."""

    __tablename__ = "taint_holds"
    __table_args__ = (
        Index("ix_taint_holds_scope", "scope", "digest"),
        Index("ix_taint_holds_step", "process_run_id", "step_id", "status"),
        Index("ix_taint_holds_status", "status", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    #: zasięg zgody: ``p:<przebieg procesu>``, ``c:<rozmowa>`` albo ``a:<przebieg agenta>``
    scope: Mapped[str] = mapped_column(String(48), nullable=False)
    #: skrót usługi, narzędzia i wartości argumentów sterujących
    digest: Mapped[str] = mapped_column(String(64), nullable=False)
    #: value (wartość sterująca, bariera) | delete (usunięcie przy obcej treści, niezależnie od bariery)
    kind: Mapped[str] = mapped_column(
        String(8), default="value", server_default="value", nullable=False
    )
    #: usunięcie: jak je wykonać po zgodzie (``via``, narzędzie, argumenty, wersja rzeczy)
    request: Mapped[dict[str, Any]] = mapped_column(
        JSON, default=dict, server_default="{}", nullable=False
    )
    #: usunięcie: co się stało po zgodzie
    outcome: Mapped[str] = mapped_column(Text, default="", server_default="", nullable=False)
    #: pending | approved | rejected (usunięcie po wykonaniu: done)
    status: Mapped[str] = mapped_column(String(10), default="pending", nullable=False)
    agent_run_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("agent_runs.id", ondelete="CASCADE")
    )
    process_run_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("process_runs.id", ondelete="CASCADE")
    )
    step_id: Mapped[str | None] = mapped_column(String(40))
    #: zadanie, którym zapytano człowieka
    task_id: Mapped[str | None] = mapped_column(String(36))
    service_id: Mapped[str | None] = mapped_column(String(36))
    service_name: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    tool: Mapped[str] = mapped_column(String(160), nullable=False)
    title: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    #: ``[{argument, kind, value, sources}]`` po redakcji sekretów
    arguments: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    #: pozostałe argumenty (po redakcji), dla kontekstu
    shown: Mapped[str] = mapped_column(Text, default="", nullable=False)
    decided_by: Mapped[str | None] = mapped_column(String(36))
    decided_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)
