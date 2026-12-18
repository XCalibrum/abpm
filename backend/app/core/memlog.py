# SPDX-License-Identifier: LicenseRef-ABPM
"""Ostatnie wiersze dziennika w pamięci: administrator czyta je w Ustawieniach, bez dostępu do serwera.

Bufor kołowy (najnowsze ``CAPACITY`` wierszy tego procesu). Tokeny w ścieżkach maskuje filtr dziennika dostępu,
a komunikaty błędów domenowych nie zawierają haseł. Stacktrace nie trafia do bufora (zostaje w pliku/konsoli).
"""

from __future__ import annotations

import logging
from collections import deque
from datetime import UTC, datetime
from typing import Any

CAPACITY = 1000
_buffer: deque[dict[str, Any]] = deque(maxlen=CAPACITY)


class MemoryHandler(logging.Handler):
    def emit(self, record: logging.LogRecord) -> None:
        try:
            _buffer.append(
                {
                    "time": datetime.fromtimestamp(record.created, UTC).isoformat(
                        timespec="seconds"
                    ),
                    "level": record.levelname,
                    "logger": record.name,
                    "message": record.getMessage()[:2000],
                }
            )
        except Exception:  # dziennik nigdy nie psuje żądania
            self.handleError(record)


def install() -> None:
    """Podpina bufor do korzenia raz (kolejne ``create_app`` w testach go nie powielają)."""
    root = logging.getLogger()
    if not any(isinstance(h, MemoryHandler) for h in root.handlers):
        h = MemoryHandler(logging.INFO)
        root.addHandler(h)
    # uvicorn.access ma własny handler i nie propaguje do korzenia: bez niego bufor nie widzi żądań
    # (świadomie pomijamy: wystarczą ostrzeżenia i błędy aplikacji)


def recent(*, level: str = "", q: str = "", limit: int = 200) -> list[dict[str, Any]]:
    """Najnowsze na końcu. ``level``: najniższy poziom (INFO, WARNING, ERROR), ``q``: fragment tekstu."""
    floor = getattr(logging, level.upper(), 0) if level else 0
    needle = q.lower()
    rows = [
        r
        for r in _buffer
        if getattr(logging, r["level"], 0) >= (floor if isinstance(floor, int) else 0)
        and (not needle or needle in (r["message"] + " " + r["logger"]).lower())
    ]
    return rows[-max(1, min(limit, CAPACITY)) :]
