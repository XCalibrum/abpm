# SPDX-License-Identifier: LicenseRef-ABPM
"""Encje uruchomień agentów: przebieg (status, wynik, koszt) i zapisane zdarzenia strumienia."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, Boolean, Float, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, UTCDateTime, utcnow
from modules.identity import Owned, new_id

ACTIVE = ("queued", "running")


class AgentRun(Owned, Base):
    __tablename__ = "agent_runs"
    __table_args__ = (
        Index("ix_agent_runs_agent", "agent_id", "created_at"),
        Index("ix_agent_runs_conversation", "conversation_id", "created_at"),
        Index("ix_agent_runs_status", "status"),
        Index("ix_agent_runs_parent", "parent_run_id"),
        Index("ix_agent_runs_owner_created", "owner_id", "created_at"),
        Index("ix_agent_runs_finished", "finished_at"),
        Index("ix_agent_runs_list", "parent_run_id", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    agent_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("agents.id", ondelete="CASCADE"), nullable=False
    )
    agent_version: Mapped[int] = mapped_column(Integer, nullable=False)
    #: rozmowa (A11) albo krok procesu (A15) — znacznik wołającego, bez zależności modułów
    conversation_id: Mapped[str | None] = mapped_column(String(36))
    #: przebieg rodzica, gdy to delegacja do sub-agenta (``delegate_to_agent``)
    parent_run_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("agent_runs.id", ondelete="CASCADE")
    )
    #: głębokość delegacji (0 = przebieg główny)
    depth: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    #: zadanie zlecone sub-agentowi
    delegation_task: Mapped[str | None] = mapped_column(Text)
    #: sesja rodzica, z której rozwidliła się ta kopia (``fork_self``); puste = zwykły przebieg
    forked_from: Mapped[str | None] = mapped_column(String(36))
    #: queued | running | succeeded | failed | cancelled | timeout
    status: Mapped[str] = mapped_column(String(16), default="queued", nullable=False)
    prompt: Mapped[str] = mapped_column(Text, nullable=False)
    #: katalog roboczy (względem ``<data_dir>/runs``)
    workdir: Mapped[str] = mapped_column(String(200), nullable=False)
    session_id: Mapped[str] = mapped_column(String(36), nullable=False)
    resumed: Mapped[bool] = mapped_column(default=False, nullable=False)
    runtime: Mapped[str] = mapped_column(String(32), default="claude-cli", nullable=False)
    #: po co powstał: agent (ręcznie) | process | chat | repair | delegation
    kind: Mapped[str] = mapped_column(
        String(16), default="agent", server_default="agent", nullable=False
    )
    #: przebieg procesu (dla ``process``), do którego należy praca agenta
    context_ref: Mapped[str | None] = mapped_column(String(36))
    runtime_version: Mapped[str | None] = mapped_column(String(40))
    model: Mapped[str | None] = mapped_column(String(80))
    result_text: Mapped[str | None] = mapped_column(Text)
    error: Mapped[str | None] = mapped_column(Text)
    cost_usd: Mapped[float | None] = mapped_column(Float)
    num_turns: Mapped[int | None] = mapped_column(Integer)
    usage: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    #: zużyte tokeny (wejście, wyjście, zapis pamięci podręcznej), do limitów tokenów (``runtime.limits``)
    tokens: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    #: węzeł API, który prowadzi przebieg, i do kiedy ważna jest jego dzierżawa (ADR-005)
    owner_node: Mapped[str | None] = mapped_column(String(40))
    lease_until: Mapped[datetime | None] = mapped_column(UTCDateTime())
    #: prośba o przerwanie z innego węzła niż właściciel (właściciel sprawdza ją przy odnawianiu dzierżawy)
    cancel_requested: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="0", nullable=False
    )
    #: najgorsze pochodzenie tego, co agent dotąd przeczytał (``app.core.taint``), puste: przebieg sprzed etykiet
    taint: Mapped[str | None] = mapped_column(String(10))
    #: obce źródła ``[{kind, name}]``
    taint_sources: Mapped[list[dict[str, str]] | None] = mapped_column(JSON)
    #: bariera na starcie: sealed (bez narzędzi poza bramą), open (ma takie narzędzia), puste: bez blokady
    barrier: Mapped[str | None] = mapped_column(String(8))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)
    started_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    finished_at: Mapped[datetime | None] = mapped_column(UTCDateTime())


class RunEvent(Base):
    """Zdarzenie przebiegu (bez delt tekstu) — do odtworzenia „co agent zrobił”."""

    __tablename__ = "run_events"
    __table_args__ = (Index("ix_run_events_run", "run_id", "seq"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    run_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("agent_runs.id", ondelete="CASCADE"), nullable=False
    )
    seq: Mapped[int] = mapped_column(Integer, nullable=False)
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    data: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    ts: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)


class TokenLimit(Base):
    """Limit tokenów: ``user`` (użytkownik albo domyślny dla wszystkich, gdy ``user_id`` puste) albo ``system``
    (agenci systemowi, np. asystent napraw, razem). ``runtime`` puste = wszystkie wykonawcy (CLI)."""

    __tablename__ = "token_limits"
    __table_args__ = (Index("ix_token_limits_user", "user_id"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    scope: Mapped[str] = mapped_column(String(8), nullable=False)
    user_id: Mapped[str | None] = mapped_column(String(36))
    runtime: Mapped[str | None] = mapped_column(String(32))
    #: day | month (okna liczone w UTC)
    period: Mapped[str] = mapped_column(String(8), nullable=False)
    max_tokens: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)


class AiUsage(Base):
    """Zużycie AI jednego wywołania CLI (przebieg agenta albo krótkie zapytanie): do statystyk administratora.

    Wiersz przebiegu powstaje przy starcie (źródło, proces, rozmowa), liczby dopisuje koniec przebiegu.
    ``source``: chat | page | desktop | builder | process | agent | repair | assist. Delegacja dziedziczy źródło i proces rodzica.
    """

    __tablename__ = "ai_usage"
    __table_args__ = (
        Index("ix_ai_usage_created", "created_at"),
        Index("ix_ai_usage_agent", "agent_id", "created_at"),
        Index("ix_ai_usage_owner", "owner_id", "created_at"),
        Index("ix_ai_usage_process", "process_id", "created_at"),
        Index("ix_ai_usage_run", "run_id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    source: Mapped[str] = mapped_column(String(16), nullable=False)
    #: rodzaj przebiegu (``AgentRun.kind``) albo krótkiego zapytania (``AiCall.kind``)
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    runtime: Mapped[str | None] = mapped_column(String(32))
    model: Mapped[str | None] = mapped_column(String(80))
    owner_id: Mapped[str | None] = mapped_column(String(36))
    agent_id: Mapped[str | None] = mapped_column(String(36))
    #: przebieg agenta (brak dla krótkich zapytań)
    run_id: Mapped[str | None] = mapped_column(String(36))
    #: rozmowa czatu (źródła chat, page, builder)
    conversation_id: Mapped[str | None] = mapped_column(String(36))
    process_id: Mapped[str | None] = mapped_column(String(36))
    process_run_id: Mapped[str | None] = mapped_column(String(36))
    input_tokens: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    output_tokens: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    cache_read_tokens: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    cache_write_tokens: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    #: suma czterech liczników wyżej (do sortowania)
    tokens: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    #: koszt podany przez CLI (``total_cost_usd``), brak gdy wykonawca go nie zwraca
    cost_usd: Mapped[float | None] = mapped_column(Float)
    num_turns: Mapped[int | None] = mapped_column(Integer)
    #: czas wykonania (bez czekania w kolejce)
    duration_ms: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)
    finished_at: Mapped[datetime | None] = mapped_column(UTCDateTime())


class AiCall(Base):
    """Krótkie wywołanie AI bez agenta (pomoc przy tekście, asystent napraw, opisy wyników): ślad do dziennika."""

    __tablename__ = "ai_calls"
    __table_args__ = (Index("ix_ai_calls_created", "created_at"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    #: text_assist | repair | process_ai | designer
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    owner_id: Mapped[str | None] = mapped_column(String(36), index=True)
    #: przebieg procesu, jeśli wywołanie dotyczy konkretnego przebiegu
    context_ref: Mapped[str | None] = mapped_column(String(36))
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    runtime: Mapped[str | None] = mapped_column(String(32))
    model: Mapped[str | None] = mapped_column(String(80))
    duration_ms: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)
