# SPDX-License-Identifier: LicenseRef-ABPM
"""Wielowęzłowość: tożsamość węzła, dzierżawy przebiegów i wybór lidera pracy w tle (ADR-005).

Każdy węzeł API ma losowy identyfikator na czas życia procesu. Przebieg (agenta albo procesu), który węzeł
prowadzi, ma ``owner_node`` i ``lease_until`` odnawiane co ``RENEW_SECONDS``. Wiersz z wygasłą dzierżawą
uznajemy za porzucony (węzeł zginął) i może go przejąć dowolny węzeł. Praca w tle (zegary, wyzwalacze,
indeksy) idzie tylko na węźle, który trzyma dzierżawę ``background`` w tabeli ``node_leases``.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta

from sqlalchemy import String, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, UTCDateTime, utcnow

NODE_ID = f"n-{uuid.uuid4().hex[:12]}"
#: po tylu sekundach bez odnowienia przebieg uznaje się za porzucony
LEASE_SECONDS = 30.0
RENEW_SECONDS = 5.0
BACKGROUND = "background"

__all__ = [
    "BACKGROUND",
    "LEASE_SECONDS",
    "NODE_ID",
    "RENEW_SECONDS",
    "NodeLease",
    "lease_until",
    "try_acquire",
]


def lease_until(now: datetime | None = None) -> datetime:
    return (now or utcnow()) + timedelta(seconds=LEASE_SECONDS)


class NodeLease(Base):
    """Jedna nazwana dzierżawa (``background``): kto prowadzi pracę w tle całego klastra."""

    __tablename__ = "node_leases"

    name: Mapped[str] = mapped_column(String(40), primary_key=True)
    node_id: Mapped[str] = mapped_column(String(40), nullable=False)
    until: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)


async def try_acquire(
    sessionmaker: async_sessionmaker[AsyncSession], name: str = BACKGROUND, node_id: str = NODE_ID
) -> bool:
    """Zajmuje albo odnawia dzierżawę. ``True`` = ten węzeł jest teraz liderem."""
    now = utcnow()
    until = lease_until(now)
    async with sessionmaker() as s:
        res = await s.execute(
            update(NodeLease)
            .where(
                NodeLease.name == name,
                (NodeLease.node_id == node_id) | (NodeLease.until < now),
            )
            .values(node_id=node_id, until=until)
        )
        await s.commit()
        if res.rowcount == 1:  # type: ignore[attr-defined]
            return True
        try:
            s.add(NodeLease(name=name, node_id=node_id, until=until))
            await s.commit()
            return True
        except IntegrityError:  # inny węzeł był pierwszy albo trzyma ważną dzierżawę
            await s.rollback()
            return False


async def release(
    sessionmaker: async_sessionmaker[AsyncSession], name: str = BACKGROUND, node_id: str = NODE_ID
) -> None:
    """Oddaje dzierżawę przy zamknięciu, żeby następca nie czekał na wygaśnięcie."""
    async with sessionmaker() as s:
        await s.execute(
            update(NodeLease)
            .where(NodeLease.name == name, NodeLease.node_id == node_id)
            .values(until=utcnow() - timedelta(seconds=1))
        )
        await s.commit()
