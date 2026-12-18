# SPDX-License-Identifier: LicenseRef-ABPM
"""Wykrycie Cursor CLI (``cursor-agent``) na serwerze: ścieżka, wersja, logowanie, lista modeli.

Logowanie sprawdza ``cursor-agent status`` (wyjście „Logged in as …”), a klucz ``CURSOR_API_KEY`` w środowisku
procesu XBPM liczy się jako zalogowanie. Lista modeli pochodzi z ``cursor-agent --list-models`` (wiersze
``identyfikator - Nazwa``). Instalator na Windows kładzie ``cursor-agent.cmd`` (nakładka przez PowerShell) obok
katalogu ``versions/<wersja>`` z ``node.exe`` i ``index.js``: uruchamiamy je bezpośrednio, bez powłoki.
"""

from __future__ import annotations

import os
import re
import shutil
from pathlib import Path

from app.core import launcher
from modules.settings.claude_cli import TIMEOUT_SECONDS, CliStatus, Runner, run

ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")
MODEL_LINE = re.compile(r"^([A-Za-z0-9][A-Za-z0-9_.:/@+-]{0,99}) - (.+)$")
NAMES = ("cursor-agent", "agent")


def _candidates() -> list[Path]:
    exts = (".cmd", ".exe") if os.name == "nt" else ("",)
    local = os.environ.get("LOCALAPPDATA")
    dirs = [Path.home() / ".local" / "bin"]
    if local:
        dirs.append(Path(local) / "cursor-agent")
    return [d / f"{n}{e}" for d in dirs for n in NAMES for e in exts]


def locate(configured: str = "") -> str | None:
    """Ścieżka do Cursor CLI: wskazana w ustawieniach, z PATH albo z domyślnego miejsca instalatora."""
    if configured:
        return configured if Path(configured).is_file() else None
    for name in NAMES:
        found = shutil.which(name)
        if found:
            return found
    return next((str(p) for p in _candidates() if p.is_file()), None)


def executable(path: str) -> list[str]:
    """Argumenty startowe programu: ``node index.js`` najnowszej wersji z katalogu instalatora albo sam plik."""
    versions = Path(path).parent / "versions"
    if versions.is_dir():
        for folder in sorted((d for d in versions.iterdir() if d.is_dir()), reverse=True):
            node, script = folder / "node.exe", folder / "index.js"
            if node.is_file() and script.is_file():
                return [str(node), str(script)]
    return launcher.resolve(path)


def parse_models(text: str) -> list[str]:
    """Identyfikatory modeli z wyjścia ``--list-models`` (wiersze ``id - Nazwa``, bez nagłówka)."""
    models = []
    for line in ANSI.sub("", text).splitlines():
        match = MODEL_LINE.match(line.strip().replace("\u200b", ""))
        if match:
            models.append(match.group(1))
    return list(dict.fromkeys(models))


def _logged_in(status_text: str, env: dict[str, str] | None = None) -> bool:
    env = dict(os.environ) if env is None else env
    if env.get("CURSOR_API_KEY", "").strip():
        return True
    text = ANSI.sub("", status_text).lower()
    return "logged in" in text and "not logged in" not in text


async def _call(path: str, args: list[str], runner: Runner) -> tuple[int | None, str]:
    try:
        argv = executable(path)
    except launcher.LauncherError:
        argv = [path]
    return await runner([*argv, *args], TIMEOUT_SECONDS)


async def detect(configured: str = "", *, runner: Runner = run) -> CliStatus:
    path = locate(configured)
    if path is None:
        problem = (
            "Nie znaleziono pliku wskazanego w ustawieniu „Ścieżka do Cursor CLI”. Popraw ścieżkę albo zostaw ją pustą."
            if configured
            else "Zainstaluj Cursor CLI na serwerze XBPM (Windows: irm 'https://cursor.com/install?win32=true' | iex, Linux i macOS: curl https://cursor.com/install -fsS | bash), a potem zaloguj się poleceniem: cursor-agent login."
        )
        return CliStatus(installed=False, problem=problem)
    code, out = await _call(path, ["--version"], runner)
    if code != 0:
        return CliStatus(
            installed=False,
            path=path,
            problem="Cursor CLI nie odpowiada. Sprawdź instalację: uruchom na serwerze cursor-agent --version.",
        )
    match = re.search(r"\d[\w.-]*", ANSI.sub("", out))
    keyed = bool(os.environ.get("CURSOR_API_KEY", "").strip())
    _, status_out = await _call(path, ["status"], runner)
    logged_in = _logged_in(status_out)
    return CliStatus(
        installed=True,
        path=path,
        version=match.group(0) if match else None,
        logged_in=logged_in,
        auth_method=("api-key" if keyed else "cursor") if logged_in else None,
        problem=None
        if logged_in
        else "Zaloguj Cursor CLI na serwerze XBPM poleceniem: cursor-agent login (albo ustaw zmienną CURSOR_API_KEY dla procesu XBPM).",
    )


async def list_models(configured: str = "", *, runner: Runner = run) -> list[str]:
    path = locate(configured)
    if path is None:
        return []
    code, out = await _call(path, ["--list-models"], runner)
    return parse_models(out) if code == 0 else []
