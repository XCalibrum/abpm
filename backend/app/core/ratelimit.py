# SPDX-License-Identifier: LicenseRef-ABPM
"""Prosty limit zapytań w pamięci procesu (okno przesuwne) dla publicznych punktów wejścia.

Limit liczy się osobno na każdy węzeł API — wystarcza jako ochrona przed zalewaniem formularza,
nie jest limitem rozliczeniowym.
"""

from __future__ import annotations

import time
from collections import deque


class RateLimiter:
    def __init__(self, limit: int, window: float = 60.0) -> None:
        self.limit = limit
        self.window = window
        self._hits: dict[str, deque[float]] = {}

    def allow(self, key: str) -> bool:
        """Zapisuje próbę; ``False`` = limit w oknie przekroczony."""
        now = time.monotonic()
        hits = self._hits.setdefault(key, deque())
        while hits and now - hits[0] > self.window:
            hits.popleft()
        if len(hits) >= self.limit:
            return False
        hits.append(now)
        if len(self._hits) > 5000:  # nie rośnij bez końca przy wielu różnych kluczach
            for k in [k for k, h in self._hits.items() if not h or now - h[-1] > self.window]:
                del self._hits[k]
        return True
