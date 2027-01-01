# SPDX-License-Identifier: LicenseRef-ABPM
"""A12 — pamięć agentów (zapis po zadaniu, wyszukiwanie, narzędzia MCP, tryb zapominalski). Publiczne API modułu."""

from modules.knowledge.models import MemoryItem
from modules.knowledge.service import (
    MEMORY_TOOLS,
    builtins,
    clear,
    collector,
    delete_item,
    list_items,
    remember,
    search,
    to_dict,
    tools_for,
)
from modules.knowledge.store import rebuild_search

__all__ = [
    "MEMORY_TOOLS",
    "MemoryItem",
    "builtins",
    "clear",
    "collector",
    "delete_item",
    "list_items",
    "rebuild_search",
    "remember",
    "search",
    "to_dict",
    "tools_for",
]
