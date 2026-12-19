# SPDX-License-Identifier: LicenseRef-ABPM
"""Języki interfejsu i nadpisania tekstów (wartości edytowane w aplikacji ponad słownikami z kodu)."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, UTCDateTime, utcnow


class UiLanguage(Base):
    __tablename__ = "ui_languages"

    code: Mapped[str] = mapped_column(String(16), primary_key=True)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    #: pl i en mają słowniki w kodzie, nie da się ich usunąć
    builtin: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    #: 1 albo 2 = jeden z dwóch głównych języków (przełącznik w menu), puste = język dodatkowy
    slot: Mapped[int | None] = mapped_column(Integer, nullable=True)


class UiTranslation(Base):
    __tablename__ = "ui_translations"

    locale: Mapped[str] = mapped_column(String(16), primary_key=True)
    key: Mapped[str] = mapped_column(String(200), primary_key=True)
    value: Mapped[str] = mapped_column(Text, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), default=utcnow, onupdate=utcnow, nullable=False
    )


class FieldTranslation(Base):
    """Wartość pola użytkownika (np. nazwa agenta) w innym języku. ``ref`` wskazuje pole, np. ``agent:<id>:name``."""

    __tablename__ = "field_translations"

    ref: Mapped[str] = mapped_column(String(200), primary_key=True)
    locale: Mapped[str] = mapped_column(String(16), primary_key=True)
    value: Mapped[str] = mapped_column(Text, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), default=utcnow, onupdate=utcnow, nullable=False
    )
