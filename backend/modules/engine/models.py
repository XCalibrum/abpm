# SPDX-License-Identifier: LicenseRef-ABPM
"""Encje wykonania procesu: przebieg (z migawką definicji) i rekordy kroków."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, Boolean, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core import world
from app.core.db import Base, UTCDateTime, utcnow
from modules.identity import Owned, new_id

#: przebieg „w toku” = ktoś nad nim pracuje (silnik, agent, człowiek albo zegar)
OPEN_STATUSES = ("running", "waiting_human", "waiting_time", "paused")


class ProcessRun(Owned, Base):
    __tablename__ = "process_runs"
    __table_args__ = (
        Index("ix_process_runs_created", "created_at"),
        # lista przebiegów (bez gałęzi i prób) od najnowszych oraz cykl silnika po stanie i czasie budzenia
        Index("ix_process_runs_list", "parent_run_id", "world_id", "created_at"),
        Index("ix_process_runs_wake", "status", "wake_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    #: bez klucza obcego — historia przebiegów przeżywa usunięcie procesu (jest migawka ``spec``)
    process_id: Mapped[str | None] = mapped_column(String(36), index=True)
    process_version: Mapped[int] = mapped_column(Integer, nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    #: przebieg gałęzi rozgałęzienia równoległego: przebieg nadrzędny, krok „Rozdziel”, kolejność i nazwa gałęzi
    parent_run_id: Mapped[str | None] = mapped_column(String(36), index=True)
    branch_of: Mapped[str | None] = mapped_column(String(40))
    branch_index: Mapped[int | None] = mapped_column(Integer)
    branch_name: Mapped[str | None] = mapped_column(String(160))
    #: ``ProcessSpec`` z chwili startu — przebieg nie zmienia się razem z edytorem
    spec: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    #: running | waiting_human | waiting_time | paused | succeeded | failed | cancelled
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
    #: węzeł API prowadzący przebieg i ważność jego dzierżawy (ADR-005), puste gdy nikt nie pracuje
    owner_node: Mapped[str | None] = mapped_column(String(40))
    lease_until: Mapped[datetime | None] = mapped_column(UTCDateTime())
    #: przebieg próbny w bliźniaku (moduł ``twin``): bez ruchu na zewnątrz i poza listami oraz statystykami.
    #: Puste = zwykły przebieg
    world_id: Mapped[str | None] = mapped_column(String(36), index=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=world.now, nullable=False)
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
    #: unieważniony przy wznowieniu od wcześniejszego kroku (zostaje w historii)
    voided: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    started_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=world.now, nullable=False)
    finished_at: Mapped[datetime | None] = mapped_column(UTCDateTime())


class ExcerptText(Base):
    """Pełna treść skrócona w poleceniu. Jedna kopia na przebieg, choć dostaje ją wiele kroków."""

    __tablename__ = "process_excerpt_texts"

    run_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("process_runs.id", ondelete="CASCADE"), primary_key=True
    )
    digest: Mapped[str] = mapped_column(String(64), primary_key=True)
    text: Mapped[str] = mapped_column(Text, nullable=False)


class StepExcerpt(Base):
    """Co polecenie danego rekordu kroku skróciło: tylko to agent tego kroku może doczytać."""

    __tablename__ = "process_step_excerpts"

    step_run_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    #: ``dane``, ``wynik:<krok>``, ``poprzednia``, ``uwagi``
    part: Mapped[str] = mapped_column(String(60), primary_key=True)
    run_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("process_runs.id", ondelete="CASCADE"), index=True, nullable=False
    )
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    digest: Mapped[str] = mapped_column(String(64), nullable=False)


class RunRecord(Base):
    """Powiązanie przebiegu z rekordem obiektu: z jakim rekordem proces wystartował albo który zapisał.

    ``snapshot`` to dane rekordu (etykiety pól, poufne zamaskowane) z chwili powiązania, więc widać, w jakim stanie
    rekord był, gdy proces ruszył (rekord potem się zmienia). Bez kluczy obcych do obiektów: historia przeżywa usunięcie.
    """

    __tablename__ = "process_run_records"
    __table_args__ = (Index("ix_run_records_record", "object_id", "record_id"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    run_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("process_runs.id", ondelete="CASCADE"), index=True, nullable=False
    )
    object_id: Mapped[str] = mapped_column(String(36), nullable=False)
    #: id rekordu obiektu zewnętrznego koduje klucz wiersza, więc jest dłuższe niż UUID
    record_id: Mapped[str] = mapped_column(String(200), nullable=False)
    #: input (parametr procesu) | attached (dołączony przy starcie) | created | updated (zapis przez krok)
    role: Mapped[str] = mapped_column(String(12), nullable=False)
    label: Mapped[str] = mapped_column(String(160), default="", nullable=False)
    snapshot: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)
