# SPDX-License-Identifier: LicenseRef-ABPM
"""Bezpieczne uruchamianie programów zainstalowanych przez npm (nakładki ``.cmd`` na Windows).

Plik ``.cmd`` uruchamia się przez ``cmd.exe``, który sam rozbiera wiersz poleceń: znaki ``&``, ``|``,
``"`` i ``%ZMIENNA%`` w argumencie (np. prompcie z czatu) wykonałyby dowolne polecenie (BatBadBut).
Nakładkę npm zamieniamy więc na ``node.exe <plik.js>``, a gdy się nie da, odmawiamy uruchomienia.
"""

from __future__ import annotations

import re
import shutil
from pathlib import Path

BATCH_SUFFIXES = (".cmd", ".bat")
#: ``"%dp0%\node_modules\pakiet\cli.js"`` (npm) albo ``"%~dp0\..\pakiet\cli.js"`` (pnpm, yarn)
SHIM_SCRIPT = re.compile(r'"%~?dp0%?\\([^"%]+?\.(?:js|mjs|cjs))"', re.IGNORECASE)


class LauncherError(ValueError):
    """Nie da się bezpiecznie uruchomić wskazanego programu."""


def is_batch(path: str) -> bool:
    return path.lower().endswith(BATCH_SUFFIXES)


def resolve(path: str) -> list[str]:
    """Argumenty startowe programu: sam plik albo ``node`` i skrypt wskazany przez nakładkę ``.cmd``."""
    if not is_batch(path):
        return [path]
    shim = Path(path)
    try:
        text = shim.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        raise LauncherError(f"Nie udało się odczytać pliku {shim.name}.") from exc
    match = SHIM_SCRIPT.search(text)
    if match is None:
        raise LauncherError(
            f"Plik {shim.name} to skrypt wsadowy, którego XBPM nie uruchamia. Wskaż plik .exe programu."
        )
    script = (shim.parent / match.group(1).replace("\\", "/")).resolve()
    if not script.is_file():
        raise LauncherError(f"Nie znaleziono skryptu programu wskazanego w {shim.name}.")
    local_node = shim.parent / "node.exe"
    node = str(local_node) if local_node.is_file() else shutil.which("node")
    if not node or is_batch(node):
        raise LauncherError("Nie znaleziono programu node na serwerze XBPM.")
    return [node, str(script)]
