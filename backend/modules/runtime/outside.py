# SPDX-License-Identifier: LicenseRef-ABPM
"""Narzędzia, które omijają bramę MCP XBPM: wbudowane narzędzia CLI i zewnętrzne serwery MCP.

XBPM widzi je dopiero w strumieniu zdarzeń, już po decyzji agenta. Można więc zapisać, co agent przeczytał i czym
sterował, ale nie da się tu niczego zatrzymać.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Mapping
from typing import Any
from urllib.parse import urlsplit

from app.core.taint import Mark, foreign
from modules.services import ToolShape, ToolWatch, Via

log = logging.getLogger(__name__)

ABPM_PREFIX = "mcp__abpm__"
#: narzędzia CLI, których wynik przychodzi z zewnątrz
SOURCE_BUILTINS = frozenset({"WebFetch", "WebSearch"})
NO_SHELL_HINT = (
    "\n\n# Dane spoza firmy\nTen przebieg pracuje na danych spoza firmy, więc nie masz powłoki. Jeśli bez niej "
    "nie da się czegoś zrobić, napisz to w wyniku."
)
#: narzędzia CLI, które zostają w przebiegu zamkniętym przez barierę (czytają tylko pliki przebiegu i wiedzy)
SEALED_BUILTINS = frozenset({"Read", "Grep", "Glob"})
SEALED_HINT = (
    "\n\n# Dane spoza firmy\nTen przebieg pracuje na danych spoza firmy, więc nie masz powłoki, zapisu plików, "
    "dostępu do stron WWW ani zewnętrznych serwerów MCP. Jeśli bez nich nie da się czegoś zrobić, napisz to w wyniku."
)
#: nazwy innych wykonawców sprowadzone do nazw Claude CLI (małe litery, bez ``_``)
_CLI = {
    "webfetch": "WebFetch",
    "websearch": "WebSearch",
    "bash": "Bash",
    "terminal": "Bash",
    "shell": "Bash",
    "powershell": "Bash",
    "write": "Write",
    "edit": "Edit",
    "multiedit": "Edit",
    "notebookedit": "Edit",
    "fileeditor": "Edit",
}
_NETWORK = re.compile(r"https?://|\b(?:curl|wget|invoke-webrequest|invoke-restmethod)\b", re.I)


def _host(url: str) -> str:
    try:
        return urlsplit(url).hostname or ""
    except ValueError:
        return ""


def classify(
    name: str, args: Mapping[str, Any], external: frozenset[str]
) -> tuple[ToolShape, Via, Mark | None] | None:
    """``(narzędzie, droga, pochodzenie wyniku)``. ``None``: narzędzie bramy XBPM (ogląda je brama) albo takie, które
    niczym na zewnątrz nie steruje i czyta tylko pliki agenta."""
    if name.startswith(ABPM_PREFIX):
        return None
    server, sep, tool = name.removeprefix("mcp__").partition("__")
    if sep and (name.startswith("mcp__") or server in external):
        shape = ToolShape(name=tool, title=tool, service_name=server)
        return shape, "mcp", foreign("mcp", server)
    known = _CLI.get(name.replace("_", "").lower())
    if known is None:
        return None
    mark: Mark | None = None
    if known == "WebFetch":
        mark = foreign("web", _host(str(args.get("url") or "")))
    elif known == "WebSearch":
        mark = foreign("web", "WebSearch")
    elif known == "Bash" and _NETWORK.search(str(args.get("command") or "")):
        mark = foreign("web", "Bash")
    return ToolShape(name=known, title=known, read_only=known.startswith("Web")), "cli", mark


async def observe(
    watch: ToolWatch | None, run_id: str, event: Mapping[str, Any], external: frozenset[str]
) -> None:
    """Zdarzenie ``tool_use``. Etykieta rośnie od razu przy wywołaniu, bo wynik i tak zaraz trafi do agenta."""
    if watch is None:
        return
    try:
        raw = event.get("input")
        args: dict[str, Any] = raw if isinstance(raw, dict) else {}
        found = classify(str(event.get("name") or ""), args, external)
        if found is None:
            return
        shape, via, mark = found
        await watch.agent_call(run_id, shape, args, via)
        if mark is not None:
            await watch.agent_read(run_id, mark)
    except Exception:
        log.warning("Pochodzenie danych: pominięte narzędzie przebiegu %s", run_id, exc_info=True)
