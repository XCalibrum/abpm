# SPDX-License-Identifier: LicenseRef-ABPM
"""Goście jednego elementu (``kind`` i ``subject_id``, np. usługa wyzwalająca). Moduł nie zna tego elementu."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, ForeignKey, Index, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, UTCDateTime, utcnow
from modules.identity import new_id


class GuestAccess(Base):
    """Ustawienia dostępu gości. Brak wiersza = wartości domyślne."""

    __tablename__ = "guest_access"

    kind: Mapped[str] = mapped_column(String(16), primary_key=True)
    subject_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    config: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)


class Guest(Base):
    __tablename__ = "guests"
    __table_args__ = (
        UniqueConstraint("kind", "subject_id", "email", name="uq_guests_email"),
        Index("ix_guests_send_due", "send_due_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    kind: Mapped[str] = mapped_column(String(16))
    subject_id: Mapped[str] = mapped_column(String(36))
    #: małymi literami
    email: Mapped[str] = mapped_column(String(254))
    name: Mapped[str] = mapped_column(String(200), default="")
    language: Mapped[str] = mapped_column(String(12), default="")
    #: rekord obiektu, z którego pochodzi gość (``None`` = wpisany ręcznie)
    record_id: Mapped[str | None] = mapped_column(String(36), default=None)
    active: Mapped[bool] = mapped_column(default=True)

    #: skrót do sprawdzania i wersja zaszyfrowana do pokazania i wysłania
    code_hash: Mapped[str | None] = mapped_column(String(64), default=None)
    code_sealed: Mapped[str | None] = mapped_column(String(200), default=None)
    code_expires_at: Mapped[datetime | None] = mapped_column(UTCDateTime, default=None)
    failures: Mapped[int] = mapped_column(default=0)
    locked_until: Mapped[datetime | None] = mapped_column(UTCDateTime, default=None)
    last_login_at: Mapped[datetime | None] = mapped_column(UTCDateTime, default=None)

    #: wysyłka kodu: "" (nic), queued, sent, error
    send_state: Mapped[str] = mapped_column(String(8), default="")
    send_due_at: Mapped[datetime | None] = mapped_column(UTCDateTime, default=None)
    send_tries: Mapped[int] = mapped_column(default=0)
    send_error: Mapped[str] = mapped_column(String(300), default="")
    #: ostatnia prośba o wysyłkę (najwyżej raz na minutę do jednej osoby)
    send_requested_at: Mapped[datetime | None] = mapped_column(UTCDateTime, default=None)
    sent_at: Mapped[datetime | None] = mapped_column(UTCDateTime, default=None)

    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    created_by: Mapped[str | None] = mapped_column(String(36), default=None)


class GuestSession(Base):
    __tablename__ = "guest_sessions"

    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    guest_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("guests.id", ondelete="CASCADE"), index=True
    )
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime, index=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
