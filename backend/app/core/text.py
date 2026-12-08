# SPDX-License-Identifier: LicenseRef-ABPM
"""Drobne wspólne reguły tekstowe: nazwy zasobów i bezpieczne wyszukiwanie po fragmencie."""

from __future__ import annotations

import re
from typing import Any

from sqlalchemy import ColumnElement, func

# nazwa zasobu konfiguracyjnego (poświadczenie, usługa, dostawca, prompt, szablon, źródło)
NAME = re.compile(r"^[a-z][a-z0-9_.-]{1,119}$")
NAME_RULE = "Nazwa: małe litery, cyfry i . _ - (2–120 znaków)."


def contains(column: Any, query: str) -> ColumnElement[bool]:
    """Wyszukiwanie „zawiera” bez rozróżniania wielkości liter; ``%`` i ``_`` są zwykłymi znakami."""
    needle = query.strip().lower().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return func.lower(column).like(f"%{needle}%", escape="\\")
