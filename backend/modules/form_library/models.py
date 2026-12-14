# SPDX-License-Identifier: LicenseRef-ABPM
"""Szablon formularza: formularz razem z danymi, którymi ma się wypełnić."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, UTCDateTime, utcnow
from modules.identity import Audited, Foldered, Owned, Shared, new_id


class FormTemplate(Audited, Owned, Shared, Foldered, Base):
    __tablename__ = "form_templates"
    __table_args__ = (UniqueConstraint("owner_id", "name"),)
    folder_scope = "forms"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", server_default="", nullable=False)
    #: ``forms.Form`` jako JSON (tylko pola, które wypełnia człowiek)
    form: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    #: dane szablonu: klucz pola → wartość
    values: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), default=utcnow, onupdate=utcnow, nullable=False
    )
