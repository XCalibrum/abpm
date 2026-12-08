# SPDX-License-Identifier: LicenseRef-ABPM
"""Tryb dwuwęzłowy: węzeł standby nie robi pracy w tle, dopóki nadzorca go nie przejmie."""

from __future__ import annotations

from collections.abc import AsyncIterator
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient

from app.core.config import Settings
from app.main import create_app
from app.wiring import Container, build_container

TOKEN = {"X-Node-Token": "sekret-wezla"}


@pytest.fixture
async def standby(tmp_path: Path) -> AsyncIterator[AsyncClient]:
    settings = Settings(
        env="test",
        database_url=f"sqlite+aiosqlite:///{(tmp_path / 'n.db').as_posix()}",
        data_dir=str(tmp_path / "var"),
        node_role="standby",
        node_token="sekret-wezla",  # type: ignore[arg-type]
    )
    c: Container = build_container(settings)
    async with c.db.engine.begin() as conn:
        from app.core.db import Base

        await conn.run_sync(Base.metadata.create_all)
    app = create_app(settings, c)
    async with (
        app.router.lifespan_context(app),
        AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac,
    ):
        yield ac


async def test_standby_does_no_background_work_until_promoted_then_demoted(standby):
    health = (await standby.get("/api/health")).json()
    assert health["role"] == "standby" and health["engine_active"] == 0
    assert (await standby.post("/api/internal/promote", headers=TOKEN)).json() == {
        "role": "primary"
    }
    assert (await standby.get("/api/health")).json()["role"] == "primary"
    # idempotentne: drugie przejęcie nie uruchamia drugiego zegara
    assert (await standby.post("/api/internal/promote", headers=TOKEN)).status_code == 200
    assert (await standby.post("/api/internal/demote", headers=TOKEN)).json() == {"role": "standby"}
    assert (await standby.get("/api/health")).json()["role"] == "standby"


async def test_internal_endpoints_need_token(standby, client):
    assert (await standby.post("/api/internal/promote")).status_code == 403
    assert (
        await standby.post("/api/internal/promote", headers={"X-Node-Token": "zly"})
    ).status_code == 403
    # bez ABPM_NODE_TOKEN endpointy nie istnieją
    assert (await client.post("/api/internal/promote", headers=TOKEN)).status_code == 404


async def test_primary_node_is_default_and_reports_role(client):
    assert (await client.get("/api/health")).json()["role"] == "primary"
