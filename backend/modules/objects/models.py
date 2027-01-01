# SPDX-License-Identifier: LicenseRef-ABPM
"""Definicje obiektów użytkownika (jak encje w Salesforce) i ich wersje."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, UTCDateTime, utcnow
from modules.identity import Audited, Foldered, Owned, Shared, new_id


class ObjectDef(Audited, Owned, Shared, Foldered, Base):
    """Typ obiektu: nazwa, stały klucz i lista pól (``ObjectField``). Każda zmiana pól = nowa wersja."""

    __tablename__ = "object_defs"
    folder_scope = "objects"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    key: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    #: dawne ApiName (po zmianie klucza), żeby starsze pakiety i pliki stron nadal trafiały w ten obiekt
    key_history: Mapped[list[str]] = mapped_column(
        JSON, default=list, server_default="[]", nullable=False
    )
    name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    #: rekordy tego obiektu można pobierać przez API zewnętrzne (A35). Ustawienie obiektu, nie wersji pól
    api_enabled: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="0", nullable=False
    )
    #: SZKIC pól (to edytuje człowiek). Rekordy i strony używają ``published_fields``
    fields: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    #: numer ostatniej opublikowanej wersji (0 = nic nie opublikowano)
    version: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    published_version: Mapped[int | None] = mapped_column(Integer, nullable=True)
    #: pola opublikowanej wersji (``null`` = obiekt nieopublikowany, rekordy 409)
    published_fields: Mapped[list[dict[str, Any]] | None] = mapped_column(JSON, nullable=True)
    #: układ formularza rekordu: ``[{title, columns}]`` (wygląd, bez wersji). ``null`` = sekcje z pól
    sections: Mapped[list[dict[str, Any]] | None] = mapped_column(JSON, nullable=True)
    #: nazwane układy widoku rekordu ``[{key, name, default, sections: [{title, columns, fields}]}]`` (wygląd, bez wersji)
    layouts: Mapped[list[dict[str, Any]] | None] = mapped_column(JSON, nullable=True)
    #: reguły walidacji (``ValidationRule``), działają od razu, bez wersji. ``null`` = brak
    rules: Mapped[list[dict[str, Any]] | None] = mapped_column(JSON, nullable=True)
    #: reguła rezerwacji bez nakładania (``Booking``), działa od razu, bez wersji. ``null`` = brak
    booking: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    #: źródło rekordów obiektu zewnętrznego (``External``), działa od razu, bez wersji. ``null`` = rekordy w XBPM
    external: Mapped[dict[str, Any] | None] = mapped_column(JSON(none_as_null=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), default=utcnow, onupdate=utcnow, nullable=False
    )


class ObjectDefVersion(Base):
    """Migawka pól danej wersji definicji (historia zmian)."""

    __tablename__ = "object_def_versions"
    __table_args__ = (UniqueConstraint("object_id", "version"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    object_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("object_defs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    fields: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    note: Mapped[str] = mapped_column(Text, default="", server_default="", nullable=False)
    created_by: Mapped[str] = mapped_column(String(36), nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)


class ObjectRecord(Base):
    """Rekord obiektu: dane w JSON zgodne z definicją, wersja definicji z chwili zapisu, miękkie usuwanie."""

    __tablename__ = "object_records"
    __table_args__ = (Index("ix_object_records_object", "object_id", "deleted_at"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    object_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("object_defs.id", ondelete="CASCADE"), nullable=False
    )
    def_version: Mapped[int] = mapped_column(Integer, nullable=False)
    data: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    #: skąd rekord: ``user:<id>`` albo ``run:<id>`` (zapis z procesu)
    created_by: Mapped[str] = mapped_column(String(80), nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), default=utcnow, onupdate=utcnow, nullable=False
    )
    deleted_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    #: ``foreign``: do rekordu zapisano wartość spoza firmy (``app.core.taint``). Dotyczy całego rekordu i już nie znika.
    #: Puste: dane własne albo rekord sprzed etykiet
    taint: Mapped[str | None] = mapped_column(String(10))


class ObjectListView(Base):
    """Widok listy rekordów: wybrane kolumny, stały filtr i to, czy przy wierszu jest „Uruchom proces”."""

    __tablename__ = "object_list_views"
    __table_args__ = (UniqueConstraint("object_id", "name"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    object_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("object_defs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    #: klucze pól w kolejności kolumn
    columns: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    #: drzewo ``FilterGroup``
    filters: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    run_action: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), default=utcnow, onupdate=utcnow, nullable=False
    )


class ObjectRelatedList(Base):
    """Lista powiązana na widoku rekordu: rekordy obiektu podrzędnego, którego pole „Odwołanie” wskazuje ten rekord."""

    __tablename__ = "object_related_lists"
    __table_args__ = (UniqueConstraint("object_id", "name"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    object_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("object_defs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    child_object_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("object_defs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    #: klucz pola „Odwołanie” obiektu podrzędnego, które wskazuje ten obiekt
    field_key: Mapped[str] = mapped_column(String(40), nullable=False)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    #: ``[{field, link}]`` w kolejności kolumn
    columns: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    run_action: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), default=utcnow, onupdate=utcnow, nullable=False
    )


class ObjectRecordIndex(Base):
    """Wiersz indeksu pola filtrowalnego albo unikalnego (tekst w małych literach, liczba osobno)."""

    __tablename__ = "object_record_index"
    __table_args__ = (
        Index("ix_object_index_text", "object_id", "field_key", "text_value"),
        Index("ix_object_index_num", "object_id", "field_key", "num_value"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    record_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("object_records.id", ondelete="CASCADE"), nullable=False, index=True
    )
    object_id: Mapped[str] = mapped_column(String(36), nullable=False)
    field_key: Mapped[str] = mapped_column(String(40), nullable=False)
    text_value: Mapped[str] = mapped_column(String(200), nullable=False)
    num_value: Mapped[float | None] = mapped_column(Float)


class ObjectRecordVector(Base):
    """„Dane z XBPM”: tekst rekordu (etykiety i wartości bez pól poufnych) i jego wektor osadzenia (JSON)."""

    __tablename__ = "object_record_vectors"
    __table_args__ = (Index("ix_object_record_vectors_object", "object_id"),)

    record_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("object_records.id", ondelete="CASCADE"), primary_key=True
    )
    object_id: Mapped[str] = mapped_column(String(36), nullable=False)
    text: Mapped[str] = mapped_column(Text, default="", nullable=False)
    #: wektor osadzenia; ``None`` = brak modelu osadzeń albo serwer nie odpowiedział (wyszukiwanie po słowach)
    vector: Mapped[list[float] | None] = mapped_column(JSON, nullable=True)
    model: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    #: z tej chwili zmiany rekordu i tego podpisu pól pochodzi wpis (inne = do przeliczenia)
    record_updated_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    fields_sig: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)


class RecordLock(Base):
    """Rekord zmieniany w transakcji przebiegu procesu (do „Połącz”): inni czekają z zapisem."""

    __tablename__ = "record_locks"

    record_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    object_id: Mapped[str] = mapped_column(String(36), nullable=False)
    #: przebieg, który otworzył transakcję, i jego krok „Rozdziel”
    scope_run_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    fork_id: Mapped[str] = mapped_column(String(40), nullable=False)
    #: przebieg, który ostatnio pisał
    owner_run_id: Mapped[str] = mapped_column(String(36), nullable=False)
    holder: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)


class RunWriteJournal(Base):
    """Obraz rekordu sprzed zapisu w transakcji: z niego odtwarza się stan przy cofaniu."""

    __tablename__ = "run_write_journal"

    seq: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    scope_run_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    fork_id: Mapped[str] = mapped_column(String(40), nullable=False)
    branch_run_id: Mapped[str] = mapped_column(String(36), nullable=False)
    object_id: Mapped[str] = mapped_column(String(36), nullable=False)
    record_id: Mapped[str] = mapped_column(String(36), nullable=False)
    #: created | updated
    op: Mapped[str] = mapped_column(String(8), nullable=False)
    before: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    def_version: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)
