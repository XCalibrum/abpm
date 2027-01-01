# SPDX-License-Identifier: LicenseRef-ABPM
"""Usługi wyzwalające (webhook, Kafka), dziennik zdarzeń i stan harmonogramów."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, Boolean, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, UTCDateTime, utcnow
from modules.identity import Audited, Foldered, Owned, Shared, new_id


class TriggerService(Audited, Owned, Shared, Foldered, Base):
    """Źródło zdarzeń: ``webhook``, ``soap``, ``kafka``, ``rabbitmq`` albo ``schedule`` (wyrażenie cron w ``config``)
    publikuje zdarzenie o nazwie ``event_name``, które uruchamia procesy z bloczkiem startowym „Zdarzenie” o tej
    nazwie."""

    __tablename__ = "trigger_services"
    folder_scope = "triggers"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    kind: Mapped[str] = mapped_column(String(12), nullable=False)
    event_name: Mapped[str] = mapped_column(String(120), nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    #: tylko ``kind = page``: strona, której link i urządzenia prowadzi usługa (jedna usługa na stronę). Bez klucza
    #: obcego (dodanie go w SQLite przebudowuje tabelę), usunięcie strony sprząta ``service.on_page_deleted``
    page_id: Mapped[str | None] = mapped_column(String(36), nullable=True, unique=True, index=True)
    #: tylko ``kind = record``: obiekt zewnętrzny, którego rekordy odpytuje usługa (jedna usługa na obiekt). Bez klucza
    #: obcego jak ``page_id``, usunięcie obiektu albo wyłączenie wyzwalacza sprząta ``records.sync``
    object_id: Mapped[str | None] = mapped_column(
        String(36), nullable=True, unique=True, index=True
    )
    #: webhook: ``{"token_hash": …}`` · kafka: ``{"bootstrap_servers", "topic", "group_id"}``
    config: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    #: ostatni błąd źródła (np. brak połączenia z Kafką) — do pokazania w UI
    last_error: Mapped[str | None] = mapped_column(Text)
    #: stan słuchacza Kafki/RabbitMQ zapisywany przez konsumenta: ``connecting``, ``connected`` albo ``error``
    listener_state: Mapped[str | None] = mapped_column(String(12))
    #: kiedy słuchacz ostatnio zmienił stan
    listener_since: Mapped[datetime | None] = mapped_column(UTCDateTime())
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)


class TriggerEvent(Base):
    """Odebrane zdarzenie — zapisywane zanim cokolwiek się wykona, więc przeżywa restart i jest ponawiane."""

    __tablename__ = "trigger_events"
    __table_args__ = (
        UniqueConstraint("service_id", "dedupe_key"),
        Index("ix_trigger_events_status", "status", "received_at"),
        Index("ix_trigger_events_received", "service_id", "received_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    service_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("trigger_services.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    event_name: Mapped[str] = mapped_column(String(120), nullable=False)
    #: ten sam klucz od tej samej usługi = to samo zdarzenie (ponowiona dostawa, ten sam offset Kafki)
    dedupe_key: Mapped[str | None] = mapped_column(String(200))
    #: jak zdarzenie dotarło: metoda HTTP (GET, POST), SOAP, KAFKA, AMQP, SCHEDULE albo TEST; puste u starych wpisów
    method: Mapped[str | None] = mapped_column(String(16))
    payload: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    #: pending → done | failed
    status: Mapped[str] = mapped_column(String(10), default="pending", nullable=False)
    attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    error: Mapped[str | None] = mapped_column(Text)
    #: przebiegi uruchomione przez to zdarzenie: ``{process_id: run_id}`` (ponowienie nie startuje ich drugi raz)
    runs: Mapped[dict[str, str]] = mapped_column(JSON, default=dict, nullable=False)
    received_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)
    processed_at: Mapped[datetime | None] = mapped_column(UTCDateTime())


class ScheduleState(Base):
    """Kiedy usługa „Harmonogram” ma uruchomić proces następnym razem. Zapis w bazie → restart nie gubi terminu,
    a przejęcie jest atomowe (``UPDATE … WHERE next_at = poprzedni``), więc dwa węzły nie uruchomią go podwójnie.
    Każde uruchomienie zostaje w dzienniku zdarzeń usługi (``TriggerEvent``)."""

    __tablename__ = "schedule_state"

    service_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("trigger_services.id", ondelete="CASCADE"), primary_key=True
    )
    #: wyrażenie cron, dla którego policzono ``next_at`` (zmiana harmonogramu przelicza termin)
    schedule: Mapped[str] = mapped_column(String(120), nullable=False)
    next_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    last_at: Mapped[datetime | None] = mapped_column(UTCDateTime())


class RecordWatchState(Base):
    """Dokąd usługa „Rekord zewnętrzny” doczytała zmiany (``mark``: data zmiany ostatnio widzianego rekordu) i kiedy
    odpyta system następnym razem. Termin przejmuje się atomowo jak w harmonogramie. ``field`` to pole daty zmiany, dla
    którego liczy się ``mark`` (zmiana pola zaczyna od nowa, od teraz)."""

    __tablename__ = "record_watch_state"

    service_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("trigger_services.id", ondelete="CASCADE"), primary_key=True
    )
    field: Mapped[str] = mapped_column(String(64), nullable=False)
    #: ``None``: jeszcze nie zaczęła (pierwsze odpytanie tylko zapamiętuje najnowszą zmianę)
    mark: Mapped[str | None] = mapped_column(String(64))
    #: rekordy z datą zmiany równą ``mark``, już obsłużone (warunek jest „od ``mark`` włącznie”)
    seen: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    next_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    last_at: Mapped[datetime | None] = mapped_column(UTCDateTime())


class OAuthKey(Base):
    """Klucz podpisujący tokeny wydawane przez XBPM (ES256). Prywatny zaszyfrowany, stare klucze zostają do wygaśnięcia
    wydanych nimi tokenów, dzięki czemu rotacja nie zrywa działających integracji."""

    __tablename__ = "oauth_keys"

    kid: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    private_sealed: Mapped[str] = mapped_column(Text, nullable=False)
    public_jwk: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)


class OAuthClient(Base):
    """Klient integrujący się z jedną usługą wyzwalającą (client credentials). W bazie tylko skrót sekretu."""

    __tablename__ = "oauth_clients"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    service_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("trigger_services.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    client_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    secret_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)
    last_used_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
