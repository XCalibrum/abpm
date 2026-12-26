# SPDX-License-Identifier: LicenseRef-ABPM
"""Uruchamianie komendy lokalnej: bez powłoki, z walidacją parametrów, limitem czasu i wyjścia."""

from __future__ import annotations

import asyncio
import os
import re
import shutil
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.core import world
from app.core.errors import DomainError
from modules.local_commands.spec import PLACEHOLDER, CommandSpec

#: zmienne środowiska przekazywane programowi (reszta, w tym sekrety XBPM, jest wycinana)
KEEP_ENV = (
    "PATH",
    "PATHEXT",
    "SYSTEMROOT",
    "SYSTEMDRIVE",
    "WINDIR",
    "COMSPEC",
    "TEMP",
    "TMP",
    "TMPDIR",
    "HOME",
    "USERPROFILE",
    "APPDATA",
    "LOCALAPPDATA",
    "LANG",
    "LC_ALL",
)
#: skrypty .cmd/.bat przechodzą przez cmd.exe: dopuszczamy w nich tylko bardzo proste wartości
BATCH_SUFFIXES = (".cmd", ".bat")
BATCH_SAFE = re.compile(r"[A-Za-z0-9_.:@/=,+ -]*")
FORBIDDEN_SUFFIXES = (".ps1", ".vbs", ".js")


@dataclass(frozen=True)
class Result:
    exit_code: int | None
    output: str
    duration_ms: int
    timed_out: bool = False
    truncated: bool = False

    def text(self) -> str:
        head = (
            "Przekroczono limit czasu, komenda została przerwana.\n"
            if self.timed_out
            else f"Kod wyjścia: {self.exit_code}\n"
        )
        tail = "\n…(wynik obcięto)" if self.truncated else ""
        return head + self.output + tail


def bad(code: str, message: str, status: int = 422) -> DomainError:
    return DomainError(f"local_commands.{code}", message, status_code=status)


def build_argv(cmd: CommandSpec, values: dict[str, Any]) -> list[str]:
    """Składa listę argumentów z szablonu i zwalidowanych parametrów."""
    known = {p.name: p for p in cmd.params}
    if unknown := sorted(set(values) - set(known)):
        raise bad("param_unknown", f"Nieznany parametr „{unknown[0]}”.")
    final: dict[str, str] = {}
    for p in cmd.params:
        raw = values.get(p.name)
        value = p.default if raw in (None, "") else raw
        if not isinstance(value, str | int | float) or isinstance(value, bool):
            raise bad("param_type", f"Parametr „{p.name}” musi być tekstem.")
        text = str(value)
        if text == "":
            if p.required:
                raise bad("param_required", f"Brak wymaganego parametru „{p.name}”.")
        elif (reason := p.check(text)) is not None:
            raise bad("param_invalid", f"Parametr „{p.name}”: {reason}")
        final[p.name] = text
    out: list[str] = []
    for template in cmd.args:
        rendered = PLACEHOLDER.sub(lambda m: final[m.group(1)], template)
        # argument będący samym pustym parametrem opcjonalnym jest pomijany
        if rendered == "" and template != "":
            continue
        out.append(rendered)
    return out


def _search_path(name: str) -> str | None:
    """Program po nazwie tylko z katalogów PATH podanych pełną ścieżką. ``shutil.which`` na Windows zagląda
    najpierw do bieżącego katalogu, a tam agent mógłby podłożyć własny ``git.exe``."""
    exts = [""]
    if os.name == "nt":
        pathext = [
            e.lower() for e in os.environ.get("PATHEXT", ".COM;.EXE;.BAT;.CMD").split(";") if e
        ]
        # plik bez rozszerzenia (np. skrypt ``sf`` dla powłok uniksowych obok ``sf.cmd``) Windows nie uruchomi,
        # choć ``os.access`` mówi „wykonywalny”: bez rozszerzenia z PATHEXT nazwa szuka tylko po PATHEXT
        exts = [""] if Path(name).suffix.lower() in pathext else pathext
    for folder in os.environ.get("PATH", "").split(os.pathsep):
        if not folder or not os.path.isabs(folder):
            continue
        for ext in exts:
            candidate = Path(folder) / f"{name}{ext}"
            if candidate.is_file() and os.access(candidate, os.X_OK):
                return str(candidate)
    return None


def resolve_executable(cmd: CommandSpec) -> str:
    exe = cmd.executable
    if os.path.dirname(exe) and not os.path.isabs(exe):
        raise bad("relative_executable", "Podaj pełną ścieżkę programu albo samą nazwę z PATH.")
    found = shutil.which(exe) if os.path.isabs(exe) else _search_path(exe)
    if found is None:
        raise bad("no_executable", f"Nie znaleziono programu „{cmd.executable}” na serwerze.", 422)
    if found.lower().endswith(FORBIDDEN_SUFFIXES):
        raise bad("bad_executable", "Skrypty tego typu trzeba uruchamiać przez ich interpreter.")
    return found


def environment(cmd: CommandSpec) -> dict[str, str]:
    env = {k: v for k, v in os.environ.items() if k.upper() in KEEP_ENV}
    env.update(cmd.env)
    return env


def _run_sync(
    argv: list[str], cwd: str | None, env: dict[str, str], timeout: int, limit: int
) -> Result:
    started = time.monotonic()
    if cwd is not None and not Path(cwd).is_dir():
        raise bad("no_cwd", f"Katalog roboczy „{cwd}” nie istnieje.")
    try:
        proc = subprocess.run(  # noqa: S603 — lista argumentów, bez powłoki, program z listy administratora
            argv,
            cwd=cwd,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=timeout,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raw = exc.stdout or b""
        text, cut = _decode(raw, limit)
        return Result(None, text, int((time.monotonic() - started) * 1000), True, cut)
    except OSError as exc:
        raise bad(
            "start_failed", f"Nie udało się uruchomić programu: {exc.strerror or exc}."
        ) from exc
    text, cut = _decode(proc.stdout or b"", limit)
    return Result(proc.returncode, text, int((time.monotonic() - started) * 1000), False, cut)


def _decode(raw: bytes, limit: int) -> tuple[str, bool]:
    cut = len(raw) > limit
    raw = raw[:limit]
    for enc in ("utf-8", "cp1250" if os.name == "nt" else "latin-1"):
        try:
            return raw.decode(enc), cut
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace"), cut


async def run(cmd: CommandSpec, values: dict[str, Any]) -> Result:
    """Wykonuje komendę. Błędy parametrów i konfiguracji to ``DomainError`` z czytelnym komunikatem."""
    world.forbid("local_commands.run", "Bliźniak nie uruchamia komend lokalnych.")
    if not cmd.enabled:
        raise bad("disabled", "Ta komenda jest wyłączona.", 409)
    args = build_argv(cmd, values)
    exe = resolve_executable(cmd)
    if exe.lower().endswith(BATCH_SUFFIXES) and any(not BATCH_SAFE.fullmatch(a) for a in args):
        raise bad(
            "batch_unsafe",
            "Skrypt .cmd przyjmuje tylko proste argumenty (litery, cyfry i _.:@/=,+-).",
        )
    cwd = cmd.cwd or None
    return await asyncio.to_thread(
        _run_sync, [exe, *args], cwd, environment(cmd), cmd.timeout_s, cmd.max_output_kb * 1024
    )
