# SPDX-License-Identifier: LicenseRef-ABPM
"""Encje bramy MCP: przepustka uruchomienia (token → dozwolone narzędzia) i zewnętrzne serwery MCP."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, UTCDateTime, utcnow
from modules.identity import Audited, Foldered, Owned, Shared, new_id


class McpGrant(Base):
    """Przepustka dla jednego uruchomienia agenta: hash tokenu, dozwolone narzędzia, ważność."""

    __tablename__ = "mcp_grants"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    run_id: Mapped[str | None] = mapped_column(String(36), index=True)
    agent_id: Mapped[str | None] = mapped_column(String(36))
    #: człowiek, który uruchomił przebieg (jego uprawnienia obowiązują narzędzia zapisu — A21); stare przepustki: brak
    user_id: Mapped[str | None] = mapped_column(String(36))
    #: lista ``{"service_id": …, "operation": …}`` — narzędzia usług dozwolone w tym uruchomieniu
    tools: Mapped[list[Any]] = mapped_column(JSON, default=list, nullable=False)
    #: nazwy wbudowanych narzędzi XBPM (np. ``memory_search`` — A12)
    builtins: Mapped[list[Any]] = mapped_column(JSON, default=list, nullable=False)
    #: numer ostatniego wyniku narzędzia w sesji agenta (``t1``, ``t2``…), na który agent powołuje się w dowodzie.
    #: Puste = wyniki bez numerów
    result_no: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(UTCDateTime())


class McpServer(Audited, Owned, Shared, Foldered, Base):
    """Zewnętrzny serwer MCP: polecenie (stdio) albo adres (HTTP); narzędzia z ostatniego wykrycia."""

    __tablename__ = "mcp_servers"
    folder_scope = "mcp"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    transport: Mapped[str] = mapped_column(String(8), nullable=False)  # stdio | http
    command: Mapped[str | None] = mapped_column(String(500))
    args: Mapped[list[Any]] = mapped_column(JSON, default=list, nullable=False)
    #: zmienne środowiskowe: nazwa → zaszyfrowana wartość (``crypto.seal``), nigdy nie wracają z API
    env_sealed: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    url: Mapped[str | None] = mapped_column(String(2000))
    credential_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("credentials.id", ondelete="RESTRICT"), index=True
    )
    tools: Mapped[list[Any]] = mapped_column(JSON, default=list, nullable=False)
    discovered_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    last_error: Mapped[str | None] = mapped_column(Text)
    #: pakiet katalogu, z którego powstał serwer (instalacja z katalogu), i jego wersja w chwili instalacji
    package_slug: Mapped[str | None] = mapped_column(String(80), index=True)
    package_version: Mapped[str | None] = mapped_column(String(32))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)


class McpPackage(Base):
    """Pakiet MCP dodany przez import (``abpm.mcp-package/1``). Pakiety wbudowane żyją w ``package_data``.

    Dokument niesie tylko konfigurację i metadane: nigdy wartości sekretów.
    """

    __tablename__ = "mcp_packages"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    slug: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    doc: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    source: Mapped[str] = mapped_column(String(16), default="import", nullable=False)
    owner_id: Mapped[str | None] = mapped_column(String(36))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)
