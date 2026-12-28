# SPDX-License-Identifier: LicenseRef-ABPM
"""Indeks wiedzy: pozycje źródła (linki), dokumenty, sekcje i fragmenty."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, deferred, mapped_column

from app.core.db import Base, UTCDateTime, utcnow
from modules.identity import new_id


class SourceItem(Base):
    """Pozycja na liście źródła: link, ścieżka albo treść do zaindeksowania."""

    __tablename__ = "source_items"
    __table_args__ = (
        UniqueConstraint("knowledge_id", "ref", name="uq_source_items_ref"),
        Index("ix_source_items_due", "next_check_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    knowledge_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("library_knowledge.id", ondelete="CASCADE"), index=True
    )
    ref: Mapped[str] = mapped_column(String(2000), nullable=False)
    include_children: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    #: pozycja wynikająca z samej definicji źródła (tekst, katalog, adres), nie dodana ręcznie
    implicit: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    #: refy elementów nadrzędnych w drzewie źródła (od góry), gdy pozycję wybrano z drzewa
    trail: Mapped[list[str]] = mapped_column(
        JSON, default=list, server_default="[]", nullable=False
    )
    title: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    #: pending (czeka), ok, error, restricted (ograniczona u źródła), gone (usunięta lub brak dostępu)
    status: Mapped[str] = mapped_column(String(12), default="pending", nullable=False)
    error: Mapped[str | None] = mapped_column(Text)
    remote_updated_at: Mapped[str | None] = mapped_column(String(40))
    remote_author: Mapped[str | None] = mapped_column(String(200))
    checked_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    next_check_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)


class SourceDocument(Base):
    __tablename__ = "source_documents"
    __table_args__ = (UniqueConstraint("item_id", "external_id", name="uq_source_documents_ext"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    knowledge_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("library_knowledge.id", ondelete="CASCADE"), index=True
    )
    item_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("source_items.id", ondelete="CASCADE"), index=True
    )
    external_id: Mapped[str] = mapped_column(String(1000), nullable=False)
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    url: Mapped[str] = mapped_column(String(2000), default="", nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    version: Mapped[str | None] = mapped_column(String(100))
    remote_updated_at: Mapped[str | None] = mapped_column(String(40))
    #: cechy z systemu źródłowego (przestrzeń, etykiety, ścieżka)
    attributes: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    categories: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    #: puste = jak źródło; {"users": [...], "roles": [...]} zawęża
    audience: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    fetched_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)


class SourceSection(Base):
    __tablename__ = "source_sections"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    document_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("source_documents.id", ondelete="CASCADE"), index=True
    )
    ordinal: Mapped[int] = mapped_column(Integer, nullable=False)
    heading_path: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    anchor: Mapped[str] = mapped_column(String(300), default="", nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    categories: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    #: poprawka człowieka: nie jest nadpisywana przez kolejne przebiegi
    manual: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class SourceChunk(Base):
    __tablename__ = "source_chunks"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    knowledge_id: Mapped[str] = mapped_column(String(36), index=True, nullable=False)
    document_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("source_documents.id", ondelete="CASCADE"), index=True
    )
    section_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("source_sections.id", ondelete="CASCADE"), index=True
    )
    ordinal: Mapped[int] = mapped_column(Integer, nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    #: znormalizowany wektor float32 albo brak (bez modelu osadzeń)
    vector: Mapped[bytes | None] = mapped_column(LargeBinary)
    model: Mapped[str] = mapped_column(String(200), default="", nullable=False)


class KnowledgeFile(Base):
    """Plik wgrany do źródła wiedzy rodzaju ``files``: bieżąca wersja, tekst do indeksu i opis."""

    __tablename__ = "knowledge_files"
    __table_args__ = (Index("ix_knowledge_files_name", "knowledge_id", "name"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    knowledge_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("library_knowledge.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(300), nullable=False)
    #: rodzaj po zawartości: pdf, docx, doc, png, jpeg, webp, gif, bmp, text
    kind: Mapped[str] = mapped_column(String(12), nullable=False)
    content_type: Mapped[str] = mapped_column(String(120), nullable=False)
    size: Mapped[int] = mapped_column(Integer, nullable=False)
    #: numer bieżącej wersji (rośnie przy podmianie)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    version_id: Mapped[str] = mapped_column(String(36), nullable=False)
    #: opis od człowieka (np. co jest na zdjęciu), trafia do wyszukiwania
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    #: tekst wyciągnięty z bieżącej wersji
    text: Mapped[str] = mapped_column(Text, default="", nullable=False)
    #: uwaga przy wyciąganiu tekstu (skan, stary DOC)
    warning: Mapped[str] = mapped_column(Text, default="", nullable=False)
    pages: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    width: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    height: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_by: Mapped[str] = mapped_column(String(80), default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)
    updated_by: Mapped[str] = mapped_column(String(80), default="", nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), default=utcnow, onupdate=utcnow, nullable=False
    )


class KnowledgeFileVersion(Base):
    """Wersja pliku wiedzy z bajtami. Bieżąca wersja też tu leży."""

    __tablename__ = "knowledge_file_versions"
    __table_args__ = (Index("ix_knowledge_file_versions_file", "file_id", "number"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    file_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("knowledge_files.id", ondelete="CASCADE"), nullable=False
    )
    number: Mapped[int] = mapped_column(Integer, nullable=False)
    name: Mapped[str] = mapped_column(String(300), nullable=False)
    kind: Mapped[str] = mapped_column(String(12), nullable=False)
    content_type: Mapped[str] = mapped_column(String(120), nullable=False)
    size: Mapped[int] = mapped_column(Integer, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    data: Mapped[bytes] = deferred(mapped_column(LargeBinary, nullable=False))
    created_by: Mapped[str] = mapped_column(String(80), default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)


class KnowledgeRelation(Base):
    """Powiązanie wiedzy z tym, co z niej powstało: zgłoszenie, MR, skrypt, plik, odpowiedź."""

    __tablename__ = "knowledge_relations"
    __table_args__ = (
        Index("ix_knowledge_relations_source", "knowledge_id", "created_at"),
        Index("ix_knowledge_relations_value", "value_key"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    knowledge_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("library_knowledge.id", ondelete="CASCADE"), nullable=False
    )
    #: identyfikator dokumentu u źródła (przeżywa ponowne indeksowanie), pusty = całe źródło
    document_ref: Mapped[str] = mapped_column(String(1000), default="", nullable=False)
    #: issue, merge_request, script, file, answer, link, other
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    value: Mapped[str] = mapped_column(String(2000), nullable=False)
    #: znormalizowana wartość do dokładnego szukania i wykrywania powtórek
    value_key: Mapped[str] = mapped_column(String(300), nullable=False)
    title: Mapped[str] = mapped_column(String(300), default="", nullable=False)
    note: Mapped[str] = mapped_column(Text, default="", nullable=False)
    #: human, agent, system (agent w tle)
    origin: Mapped[str] = mapped_column(String(8), default="human", nullable=False)
    created_by: Mapped[str] = mapped_column(String(36), default="", nullable=False)
    agent_id: Mapped[str | None] = mapped_column(String(36))
    run_id: Mapped[str | None] = mapped_column(String(36))
    #: widzi tylko ta osoba i właściciel źródła (agent czytał wcześniej treść o zawężonych odbiorcach). Dla wpisu
    #: agenta w tle (``system``) treść widzi tylko ta osoba, właściciel źródła może go jedynie usunąć
    limited_to: Mapped[str | None] = mapped_column(String(36))
    #: znormalizowany wektor float32 albo brak (bez modelu osadzeń)
    vector: Mapped[bytes | None] = mapped_column(LargeBinary)
    model: Mapped[str] = mapped_column(String(200), default="", server_default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), default=utcnow, onupdate=utcnow, nullable=False
    )


class KnowledgeRestrictedRun(Base):
    """Przebieg agenta, który dostał treść o zawężonych odbiorcach. Jego powiązania nie są dla wszystkich."""

    __tablename__ = "knowledge_restricted_runs"

    run_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)


class KnowledgeUse(Base):
    """Czego przebieg agenta użył z wiedzy (wynik ``knowledge_search`` albo ``knowledge_read``). Z tego agent w tle
    wie, do czego dopisać powiązanie i których przebiegów w ogóle nie czytać."""

    __tablename__ = "knowledge_uses"
    __table_args__ = (Index("ix_knowledge_uses_created", "created_at"),)

    run_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    knowledge_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("library_knowledge.id", ondelete="CASCADE"), primary_key=True
    )
    #: identyfikator dokumentu u źródła
    document_ref: Mapped[str] = mapped_column(String(2000), primary_key=True, default="")
    #: przeczytany w całości (a nie tylko znaleziony)
    read: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)
