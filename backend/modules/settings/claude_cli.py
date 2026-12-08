# SPDX-License-Identifier: LicenseRef-ABPM
"""Wykrycie Claude CLI na serwerze: ścieżka, wersja, stan logowania (ADR-001 D3).

CLI uruchamiamy przez ``subprocess.run`` w wątku (``asyncio.to_thread``), nie przez
``asyncio.create_subprocess_exec``: uvicorn z ``--reload`` na Windows używa pętli selektorowej,
która nie obsługuje procesów potomnych.
"""

from __future__ import annotations

import asyncio
import json
import os
import shutil
import subprocess
from collections.abc import Awaitable, Callable
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

TIMEOUT_SECONDS = 20.0

#: wynik uruchomienia: (kod wyjścia, stdout); kod ``None`` = przekroczony czas / nie da się uruchomić
Runner = Callable[[list[str], float], Awaitable[tuple[int | None, str]]]


@dataclass(frozen=True)
class CliStatus:
    installed: bool
    path: str | None = None
    version: str | None = None
    logged_in: bool = False
    auth_method: str | None = None
    subscription: str | None = None
    #: co zrobić (komunikat dla człowieka) albo ``None``, gdy wszystko działa
    problem: str | None = None

    @property
    def ready(self) -> bool:
        return self.installed and self.logged_in

    def to_dict(self) -> dict[str, Any]:
        return {**asdict(self), "ready": self.ready}


def _default_candidates() -> list[Path]:
    home = Path.home()
    names = ("claude.exe", "claude.cmd") if os.name == "nt" else ("claude",)
    dirs = (home / ".local" / "bin", home / ".claude" / "local")
    return [d / n for d in dirs for n in names]


def locate(configured: str = "") -> str | None:
    """Ścieżka do CLI: wskazana w ustawieniach, z PATH albo z domyślnego miejsca instalatora."""
    if configured:
        return configured if Path(configured).is_file() else None
    found = shutil.which("claude")
    if found:
        return found
    return next((str(p) for p in _default_candidates() if p.is_file()), None)


def _run_sync(args: list[str], timeout: float) -> tuple[int | None, str]:
    try:
        done = subprocess.run(  # noqa: S603 — args[0] to zweryfikowana ścieżka do claude
            args,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            stdin=subprocess.DEVNULL,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return None, f"brak odpowiedzi w {timeout:.0f} s"
    except OSError as exc:
        return None, f"{type(exc).__name__}: {exc}"
    if done.returncode != 0:
        # przy błędzie zwracamy przyczynę (stderr), żeby komunikat mówił, co poszło źle
        return done.returncode, (done.stderr or done.stdout).strip()[
            -500:
        ] or f"kod wyjścia {done.returncode}"
    return done.returncode, done.stdout


async def run(args: list[str], timeout: float) -> tuple[int | None, str]:
    return await asyncio.to_thread(_run_sync, args, timeout)


def _parse_version(text: str) -> str | None:
    token = text.strip().split(" ", 1)[0] if text.strip() else ""
    return token or None


async def detect(configured: str = "", *, runner: Runner = run) -> CliStatus:
    path = locate(configured)
    if path is None:
        problem = (
            "Nie znaleziono pliku wskazanego w ustawieniu „Ścieżka do Claude CLI”. Popraw ścieżkę albo zostaw ją pustą."
            if configured
            else "Zainstaluj Claude CLI na serwerze ABPM (https://claude.ai/install), a potem zaloguj się poleceniem: claude login."
        )
        return CliStatus(installed=False, problem=problem)
    code, out = await runner([path, "--version"], TIMEOUT_SECONDS)
    if code != 0:
        detail = out.strip()
        return CliStatus(
            installed=False,
            path=path,
            problem="Claude CLI nie odpowiada. Sprawdź instalację: uruchom na serwerze claude --version."
            + (f" Przyczyna: {detail}" if detail else ""),
        )
    version = _parse_version(out)
    code, out = await runner([path, "auth", "status", "--json"], TIMEOUT_SECONDS)
    info: dict[str, Any] = {}
    if out.strip():
        try:
            parsed = json.loads(out)
            info = parsed if isinstance(parsed, dict) else {}
        except json.JSONDecodeError:
            info = {}
    logged_in = bool(info.get("loggedIn"))
    return CliStatus(
        installed=True,
        path=path,
        version=version,
        logged_in=logged_in,
        auth_method=info.get("authMethod") if logged_in else None,
        subscription=info.get("subscriptionType") if logged_in else None,
        problem=None
        if logged_in
        else "Zaloguj Claude CLI na serwerze ABPM poleceniem: claude login (kontem, z którego mają korzystać agenci).",
    )
