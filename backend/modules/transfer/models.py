# SPDX-License-Identifier: LicenseRef-ABPM
"""Paczka współdzielenia: zapisany zestaw definicji elementów, do ponownego pobrania w każdej chwili."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, UTCDateTime, utcnow
from modules.identity import Owned, new_id


class TransferPackage(Owned, Base):
    __tablename__ = "transfer_packages"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", server_default="", nullable=False)
    #: skrót zawartości: ``[{kind, name, dependency}]`` (do listy bez wczytywania plików)
    items: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    #: pełny plik paczki (``abpm.package/1``)
    payload: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)
