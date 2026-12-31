# SPDX-License-Identifier: LicenseRef-ABPM
"""Przeglądanie dysku serwera przy wyborze programu komendy: foldery i pliki, które da się uruchomić."""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any

from modules.local_commands.runner import FORBIDDEN_SUFFIXES, bad


def _runnable(entry: os.DirEntry[str]) -> bool:
    suffix = Path(entry.name).suffix.lower()
    if suffix in FORBIDDEN_SUFFIXES:
        return False
    if os.name == "nt":
        pathext = os.environ.get("PATHEXT", ".COM;.EXE;.BAT;.CMD").lower().split(";")
        return suffix in pathext
    return os.access(entry.path, os.X_OK)


def _roots() -> list[dict[str, Any]]:
    # sys.platform, nie os.name: tylko tak mypy na Linuksie pomija funkcję, której tam nie ma
    drives = ["/"]
    if sys.platform == "win32":
        drives = os.listdrives()
    return [{"name": d, "path": d, "dir": True} for d in drives]


def _entries(folder: str) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    with os.scandir(folder) as found:
        for entry in found:
            try:
                is_dir = entry.is_dir()
                if is_dir or (entry.is_file() and _runnable(entry)):
                    out.append({"name": entry.name, "path": entry.path, "dir": is_dir})
            except OSError:  # np. plik systemowy bez dostępu
                continue
    return sorted(out, key=lambda e: (not e["dir"], e["name"].lower()))


def browse(folder: str, q: str, limit: int, offset: int) -> dict[str, Any]:
    """Zawartość folderu (pusty = dyski). ``parent=None`` oznacza, że wyżej już nic nie ma."""
    if not folder:
        items, parent = _roots(), None
    else:
        path = Path(folder)
        if not path.is_absolute() or not path.is_dir():
            raise bad("no_folder", f"Nie ma folderu „{folder}” na serwerze.")
        try:
            items = _entries(str(path))
        except OSError as exc:
            raise bad("folder_denied", f"Brak dostępu do folderu „{folder}”.") from exc
        parent = "" if path.parent == path else str(path.parent)
    needle = q.strip().lower()
    if needle:
        items = [e for e in items if needle in e["name"].lower()]
    return {
        "folder": folder,
        "parent": parent,
        "total": len(items),
        "items": items[offset : offset + limit],
    }
