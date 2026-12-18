# SPDX-License-Identifier: LicenseRef-ABPM
"""Katalogi serwera, które wolno udostępnić agentom i indeksowi wiedzy (źródło wiedzy „katalog”).

Katalog danych XBPM (baza SQLite, plik klucza ``secret.key``, katalogi przebiegów innych osób, sekrety serwerów
MCP) nigdy nie trafia do agenta ani do indeksu, także jako katalog nadrzędny. Gdy administrator poda
``ABPM_KNOWLEDGE_DIRS``, źródło musi leżeć w jednym z tych katalogów. Bez tej listy katalog na serwerze
wskazuje tylko administrator (uprawnienie ``server.files``).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class _Config:
    data_dir: Path | None = None
    allowed: list[Path] = field(default_factory=list)


_config = _Config()


def configure(data_dir: str, allowed: Sequence[str] = ()) -> None:
    _config.data_dir = Path(data_dir).resolve()
    _config.allowed = [Path(a).resolve() for a in allowed if a.strip()]


def _resolve(path: str) -> Path | None:
    text = path.strip()
    if not text:
        return None
    try:
        return Path(text).resolve()
    except (OSError, ValueError):
        return None


def touches_data_dir(path: str) -> bool:
    """Czy katalog jest katalogiem danych, leży w nim albo go zawiera (nieczytelna ścieżka = tak)."""
    resolved = _resolve(path)
    if resolved is None:
        return True
    data = _config.data_dir
    if data is None:
        return False
    return resolved == data or resolved.is_relative_to(data) or data.is_relative_to(resolved)


def problem(path: str, *, admin: bool) -> str | None:
    """Powód odmowy zapisu źródła „katalog” albo ``None``, gdy katalog można udostępnić."""
    resolved = _resolve(path)
    if resolved is None or not Path(path.strip()).is_absolute():
        return "Podaj pełną ścieżkę katalogu na serwerze."
    if touches_data_dir(path):
        return (
            "Tego katalogu nie można udostępnić, bo zawiera dane XBPM (bazę, klucz, pracę agentów)."
        )
    if _config.allowed:
        if not any(resolved == a or resolved.is_relative_to(a) for a in _config.allowed):
            return "Katalog musi leżeć w jednym z katalogów dozwolonych przez administratora."
        return None
    if not admin:
        return "Katalog na serwerze może wskazać tylko administrator."
    return None
