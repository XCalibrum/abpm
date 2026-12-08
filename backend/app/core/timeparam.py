# SPDX-License-Identifier: LicenseRef-ABPM
"""Parametry czasu z zapytań HTTP: data bez strefy oznacza UTC (jedna reguła dla wszystkich filtrów)."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Annotated

from pydantic import AfterValidator


def assume_utc(value: datetime | None) -> datetime | None:
    """Naiwna data = UTC; data ze strefą jest przeliczana na UTC (zakres poza kalendarzem → 422)."""
    if value is None:
        return None
    try:
        if value.tzinfo is None:
            return value.replace(tzinfo=UTC)
        return value.astimezone(UTC)
    except (OverflowError, ValueError):
        raise ValueError("Podaj datę z zakresu kalendarza (lata 0001–9999).") from None


# filtr „od/do” — opcjonalna data; bez strefy jest traktowana jako UTC
OptUtc = Annotated[datetime | None, AfterValidator(assume_utc)]
