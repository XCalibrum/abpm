# SPDX-License-Identifier: LicenseRef-ABPM
"""Wykrycie GitHub Copilot CLI na serwerze: ścieżka, wersja, logowanie, lista modeli.

Copilot CLI nie ma polecenia „auth status”, więc zalogowanie rozpoznajemy po tokenie w środowisku
(``COPILOT_GITHUB_TOKEN``/``GH_TOKEN``/``GITHUB_TOKEN``) albo po zapisanym koncie w
``~/.copilot/config.json`` (``COPILOT_HOME``). Lista modeli pochodzi z ``copilot help config``
(sekcja ``model``), więc odświeża się razem z wersją CLI.
"""

from __future__ import annotations

import json
import os
import re
import shutil
from pathlib import Path

from modules.settings.claude_cli import TIMEOUT_SECONDS, CliStatus, Runner, run

FUSION_MODEL = "fusion"
TOKEN_VARS = ("COPILOT_GITHUB_TOKEN", "GH_TOKEN", "GITHUB_TOKEN")
MODEL_LINE = re.compile(r'^\s*-\s*"([A-Za-z0-9][A-Za-z0-9_.:/@+-]{0,99})"\s*$')


def _candidates() -> list[Path]:
    names = ("copilot.exe", "copilot.cmd") if os.name == "nt" else ("copilot",)
    local = os.environ.get("LOCALAPPDATA")
    dirs = [Path.home() / ".local" / "bin"]
    if local:
        dirs.append(Path(local) / "GitHubCopilotCLI")
    return [d / n for d in dirs for n in names]


def locate(configured: str = "") -> str | None:
    """Ścieżka do Copilot CLI: wskazana w ustawieniach, z PATH albo z domyślnego miejsca instalatora."""
    if configured:
        return configured if Path(configured).is_file() else None
    found = shutil.which("copilot")
    if found:
        return found
    return next((str(p) for p in _candidates() if p.is_file()), None)


def copilot_home() -> Path:
    """Katalog Copilot CLI użytkownika serwera (konto zalogowane poleceniem copilot login)."""
    return Path(os.environ.get("COPILOT_HOME") or Path.home() / ".copilot")


def _logged_in(env: dict[str, str] | None = None, home: Path | None = None) -> bool:
    env = dict(os.environ) if env is None else env
    if any(env.get(v, "").strip() for v in TOKEN_VARS):
        return True
    try:
        text = ((home or copilot_home()) / "config.json").read_text(encoding="utf-8")
        # plik ma komentarze „//” na początku wierszy — zwykły JSON z nich nie powstaje
        data = json.loads(
            "\n".join(ln for ln in text.splitlines() if not ln.lstrip().startswith("//"))
        )
    except (OSError, ValueError):
        return False
    if not isinstance(data, dict):
        return False
    users = data.get("loggedInUsers") or data.get("logged_in_users")
    return bool(users) or bool(data.get("lastLoggedInUser") or data.get("last_logged_in_user"))


def parse_models(help_text: str) -> list[str]:
    """Identyfikatory modeli z wyjścia ``copilot help config`` (lista po wierszu „`model`: …”)."""
    models: list[str] = []
    inside = False
    for line in help_text.splitlines():
        if not inside:
            inside = line.lstrip().startswith("`model`:")
            continue
        match = MODEL_LINE.match(line)
        if match:
            models.append(match.group(1))
        elif line.strip() and not line.lstrip().startswith("-"):
            break  # następne ustawienie
        elif not line.strip() and models:
            break
    return list(dict.fromkeys(models))


async def detect(configured: str = "", *, runner: Runner = run) -> CliStatus:
    path = locate(configured)
    if path is None:
        problem = (
            "Nie znaleziono pliku wskazanego w ustawieniu „Ścieżka do Copilot CLI”. Popraw ścieżkę albo zostaw ją pustą."
            if configured
            else "Zainstaluj GitHub Copilot CLI na serwerze XBPM (npm install -g @github/copilot albo winget install GitHub.Copilot), a potem zaloguj się poleceniem: copilot login."
        )
        return CliStatus(installed=False, problem=problem)
    code, out = await runner([path, "--version"], TIMEOUT_SECONDS)
    if code != 0:
        return CliStatus(
            installed=False,
            path=path,
            problem="Copilot CLI nie odpowiada. Sprawdź instalację: uruchom na serwerze copilot --version.",
        )
    match = re.search(r"\d+\.\d+\.\d+(?:-[\w.]+)?", out)
    logged_in = _logged_in()
    return CliStatus(
        installed=True,
        path=path,
        version=match.group(0) if match else None,
        logged_in=logged_in,
        auth_method="github" if logged_in else None,
        problem=None
        if logged_in
        else "Zaloguj Copilot CLI na serwerze XBPM poleceniem: copilot login (albo ustaw zmienną COPILOT_GITHUB_TOKEN dla procesu XBPM).",
    )


async def list_models(configured: str = "", *, runner: Runner = run) -> list[str]:
    path = locate(configured)
    if path is None:
        return []
    code, out = await runner([path, "help", "config"], TIMEOUT_SECONDS)
    if code != 0:
        return []
    models = parse_models(out)
    # Copilot Fusion (model Auto) jest w pomocy tylko w opisie ustawień, ale CLI przyjmuje „fusion” jako --model
    if models and FUSION_MODEL not in models and "fusion" in out.lower():
        models.insert(0, FUSION_MODEL)
    return models
