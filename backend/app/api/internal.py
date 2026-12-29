# SPDX-License-Identifier: LicenseRef-ABPM
"""Sterowanie węzłem w trybie dwuwęzłowym (`npm run dev`): przejęcie i oddanie pracy w tle.

Tylko dla nadzorcy na tej samej maszynie: wymaga nagłówka ``X-Node-Token`` zgodnego z ``ABPM_NODE_TOKEN``
(bez tokena w konfiguracji endpointy są wyłączone — 404).
"""

from __future__ import annotations

import asyncio
import hmac
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Header, Request

from app import run_retention
from app.core.errors import DomainError
from app.deps import get_container
from modules import chat, external_api, library, traces
from modules.addons.router import connect_triggers

router = APIRouter(prefix="/internal", tags=["internal"], include_in_schema=False)


def _check(request: Request, token: str | None) -> None:
    expected = get_container(request).settings.node_token
    if expected is None:
        raise DomainError("not_found", "Nie znaleziono.", status_code=404)
    if not token or not hmac.compare_digest(token, expected.get_secret_value()):
        raise DomainError("forbidden", "Brak dostępu.", status_code=403)


async def start_background(app_state: Any) -> None:
    """Odzyskuje przerwane przebiegi i uruchamia zegar silnika — tylko węzeł, który jest właścicielem pracy."""
    c = app_state.container
    if getattr(app_state, "ticker", None) is not None:
        return
    await c.runs.recover()
    await c.engine.recover()
    app_state.ticker = asyncio.create_task(c.engine.loop())
    # uruchomienia agentów porzucone przez węzeł, który zginął (silnik procesów robi to w swoim cyklu)
    app_state.runs_recover_ticker = asyncio.create_task(c.runs.recover_loop())
    # wyzwalacze (harmonogram, zdarzenia, Kafka) pracują tylko na węźle prowadzącym pracę w tle
    connect_triggers(app_state)
    app_state.trigger_ticker = asyncio.create_task(c.triggers.loop())
    # indeks „Dane z XBPM” (osadzenia rekordów) też tylko tu
    app_state.vector_ticker = asyncio.create_task(c.vectors.loop())
    # sprawdzanie zmian w źródłach wiedzy (A27)
    app_state.source_ticker = asyncio.create_task(c.sources.loop())
    # agent w tle dopisujący powiązania wiedzy (A50), domyślnie wyłączony w Ustawieniach
    app_state.harvest_ticker = asyncio.create_task(c.harvester.loop())
    # czyszczenie rozmów starszych niż miesiąc (poza ulubionymi)
    app_state.chat_ticker = asyncio.create_task(chat.purge_loop(c.db.sessionmaker, c.runs))
    # powiadomienia push dla aplikacji na telefon (gdy administrator je włączył)
    app_state.push_ticker = asyncio.create_task(external_api.push_loop(c.db.sessionmaker))
    # biblioteka plików: jednorazowe dociągnięcie starych artefaktów, potem czyszczenie po czasie przechowywania
    app_state.library_ticker = asyncio.create_task(
        library.sweep_loop(c.db.sessionmaker, Path(c.settings.data_dir), c.runs.runs_dir)
    )
    # stare katalogi przebiegów i domy usuniętych agentów
    app_state.prune_ticker = asyncio.create_task(
        run_retention.prune_loop(c.db.sessionmaker, c.settings)
    )
    # wyniki odczytów po czasie ważności
    app_state.trace_ticker = asyncio.create_task(traces.purge_loop(c.db.sessionmaker))
    # przewidywania dla zadań, które powstały tuż przed zatrzymaniem węzła (A48)
    app_state.autonomy_ticker = asyncio.create_task(c.autonomy.loop())
    # poczekalnia skutków: wysyłka po czasie i porządki po awariach
    app_state.effect_ticker = asyncio.create_task(c.waiting.loop())
    # ponowienia wysyłki kodów gości i wygasłe sesje (A52)
    app_state.guest_ticker = asyncio.create_task(c.guests.loop())


#: ile najwyżej ``demote`` czeka na przerwane pętle
DEMOTE_WAIT_SECONDS = 5.0


def stop_background(app_state: Any) -> list[asyncio.Task[Any]]:
    """Zatrzymuje pętle pracy w tle. Zwraca przerwane zadania, żeby zamknięcie aplikacji mogło na nie poczekać
    (pętla przerwana w połowie zapytania do bazy po zamknięciu puli połączeń czekałaby w nieskończoność)."""
    stopped: list[asyncio.Task[Any]] = []
    for attr in (
        "ticker",
        "runs_recover_ticker",
        "vector_ticker",
        "trigger_ticker",
        "source_ticker",
        "harvest_ticker",
        "chat_ticker",
        "prune_ticker",
        "library_ticker",
        "push_ticker",
        "trace_ticker",
        "autonomy_ticker",
        "effect_ticker",
        "guest_ticker",
    ):
        task = getattr(app_state, attr, None)
        if task is not None:
            task.cancel()
            stopped.append(task)
            setattr(app_state, attr, None)
    if stopped and getattr(app_state, "container", None) is not None:
        shutdown = asyncio.ensure_future(app_state.container.triggers.shutdown())
        shutdown.add_done_callback(lambda _t: None)
        stopped.append(shutdown)
    return stopped


@router.post("/promote")
async def promote(
    request: Request, x_node_token: str | None = Header(default=None)
) -> dict[str, str]:
    _check(request, x_node_token)
    await start_background(request.app.state)
    return {"role": "primary"}


@router.post("/demote")
async def demote(
    request: Request, x_node_token: str | None = Header(default=None)
) -> dict[str, str]:
    """Węzeł kończy bieżącą pracę, ale nie budzi już przebiegów (zegar wyłączony). Strumienie na żywo
    dostają ``bye`` i łączą się z nowym węzłem (proxy kieruje już ruch tam), więc nie wstrzymują wygaszania."""
    _check(request, x_node_token)
    stopped = stop_background(request.app.state)
    await request.app.state.container.runs.live.close()
    if (
        stopped
    ):  # pętla przerwana w połowie zapytania musi zamknąć połączenie, zanim węzeł zamknie bazę
        await asyncio.wait(stopped, timeout=DEMOTE_WAIT_SECONDS)
    return {"role": "standby"}
