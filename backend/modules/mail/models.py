# SPDX-License-Identifier: LicenseRef-ABPM
"""Konfiguracja konta pocztowego (SMTP), przez które XBPM wysyła wiadomości."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, UTCDateTime, utcnow


class MailSettings(Base):
    """Jeden wiersz. Bez sekretów: logowanie wskazuje Poświadczenie z sejfu (``config.credential_id``).

    ``config["design"]`` to wygląd wiadomości i własne teksty (``design.py``).
    """

    __tablename__ = "mail_settings"

    id: Mapped[str] = mapped_column(String(16), primary_key=True)
    config: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)
