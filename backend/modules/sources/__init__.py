# SPDX-License-Identifier: LicenseRef-ABPM
"""A27 — indeks źródeł wiedzy: pozycje (linki), konektory, sekcje, wyszukiwanie, narzędzia agenta."""

from modules.sources.confluence import ConfluenceConnector
from modules.sources.connectors import (
    Connector,
    DocRef,
    Document,
    Env,
    Source,
    SourceError,
)
from modules.sources.index import Viewer
from modules.sources.mcp import gateway_ports
from modules.sources.models import SourceChunk, SourceDocument, SourceItem, SourceSection
from modules.sources.service import SourceIndex
from modules.sources.tools import TOOLS, KnowledgeTools, prompt_for, tools_for

__all__ = [
    "TOOLS",
    "ConfluenceConnector",
    "Connector",
    "DocRef",
    "Document",
    "Env",
    "KnowledgeTools",
    "Source",
    "SourceChunk",
    "SourceDocument",
    "SourceError",
    "SourceIndex",
    "SourceItem",
    "SourceSection",
    "Viewer",
    "gateway_ports",
    "prompt_for",
    "tools_for",
]
