# SPDX-License-Identifier: LicenseRef-ABPM
"""Plik w bibliotece: własna kopia pliku wytworzonego przez agenta, niezależna od katalogu roboczego przebiegu."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, UTCDateTime, utcnow
from modules.identity import Audited, Foldered, Owned, Shared, new_id


class LibraryFile(Audited, Owned, Shared, Foldered, Base):
    __tablename__ = "library_files"
    __table_args__ = (
        Index("ix_library_files_owner_created", "owner_id", "created_at"),
        Index("ix_library_files_run", "run_id"),
    )
    folder_scope = "library"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    name: Mapped[str] = mapped_column(String(300), nullable=False)
    media_type: Mapped[str] = mapped_column(
        String(120), default="application/octet-stream", nullable=False
    )
    size: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    #: sha256 treści (bez dubli tego samego pliku w tej samej rozmowie albo tym samym procesie)
    sha256: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    #: chat | process | agent (ręczne uruchomienie agenta, naprawa, delegacja) | tool (zapis przez narzędzie agenta)
    source: Mapped[str] = mapped_column(String(8), default="agent", nullable=False, index=True)
    #: przebieg agenta, z którego pochodzi plik (bez klucza obcego: usunięcie przebiegu nie usuwa pliku)
    run_id: Mapped[str | None] = mapped_column(String(36))
    #: rozmowa albo przebieg procesu, do którego należał przebieg agenta
    source_ref: Mapped[str | None] = mapped_column(String(36))
    agent_id: Mapped[str | None] = mapped_column(String(36))
    #: nazwa agenta z chwili zapisu (agent może zniknąć)
    agent_name: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    #: ścieżka względem katalogu roboczego przebiegu (``/``)
    origin_path: Mapped[str] = mapped_column(String(2000), default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), default=utcnow, nullable=False, index=True
    )
