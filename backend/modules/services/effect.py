# SPDX-License-Identifier: LicenseRef-ABPM
"""Port dziennika skutków: co wywołanie operacji zapisu zrobiło poza XBPM.

``ServiceGateway`` zgłasza skutek, a zapisuje go moduł ``effects`` (A41) wpięty w ``app/wiring.py``. To sama
obserwacja: dziennik nie wpływa na wynik wywołania.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Literal, Protocol

from app.core.errors import DomainError
from modules.services.spec import EffectClass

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
    """Jedno wywołanie operacji zapisu, które wyszło (albo mogło wyjść) do usługi."""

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
    outcome: EffectOutcome
    status: int | None
    error: str | None
    started_at: datetime
    duration_ms: int


class EffectJournal(Protocol):
    async def record(self, call: EffectCall) -> None: ...


def maybe_sent(exc: BaseException) -> bool:
    """Czy po tym błędzie żądanie mogło dotrzeć do usługi. Przerwanie i błąd nieznany: mogło."""
    return not isinstance(exc, DomainError) or exc.code in _MAYBE_SENT
