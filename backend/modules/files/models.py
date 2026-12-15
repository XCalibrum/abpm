# SPDX-License-Identifier: LicenseRef-ABPM
"""Encja pliku: bajty z nazwą i typem zawartości (odpowiedź usługi, plik dodany do rekordu obiektu)."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import Integer, LargeBinary, String
from sqlalchemy.orm import Mapped, deferred, mapped_column

from app.core.db import Base, UTCDateTime, utcnow
from modules.identity import new_id


class StoredFile(Base):
    __tablename__ = "stored_files"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    name: Mapped[str] = mapped_column(String(300), nullable=False)
    content_type: Mapped[str] = mapped_column(String(120), nullable=False)
    size: Mapped[int] = mapped_column(Integer, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    #: bajty wczytywane dopiero przy pobraniu (lista i opis pliku ich nie potrzebują)
    data: Mapped[bytes] = deferred(mapped_column(LargeBinary, nullable=False))
    #: kto dodał: id użytkownika albo ``service:<id>`` dla odpowiedzi usługi
    created_by: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)


class ElementIcon(Base):
    """Własna ikona elementu (agent, usługa, proces…): gotowy mały obraz, oryginał i kadr do ponownej edycji."""

    __tablename__ = "element_icons"

    kind: Mapped[str] = mapped_column(String(40), primary_key=True)
    element_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    content_type: Mapped[str] = mapped_column(String(40), nullable=False)
    #: obraz wyświetlany na kafelkach (kwadrat przygotowany w przeglądarce)
    data: Mapped[bytes] = deferred(mapped_column(LargeBinary, nullable=False))
    source_type: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    #: oryginał (zmniejszony) do ponownego kadrowania, pusty gdy ikonę ustawiono bez edytora
    source: Mapped[bytes] = deferred(mapped_column(LargeBinary, nullable=False, default=b""))
    #: kadr jako JSON (położenie, powiększenie, obrót) — stan edytora
    crop: Mapped[str] = mapped_column(String(2000), nullable=False, default="")
    updated_by: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), default=utcnow, onupdate=utcnow, nullable=False
    )


class ImageLibraryItem(Base):
    """Zdjęcie z biblioteki: oryginał z wymiarami, zawsze publiczne (adres bez logowania)."""

    __tablename__ = "image_library"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    content_type: Mapped[str] = mapped_column(String(40), nullable=False)
    size: Mapped[int] = mapped_column(Integer, nullable=False)
    width: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    height: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    data: Mapped[bytes] = deferred(mapped_column(LargeBinary, nullable=False))
    owner: Mapped[str] = mapped_column(String(80), nullable=False, default="", index=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), default=utcnow, onupdate=utcnow, nullable=False
    )
