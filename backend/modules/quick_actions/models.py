# SPDX-License-Identifier: LicenseRef-ABPM
"""Szybka akcja obiektu: proces uruchamiany jednym kliknięciem z widoku rekordu."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, Boolean, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, UTCDateTime, utcnow
from modules.identity import new_id


class QuickAction(Base):
    """Etykieta, opis i ikona w menu rekordu, proces z danymi wejściowymi z pól rekordu albo stałymi i reguła
    widoczności (filtr na polach rekordu)."""

    __tablename__ = "object_quick_actions"
    __table_args__ = (UniqueConstraint("object_id", "label"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    object_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("object_defs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    label: Mapped[str] = mapped_column(String(80), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    icon: Mapped[str] = mapped_column(String(30), default="zap", nullable=False)
    #: bez klucza obcego: usunięty proces zostawia akcję z uwagą do poprawy
    process_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    #: ``[{key, source, field, value}]``: parametr wejściowy procesu i skąd jego wartość
    params: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    #: drzewo ``FilterGroup`` na polach rekordu (puste: akcja widoczna zawsze)
    visibility: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    position: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), default=utcnow, onupdate=utcnow, nullable=False
    )


class RecordTrigger(Base):
    """Wyzwalacz rekordu: proces uruchamiany sam po utworzeniu albo zmianie rekordu obiektu (po zatwierdzeniu
    zapisu, w tle). Dane wejściowe jak w szybkiej akcji, warunek na polach rekordu i lista pól, których zmiana
    uruchamia proces."""

    __tablename__ = "object_record_triggers"
    __table_args__ = (UniqueConstraint("object_id", "label"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    object_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("object_defs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    label: Mapped[str] = mapped_column(String(80), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    #: ``create`` | ``update`` | ``both``
    event: Mapped[str] = mapped_column(String(10), default="create", nullable=False)
    process_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    params: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    #: drzewo ``FilterGroup`` na polach rekordu (puste: każdy rekord)
    condition: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    #: klucze pól: zmiana rekordu uruchamia proces tylko, gdy zmieniło się któreś z nich (puste: każda zmiana)
    fields: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    #: w czyim imieniu startuje proces (osoba, która ostatnio zapisała wyzwalacz)
    owner_id: Mapped[str] = mapped_column(String(36), nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), default=utcnow, onupdate=utcnow, nullable=False
    )


class RecordTriggerRun(Base):
    """Ślad uruchomienia wyzwalacza: rekord, zdarzenie, przebieg albo powód, dla którego proces nie wystartował.
    ``depth`` liczy wyzwalacze w łańcuchu (proces z wyzwalacza zmienia rekord, który uruchamia kolejny)."""

    __tablename__ = "object_record_trigger_runs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    trigger_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("object_record_triggers.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    record_id: Mapped[str] = mapped_column(String(36), nullable=False)
    #: ``create`` | ``update``
    event: Mapped[str] = mapped_column(String(10), nullable=False)
    #: ``started`` | ``failed`` | ``loop``
    status: Mapped[str] = mapped_column(String(10), nullable=False)
    run_id: Mapped[str | None] = mapped_column(String(36), index=True)
    error: Mapped[str] = mapped_column(Text, default="", nullable=False)
    depth: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)
