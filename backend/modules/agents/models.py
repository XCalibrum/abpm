# SPDX-License-Identifier: LicenseRef-ABPM
"""Encje agenta: bieżąca konfiguracja (bloczki), migawki wersji i biblioteka (skille, wiedza)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, UTCDateTime, utcnow
from modules.identity import Audited, Classified, Owned, new_id


class Agent(Audited, Owned, Classified, Base):
    __tablename__ = "agents"
    folder_scope = "agents"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    #: ``AgentSpec`` (JSON) — źródło prawdy konfiguracji
    spec: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    #: child agent: rodzic, od którego dziedziczy konfigurację (``spec`` = konfiguracja efektywna)
    parent_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("agents.id", ondelete="RESTRICT"), index=True
    )
    #: tylko pola zmienione przez childa (puste dla zwykłego agenta)
    overrides: Mapped[dict[str, Any]] = mapped_column(
        JSON, default=dict, server_default="{}", nullable=False
    )
    #: agent systemowy (np. ``page_helper``): utrzymuje go XBPM, nie widać go w katalogu agentów
    system_key: Mapped[str | None] = mapped_column(String(40), unique=True, index=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), default=utcnow, onupdate=utcnow, nullable=False
    )


class AgentVersion(Base):
    """Migawka konfiguracji po każdym zapisie — uruchomienie (A09) przypina wersję."""

    __tablename__ = "agent_versions"
    __table_args__ = (UniqueConstraint("agent_id", "version"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    agent_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("agents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    spec: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)
    created_by: Mapped[str | None] = mapped_column(String(36))


class LibrarySkill(Audited, Owned, Classified, Base):
    folder_scope = "skills"
    """Skill definiowany raz; agent dostaje też jego narzędzia usług i serwery MCP."""

    __tablename__ = "library_skills"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    instructions: Mapped[str] = mapped_column(Text, default="", nullable=False)
    #: ``[{service_id, operation}]`` — narzędzia, które agent dostaje razem ze skillem
    tools: Mapped[list[dict[str, str]]] = mapped_column(JSON, default=list, nullable=False)
    #: identyfikatory serwerów MCP wymagane przez skill
    mcp_servers: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    #: zawężenie serwera MCP do wybranych narzędzi: ``{server_id: [nazwy narzędzi]}`` (brak wpisu = wszystkie)
    mcp_tool_filter: Mapped[dict[str, list[str]]] = mapped_column(
        JSON, default=dict, server_default="{}", nullable=False
    )
    #: identyfikatory źródeł wiedzy wymaganych przez skill (agent dostaje je razem ze skillem)
    knowledge: Mapped[list[str]] = mapped_column(
        JSON, default=list, server_default="[]", nullable=False
    )
    #: grupy narzędzi wbudowanych (``BUILTIN_TOOLS``), które agent dostaje razem ze skillem
    builtin_tools: Mapped[list[str]] = mapped_column(
        JSON, default=list, server_default="[]", nullable=False
    )
    #: kto ostatnio dodał zdolność ``shell`` albo ``cmd:<id>`` (puste = właściciel). Przebieg sprawdza, czy to konto
    #: nadal ma uprawnienie, bez niego agent nie dostaje tych zdolności.
    capabilities_by: Mapped[str | None] = mapped_column(String(36))
    #: zakresy Budowania w XBPM (``BUILDER_PERMISSIONS``), które agent dostaje razem ze skillem
    builder: Mapped[list[str]] = mapped_column(
        JSON, default=list, server_default="[]", nullable=False
    )
    #: „Dane z XBPM” (``AbpmData``): ``{enabled, objects}``, agent dostaje je razem ze skillem
    abpm_data: Mapped[dict[str, Any]] = mapped_column(
        JSON, default=dict, server_default="{}", nullable=False
    )
    output_template: Mapped[str] = mapped_column(Text, default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), default=utcnow, onupdate=utcnow, nullable=False
    )


class LibraryKnowledge(Audited, Owned, Classified, Base):
    folder_scope = "knowledge"
    """Źródło wiedzy definiowane raz i wybierane w agentach (``AgentSpec.knowledge``)."""

    __tablename__ = "library_knowledge"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    kind: Mapped[str] = mapped_column(String(10), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    value: Mapped[str] = mapped_column(Text, nullable=False)
    credential_id: Mapped[str | None] = mapped_column(
        ForeignKey("credentials.id", ondelete="RESTRICT"), index=True
    )
    #: ``KnowledgeConfig``: częstotliwość sprawdzania, odbiorcy, dostęp przez MCP
    config: Mapped[dict[str, Any]] = mapped_column(
        JSON, default=dict, server_default="{}", nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), default=utcnow, onupdate=utcnow, nullable=False
    )
