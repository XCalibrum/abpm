# SPDX-License-Identifier: LicenseRef-ABPM
"""Komendy lokalne dozwolone dla agentów (definiuje je administrator)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, Boolean, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, UTCDateTime, utcnow


class LocalCommand(Base):
    __tablename__ = "local_commands"

    #: identyfikator (slug) jest też nazwą narzędzia ``cmd_<id>`` i wpisem ``cmd:<id>`` w skillu
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    spec: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)
    updated_by: Mapped[str | None] = mapped_column(String(80))
