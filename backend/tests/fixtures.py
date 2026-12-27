# SPDX-License-Identifier: LicenseRef-ABPM
"""Fixtures współdzielone przez testy modułów."""

from __future__ import annotations

import os
import re
from collections.abc import AsyncIterator
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient, Response

import app.models  # noqa: F401  — rejestruje tabele modułów
from app.core.config import Settings
from app.core.db import Base, Database
from app.core.ratelimit import RateLimiter
from app.main import create_app
from app.wiring import Container, build_container
from modules.external_api import router as ext_router

# Cały zestaw można uruchomić na PostgreSQL: ABPM_TEST_PG_URL=postgresql+asyncpg://…
PG_URL = os.environ.get("ABPM_TEST_PG_URL")


async def _reset(database: Database) -> None:
    async with database.engine.begin() as conn:
        if PG_URL:
            await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)


@pytest.fixture(autouse=True)
def _fresh_rate_limits(monkeypatch: pytest.MonkeyPatch) -> None:
    """Limit punktu tokenu żyje w procesie (jeden na węzeł API). Testy dzielą proces i adres klienta, więc bez
    świeżych liczników logowania z wcześniejszych testów dawały kolejnym ``429 slow_down``."""
    monkeypatch.setattr(ext_router, "_token_by_ip", RateLimiter(ext_router._token_by_ip.limit))
    monkeypatch.setattr(
        ext_router, "_token_by_client", RateLimiter(ext_router._token_by_client.limit)
    )


@pytest.fixture
async def db(tmp_path: Path) -> AsyncIterator[Database]:
    database = Database(PG_URL or f"sqlite+aiosqlite:///{(tmp_path / 'test.db').as_posix()}")
    await _reset(database)
    try:
        yield database
    finally:
        await database.dispose()


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(
        _env_file=None,  # lokalny .env programisty nie może zmieniać wyniku testów
        env="test",
        database_url=PG_URL or f"sqlite+aiosqlite:///{(tmp_path / 'app.db').as_posix()}",
        data_dir=str(tmp_path / "var"),
        # zmyślone nazwy brokerów z testów (bez DNS), sprawdzanie adresów działa dla reszty
        outbound_allow_hosts=["k", "k1", "k2", "rabbit", "mq", "mq.example.com"],
    )


@pytest.fixture
async def container(settings: Settings) -> AsyncIterator[Container]:
    c = build_container(settings)
    c.repair.enabled_override = False  # asystent napraw ma własne testy (modules/repair)
    await _reset(c.db)
    try:
        yield c
    finally:
        await c.close()


@pytest.fixture
async def client(settings: Settings, container: Container) -> AsyncIterator[AsyncClient]:
    app = create_app(settings, container)
    holder: list[AsyncClient] = []

    async def auto_publish(response: Response) -> None:
        """Obiekty i strony po zapisie są od razu opublikowane, żeby starsze testy nie musiały tego robić.
        Testy szkicu wysyłają nagłówek ``x-test-draft``, wtedy nic się nie dzieje."""
        req = response.request
        if req.headers.get("x-test-draft") or response.status_code not in (200, 201):
            return
        match = re.fullmatch(r"/api/(objects|pages)(?:/([^/]+))?", req.url.path)
        if not match or (req.method, bool(match.group(2))) not in {("POST", False), ("PUT", True)}:
            return
        await response.aread()
        target = response.json().get("id")
        if target:
            await holder[0].post(f"/api/{match.group(1)}/{target}/publish", json={})

    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
            event_hooks={"response": [auto_publish]},
        ) as ac,
    ):
        holder.append(ac)
        yield ac
