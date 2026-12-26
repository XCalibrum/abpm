# SPDX-License-Identifier: LicenseRef-ABPM
"""Port dziennika skutków: co wywołanie operacji zapisu zrobiło poza XBPM.

``ServiceGateway`` zgłasza zamiar tuż przed wysłaniem i wynik po odpowiedzi, a zapisuje je moduł ``effects`` (A41)
wpięty w ``app/wiring.py``. Zamiar jest od razu „niepewny”, więc po awarii w trakcie wywołania wpis zostaje i mówi prawdę.
To sama obserwacja: awaria dziennika nie wpływa na wynik wywołania.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Literal, Protocol

from app.core.errors import DomainError
from modules.services.spec import EffectClass

log = logging.getLogger(__name__)

#: ``done`` = usługa potwierdziła zapis, ``uncertain`` = próba nieudana albo bez odpowiedzi (skutek mógł zajść)
EffectOutcome = Literal["done", "uncertain"]

#: błędy, przed którymi żądanie mogło już wyjść. Pozostałe (złe argumenty, brak poświadczenia, blokada adresu)
#: powstają przed wysłaniem, więc nic się na zewnątrz nie stało.
_MAYBE_SENT = frozenset(
    {
        "service.timeout",
        "service.unreachable",
        "service.too_large",
        "services.broker_publish",
    }
)


@dataclass(frozen=True)
class EffectCall:
    """Jedno wywołanie operacji zapisu, które za chwilę wyjdzie do usługi."""

    #: przebieg agenta albo (krok „Wywołaj usługę”) przebieg procesu
    run_id: str
    #: rekord kroku procesu, gdy wywołuje go silnik
    step_run_id: str | None
    service_id: str
    service_name: str
    operation: str
    title: str
    effect_class: EffectClass
    args: dict[str, Any]
    started_at: datetime


@dataclass(frozen=True)
class EffectResult:
    """Czym skończyło się wywołanie, które wyszło (albo mogło wyjść)."""

    outcome: EffectOutcome
    status: int | None = None
    error: str | None = None
    duration_ms: int = 0


class EffectJournal(Protocol):
    async def begin(self, call: EffectCall) -> str | None:
        """Zapis zamiaru jako „niepewny”. Zwraca numer wpisu albo ``None``, gdy wywołanie nie należy do przebiegu."""
        ...

    async def finish(
        self, effect_id: str | None, call: EffectCall, result: EffectResult | None
    ) -> None:
        """Wynik wywołania. ``None``: nic nie wyszło, więc wpis znika. Bez ``effect_id`` (zamiar się nie zapisał)
        zakłada cały wpis."""
        ...


async def note_begin(journal: EffectJournal | None, call: EffectCall | None) -> str | None:
    """Zamiar przed wysłaniem. Błąd dziennika zostaje w logu, bo to obserwacja, a nie warunek wywołania."""
    if journal is None or call is None:
        return None
    try:
        return await journal.begin(call)
    except Exception:
        log.warning(
            "Nie zapisano zamiaru %s przebiegu %s", call.operation, call.run_id, exc_info=True
        )
        return None


async def note_finish(
    journal: EffectJournal | None,
    effect_id: str | None,
    call: EffectCall | None,
    result: EffectResult | None,
) -> None:
    """Wynik po wywołaniu. Po błędzie dziennika zostaje wpis „niepewny” z zapisu zamiaru."""
    if journal is None or call is None or (effect_id is None and result is None):
        return
    try:
        await journal.finish(effect_id, call, result)
    except Exception:
        log.warning(
            "Nie zapisano skutku %s przebiegu %s", call.operation, call.run_id, exc_info=True
        )


def maybe_sent(exc: BaseException) -> bool:
    """Czy po tym błędzie żądanie mogło dotrzeć do usługi. Przerwanie i błąd nieznany: mogło."""
    return not isinstance(exc, DomainError) or exc.code in _MAYBE_SENT
