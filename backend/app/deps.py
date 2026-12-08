# SPDX-License-Identifier: LicenseRef-ABPM
"""Zależności FastAPI wspólne dla routerów modułów (dostęp do kontenera i sesji DB)."""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import TYPE_CHECKING, cast

from fastapi import Request
from sqlalchemy.ext.asyncio import AsyncSession

if TYPE_CHECKING:
    from app.wiring import Container


def get_container(request: Request) -> Container:
    return cast("Container", request.app.state.container)


async def db_session(request: Request) -> AsyncIterator[AsyncSession]:
    container = get_container(request)
    async with container.db.sessionmaker() as session:
        yield session


def client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


def page_params(limit: int, offset: int, max_limit: int = 200) -> tuple[int, int]:
    return max(1, min(limit, max_limit)), max(0, offset)
