# SPDX-License-Identifier: LicenseRef-ABPM
"""Konfiguracja konta pocztowego (SMTP), przez które XBPM wysyła wiadomości."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import JSON, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, UTCDateTime, utcnow


class MailSettings(Base):
    """Jeden wiersz. Hasło do skrzynki zaszyfrowane, API go nie zwraca."""

    __tablename__ = "mail_settings"

    id: Mapped[str] = mapped_column(String(16), primary_key=True)
    config: Mapped[dict[str, str | int | bool]] = mapped_column(JSON, default=dict, nullable=False)
    secret: Mapped[dict[str, str] | None] = mapped_column(JSON(none_as_null=True), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)
