# SPDX-License-Identifier: LicenseRef-ABPM
"""Wykrycie OpenHands SDK: Python z osobnego venv (``backend/.venv-openhands``) i wersje paczek.

Agent ``openai-compatible`` działa przez proces roboczy ``backend/openhands_worker/worker.py``
uruchamiany tym Pythonem. Brak venv nie blokuje startu XBPM, tylko przebiegi takich agentów
(komunikat z poleceniem instalacji w Ustawieniach i w błędzie przebiegu).
"""

from __future__ import annotations

import os
from pathlib import Path

from modules.settings.claude_cli import TIMEOUT_SECONDS, CliStatus, Runner, run

BACKEND_DIR = Path(__file__).resolve().parents[2]
WORKER = BACKEND_DIR / "openhands_worker" / "worker.py"
VENV = BACKEND_DIR / ".venv-openhands"
INSTALL_HINT = (
    "Zainstaluj OpenHands na serwerze XBPM: w katalogu backend uruchom "
    "python -m venv .venv-openhands, a potem .venv-openhands/Scripts/python -m pip install "
    "-r openhands_worker/requirements.txt (na Linuksie .venv-openhands/bin/python)."
)
VERSION_CHECK = (
    "import importlib.metadata as m;print(m.version('openhands-sdk'), m.version('openhands-tools'))"
)


def default_python() -> Path:
    return VENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def locate(configured: str = "") -> str | None:
    """Python z OpenHands: wskazany w ustawieniach albo z ``backend/.venv-openhands``."""
    path = Path(configured) if configured else default_python()
    return str(path) if path.is_file() else None


async def detect(configured: str = "", *, runner: Runner = run) -> CliStatus:
    path = locate(configured)
    if path is None:
        problem = (
            "Nie znaleziono pliku wskazanego w ustawieniu „Python z OpenHands”. Popraw ścieżkę albo zostaw ją pustą."
            if configured
            else INSTALL_HINT
        )
        return CliStatus(installed=False, problem=problem)
    if not WORKER.is_file():
        return CliStatus(
            installed=False, path=path, problem="Brak pliku openhands_worker/worker.py."
        )
    code, out = await runner([path, "-c", VERSION_CHECK], TIMEOUT_SECONDS)
    parts = out.strip().split()
    if code != 0 or len(parts) != 2:
        return CliStatus(installed=False, path=path, problem=INSTALL_HINT)
    sdk, tools = parts
    if sdk != tools:
        return CliStatus(
            installed=True,
            path=path,
            version=sdk,
            problem=f"Wersje paczek OpenHands różnią się (sdk {sdk}, tools {tools}). "
            "Zainstaluj ponownie z openhands_worker/requirements.txt.",
        )
    # SDK nie ma logowania: dostęp do modelu daje adres i poświadczenie API zgodnego z OpenAI
    return CliStatus(installed=True, path=path, version=sdk, logged_in=True)
