# SPDX-License-Identifier: LicenseRef-ABPM
"""Autostart aplikacji po restarcie komputera: stan i zmiana przez ``installer/autostart.mjs``.

Tylko instalacja z kreatora (jest ``xbpm.env``) ma co uruchamiać po starcie systemu. Stan zawsze czytamy z systemu
(zadanie harmonogramu, Autostart, systemd, launchd), więc przełącznik pokazuje prawdę także wtedy, gdy autostart
dodano wcześniej ręcznie albo instalatorem.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from typing import Any

from app import updates
from app.core.errors import DomainError

TIMEOUT = 60


def _run(action: str) -> dict[str, Any]:
    node = shutil.which("node")
    if node is None:
        raise DomainError(
            "autostart.no_node", "Do autostartu potrzebny jest Node.js w PATH.", status_code=409
        )
    done = subprocess.run(  # noqa: S603
        [node, str(updates.ROOT / "installer" / "autostart.mjs"), action],
        cwd=updates.ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=TIMEOUT,
        check=False,
    )
    try:
        return json.loads(done.stdout.strip().splitlines()[-1])  # type: ignore[no-any-return]
    except (IndexError, ValueError):
        raise DomainError(
            "autostart.failed",
            f"Nie udało się zmienić autostartu. {(done.stderr or done.stdout).strip()[-300:]}",
            status_code=502,
        ) from None


def status() -> dict[str, Any]:
    """``supported`` = instalacja z kreatora. ``enabled`` i ``kind`` z systemu, ``note`` to kod uwagi (albo None)."""
    if not updates.installer_managed():
        return {"supported": False, "enabled": False, "kind": None, "note": None}
    return {"supported": True, **_run("status")}


def change(enabled: bool) -> dict[str, Any]:
    if not updates.installer_managed():
        raise DomainError(
            "autostart.not_installer",
            "Autostart ustawia się tylko w instalacji z kreatora.",
            status_code=409,
        )
    return {"supported": True, **_run("on" if enabled else "off")}
