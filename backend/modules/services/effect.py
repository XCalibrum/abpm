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

import httpx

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
    #: ``service`` albo ``mail`` (wiadomość agenta, moduł ``mail``)
    kind: str = "service"
    #: środowisko, o które prosił wywołujący (puste = domyślne usługi)
    environment: str = ""
    #: środowisko, do którego wywołanie naprawdę idzie
    used_environment: str = ""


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


@dataclass(frozen=True)
class Held:
    """Skutek odłożony do poczekalni: jeszcze nic nie wyszło."""

    id: str
    number: str
    send_at: datetime


@dataclass(frozen=True)
class Release:
    """Zgoda poczekalni na wysłanie skutku. ``scope`` to odcisk usługi i operacji z chwili odłożenia."""

    id: str
    scope: str


class EffectHold(Protocol):
    """Poczekalnia. W odróżnieniu od dziennika jej błąd zatrzymuje wywołanie: nic wtedy nie wychodzi."""

    async def hold(
        self, call: EffectCall, *, minutes: int, scope: str = "", effect_id: str | None = None
    ) -> Held | None:
        """Odkłada skutek. ``None``: krok procesu ma wyjątek, wyślij od razu."""
        ...

    async def claim(self, effect_id: str) -> None:
        """Tuż przed wysłaniem. Rzuca wyjątek, gdy skutek zatrzymano albo wysyła go inny węzeł."""
        ...


def held_result(held: Held) -> dict[str, Any]:
    """Odpowiedź ``ServiceGateway.call`` dla odłożonego skutku."""
    return {
        "status": None,
        "ok": True,
        "body": None,
        "held": {"id": held.id, "number": held.number, "send_at": held.send_at.isoformat()},
    }


def held_message(held: dict[str, Any]) -> str:
    """Co ma wiedzieć agent. Bez obietnicy sukcesu i z zakazem powtórki."""
    return (
        f"Operacja czeka w poczekalni pod numerem {held['number']} i wyjdzie najwcześniej {held['send_at']}. Człowiek "
        "może ją do tego czasu zatrzymać. Jeszcze nic się nie stało i w tym uruchomieniu nie poznasz wyniku. "
        "Nie powtarzaj wywołania i nie pisz, że się udało. Napisz, że czeka, i podaj numer."
    )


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
    """Czy po tym błędzie żądanie mogło dotrzeć do usługi. Przerwanie i błąd nieznany: mogło. Nienawiązane połączenie:
    nie mogło."""
    if isinstance(exc.__cause__, httpx.ConnectError | httpx.ConnectTimeout):
        return False
    return not isinstance(exc, DomainError) or exc.code in _MAYBE_SENT
