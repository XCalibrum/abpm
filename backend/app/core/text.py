# SPDX-License-Identifier: LicenseRef-ABPM
"""Drobne wspólne reguły tekstowe: nazwy zasobów i bezpieczne wyszukiwanie po fragmencie."""

from __future__ import annotations

import re
from typing import Any

from sqlalchemy import ColumnElement, Text, func
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.sql.compiler import SQLCompiler
from sqlalchemy.sql.functions import FunctionElement

# nazwa zasobu konfiguracyjnego (poświadczenie, usługa, dostawca, prompt, szablon, źródło)
NAME = re.compile(r"^[a-z][a-z0-9_.-]{1,119}$")
NAME_RULE = "Nazwa: małe litery, cyfry i . _ - (2–120 znaków)."


class ulower(FunctionElement[str]):
    """``lower`` z polskimi literami także w SQLite (wbudowane zmienia tylko ASCII, funkcja z ``app.core.db``)."""

    type = Text()
    inherit_cache = True


@compiles(ulower)
def _ulower(element: ulower, compiler: SQLCompiler, **kw: Any) -> str:
    return f"lower({compiler.process(element.clauses, **kw)})"


@compiles(ulower, "sqlite")
def _ulower_sqlite(element: ulower, compiler: SQLCompiler, **kw: Any) -> str:
    return f"abpm_lower({compiler.process(element.clauses, **kw)})"


def folded(column: Any, needle: str) -> Any:
    """Kolumna małymi literami do porównania z ``needle`` (już małymi). Fraza czysto ASCII nie trafi w litery spoza
    ASCII, więc wystarcza szybkie wbudowane ``lower``."""
    return func.lower(column) if needle.isascii() else ulower(column)


def contains(column: Any, query: str) -> ColumnElement[bool]:
    """Wyszukiwanie „zawiera” bez rozróżniania wielkości liter; ``%`` i ``_`` są zwykłymi znakami."""
    needle = query.strip().lower().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    found: ColumnElement[bool] = folded(column, needle).like(f"%{needle}%", escape="\\")
    return found
