# SPDX-License-Identifier: LicenseRef-ABPM
"""Wspólne fixtury bliźniaka: funkcja włączona i sieć, w której każda próba wyjścia oblewa test."""

from __future__ import annotations

import _socket
import asyncio
import os
import socket
import subprocess
import sys
from collections.abc import AsyncIterator
from typing import Any

import pytest

from app.core import world
from modules.engine.tests.test_engine import agent_reply  # noqa: F401


@pytest.fixture
async def twin(client):
    """Klient API z włączonym bliźniakiem."""
    r = await client.put("/api/settings/twin.enabled", json={"value": True})
    assert r.status_code == 200, r.text
    return client


class Exits(list[str]):
    """Próby wyjścia, które doszły do systemu. Na końcu testu lista ma być pusta."""


@pytest.fixture
async def exits() -> AsyncIterator[Exits]:
    """Podmienione wyjścia systemowe. Łapią próbę także wtedy, gdy przepuściłby ją hak audytu. Fixtura jest
    asynchroniczna, bo pętla zdarzeń zakłada na Windows własną parę gniazd i musi powstać wcześniej."""
    with pytest.MonkeyPatch.context() as monkeypatch:
        seen = _set_traps(monkeypatch)
        yield seen
    assert list(seen) == [], "Coś wyszło poza bliźniaka"


def _set_traps(monkeypatch: pytest.MonkeyPatch) -> Exits:
    seen = Exits()

    def trap(owner: Any, name: str, audited: str | None) -> None:
        real = getattr(owner, name)

        def blocked(*args: Any, **kwargs: Any) -> Any:
            if world._exempt.get() == "db":
                return real(*args, **kwargs)  # nowe połączenie puli z bazą XBPM (PostgreSQL)
            if audited == "subprocess.Popen" and world._exempt.get() == "script":
                return real(*args, **kwargs)  # proces kroku „Skrypt” (Starlark bez sieci)
            if audited:  # podmieniona funkcja zgłasza to samo zdarzenie audytu, co prawdziwa
                sys.audit(audited, *args)
            seen.append(f"{name} ({audited})")
            raise OSError(f"test: próba wyjścia przez {name}")

        monkeypatch.setattr(owner, name, blocked)

    # najniższy poziom, jaki da się podmienić: wszystko powyżej (httpx, asyncio, sterowniki) działa naprawdę
    trap(socket.socket, "connect", "socket.connect")
    trap(socket.socket, "connect_ex", "socket.connect")
    trap(socket.socket, "sendto", "socket.sendto")
    trap(_socket, "getaddrinfo", "socket.getaddrinfo")
    trap(socket, "gethostbyname", "socket.gethostbyname")
    trap(subprocess.Popen, "__init__", "subprocess.Popen")
    trap(os, "system", "os.system")
    if (
        sys.platform == "win32"
    ):  # pętla proaktora łączy się z pominięciem ``socket.connect`` i bez audytu
        trap(asyncio.ProactorEventLoop, "sock_connect", None)
        trap(asyncio.IocpProactor, "connect", None)
    return seen
