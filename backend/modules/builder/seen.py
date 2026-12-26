# SPDX-License-Identifier: LicenseRef-ABPM
"""Wersja procesu, którą agent ostatnio widział w tym przebiegu.

``builder_update_process`` podmienia całą definicję, więc potrzebuje wersji, na której agent pracował. Gdy agent nie
poda ``base``, bierzemy tę z pamięci. Pamięć jest węzła i przebiegu: bez wpisu zapis działa jak dawniej.
"""

from __future__ import annotations

from collections import OrderedDict

from modules import mcp_gateway

MAX_ENTRIES = 2000
_SEEN: OrderedDict[tuple[str, str], str] = OrderedDict()


def _key(grant: mcp_gateway.Grant, process_id: str) -> tuple[str, str]:
    return (grant.run_id or grant.id, process_id)


def remember(grant: mcp_gateway.Grant, process_id: str, revision: str) -> None:
    _SEEN[_key(grant, process_id)] = revision
    _SEEN.move_to_end(_key(grant, process_id))
    while len(_SEEN) > MAX_ENTRIES:
        _SEEN.popitem(last=False)


def recall(grant: mcp_gateway.Grant, process_id: str) -> str | None:
    return _SEEN.get(_key(grant, process_id))
