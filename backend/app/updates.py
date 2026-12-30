# SPDX-License-Identifier: LicenseRef-ABPM
"""Aktualizacja instalacji ze źródeł: sprawdzenie wersji w repozytorium GitHub i pobranie bieżących plików.

Dotyczy instalacji uruchamianych z kodu (``npm run start``). Obraz Dockera aktualizuje się przez nowy obraz.
Instalacja z instalatora (jest ``xbpm.env``) aktualizuje się przez ``installer/install.mjs --update``: kopia kodu
i bazy, podmiana, instalacja zależności i budowa interfejsu, a przy błędzie powrót. Archiwum może przyjść z GitHuba
albo z pliku ZIP (paczka offline), bo serwer często nie ma wyjścia do internetu.
Pobieranie idzie tylko do stałych hostów GitHuba (repozytorium z konfiguracji przechodzi walidację nazwy),
archiwum ma limit rozmiaru, a ścieżki w nim są sprawdzane (zip slip). Dane instalacji (``var``, ``.env``,
środowiska, bazy) nigdy nie są nadpisywane. Po skopiowaniu plików uruchamiają się migracje bazy, a gdy zmieniły się
zależności, także instalacja zależności. Na końcu potrzebny jest restart procesu.
"""

from __future__ import annotations

import asyncio
import hashlib
import io
import json
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from datetime import UTC, datetime, timedelta
from pathlib import Path, PurePosixPath
from typing import Any

import httpx

from app.core.config import Settings
from app.core.errors import DomainError
from app.version import VERSION, entries, parse

ROOT = Path(__file__).resolve().parents[2]
MAX_ARCHIVE_BYTES = 200 * 1024 * 1024
MAX_UNPACKED_BYTES = 600 * 1024 * 1024
RAW_HOST = "https://raw.githubusercontent.com"
ARCHIVE_HOST = "https://codeload.github.com"
VERSIONS_PATH = "backend/app/versions.json"
#: ścieżki (od korzenia repozytorium) i wzorce, których aktualizacja nie rusza
PROTECTED_DIRS = {".git", ".secret", "todo", "node_modules", "dist", "var", "__pycache__"}
PROTECTED_PREFIXES = (".venv", ".env")
PROTECTED_SUFFIXES = (".db", ".db-wal", ".db-shm", ".sqlite", ".sqlite3", ".key", ".pem", ".log")
DEPENDENCY_FILES = ("backend/pyproject.toml", "frontend/package-lock.json")

_lock = asyncio.Lock()
MAX_UPLOAD_BYTES = 4 * 1024 * 1024 * 1024
LAUNCH_TIMEOUT = 30
#: tyle może trwać etap aktualizacji, zanim zapis "w toku" uznamy za porzucony
STALE_AFTER = timedelta(minutes=30)


def _bad(message: str, code: str = "update.failed", status: int = 502) -> DomainError:
    return DomainError(code, message, status_code=status)


def _source(settings: Settings) -> tuple[str, str, dict[str, str]]:
    repo, branch = settings.update_repo.strip(), settings.update_branch.strip()
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repo) or not re.fullmatch(
        r"[A-Za-z0-9_./-]+", branch
    ):
        raise _bad(
            "Repozytorium aktualizacji ma zły format (ABPM_UPDATE_REPO).", "update.bad_source", 422
        )
    headers = {"User-Agent": "XBPM-updater"}
    if settings.update_token is not None:
        headers["Authorization"] = f"Bearer {settings.update_token.get_secret_value()}"
    return repo, branch, headers


def is_source_install() -> bool:
    """Aktualizacja plików ma sens tylko tam, gdzie kod leży obok skryptów uruchomieniowych."""
    return (ROOT / "scripts" / "dev.mjs").is_file() and (ROOT / "backend" / "app").is_dir()


def installer_managed() -> bool:
    """Instalacja z kreatora: ma ``xbpm.env`` i instalator obok kodu."""
    return (ROOT / "xbpm.env").is_file() and (ROOT / "installer" / "install.mjs").is_file()


def offline_bundle() -> bool:
    return (ROOT / "offline" / "manifest.json").is_file()


def updates_dir(settings: Settings) -> Path:
    path = Path(settings.data_dir) / "updates"
    path.mkdir(parents=True, exist_ok=True)
    return path


def status(settings: Settings) -> dict[str, Any]:
    """Etap albo wynik ostatniej aktualizacji instalatorem (``update-status.json``), ``idle`` gdy brak."""
    idle = {"state": "idle"}
    try:
        data = json.loads(
            (Path(settings.data_dir) / "update-status.json").read_text(encoding="utf-8")
        )
        age = datetime.now(UTC) - datetime.fromisoformat(data["at"])
    except (OSError, ValueError, KeyError, TypeError):
        return idle
    if data.get("state") == "running" and age > STALE_AFTER:
        return idle
    return {k: data[k] for k in ("state", "step", "code", "detail", "min", "current") if k in data}


def start_installer_update(archive: Path) -> None:
    """Zleca instalatorowi aktualizację w tle. Instalator zatrzyma tę aplikację i uruchomi nową wersję."""
    node = shutil.which("node")
    if node is None:
        raise _bad("Do aktualizacji potrzebny jest Node.js w PATH.", "update.no_node", 409)
    done = subprocess.run(  # noqa: S603
        [
            node,
            str(ROOT / "installer" / "install.mjs"),
            "--update",
            "--from",
            str(archive),
            "--detach",
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=LAUNCH_TIMEOUT,
        check=False,
    )
    if done.returncode != 0:
        raise _bad(
            f"Nie udało się uruchomić aktualizacji. {(done.stderr or done.stdout).strip()[-300:]}"
        )


async def _get(url: str, headers: dict[str, str], *, limit: int) -> bytes:
    try:
        async with httpx.AsyncClient(timeout=60, follow_redirects=False) as client:
            for _ in range(3):  # codeload bywa przekierowany tylko w obrębie GitHuba
                async with client.stream("GET", url, headers=headers) as r:
                    if r.is_redirect:
                        url = str(r.headers.get("location", ""))
                        if not url.startswith(
                            ("https://codeload.github.com/", "https://raw.githubusercontent.com/")
                        ):
                            raise _bad("GitHub przekierował pobieranie w nieoczekiwane miejsce.")
                        continue
                    if r.status_code in (401, 403, 404):
                        raise _bad(
                            "Nie znaleziono repozytorium albo brak dostępu. Sprawdź ABPM_UPDATE_REPO i ABPM_UPDATE_TOKEN.",
                            "update.no_access",
                            502,
                        )
                    if r.status_code != 200:
                        raise _bad("GitHub odpowiedział błędem, spróbuj za chwilę.")
                    out = bytearray()
                    async for chunk in r.aiter_bytes():
                        out += chunk
                        if len(out) > limit:
                            raise _bad("Pobierany plik jest większy niż dozwolony limit.")
                    return bytes(out)
    except httpx.HTTPError as exc:
        raise _bad("Nie udało się połączyć z GitHubem. Sprawdź dostęp do internetu.") from exc
    raise _bad("Zbyt wiele przekierowań przy pobieraniu z GitHuba.")


def _newer(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    mine = parse(VERSION)
    return [r for r in rows if parse(r["version"]) > mine]


def _public(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [{k: r[k] for k in ("version", "date", "pl", "en")} for r in rows]


async def check(settings: Settings) -> dict[str, Any]:
    repo, branch, headers = _source(settings)
    raw = await _get(f"{RAW_HOST}/{repo}/{branch}/{VERSIONS_PATH}", headers, limit=1024 * 1024)
    try:
        remote = entries(json.loads(raw))
    except (ValueError, KeyError, TypeError) as exc:
        raise _bad("Repozytorium nie ma poprawnego pliku wersji.") from exc
    if not remote:
        raise _bad("Repozytorium nie ma historii wersji.")
    changes = _newer(remote)
    return {
        "current": VERSION,
        "latest": remote[0]["version"],
        "available": bool(changes),
        "changes": _public(changes),
        "source_install": is_source_install(),
        "installer": installer_managed(),
        "offline": offline_bundle(),
        "repo": repo,
        "branch": branch,
    }


def _protected(rel: PurePosixPath) -> bool:
    parts = rel.parts
    if any(p in PROTECTED_DIRS for p in parts):
        return True
    name = parts[-1]
    return name.startswith(PROTECTED_PREFIXES) or name.endswith(PROTECTED_SUFFIXES)


def _unpack(blob: bytes, target: Path) -> Path:
    """Rozpakowuje archiwum do ``target`` i zwraca katalog główny repozytorium (jedyny katalog w archiwum)."""
    try:
        archive = zipfile.ZipFile(io.BytesIO(blob))
    except zipfile.BadZipFile as exc:
        raise _bad("Pobrane archiwum jest uszkodzone.") from exc
    with archive:
        total = 0
        for info in archive.infolist():
            total += info.file_size
            name = PurePosixPath(info.filename)
            if name.is_absolute() or ".." in name.parts or "\\" in info.filename:
                raise _bad("Archiwum zawiera niebezpieczną ścieżkę, przerywam.")
        if total > MAX_UNPACKED_BYTES:
            raise _bad("Archiwum po rozpakowaniu jest za duże.")
        archive.extractall(target)
    roots = [p for p in target.iterdir() if p.is_dir()]
    if len(roots) != 1:
        raise _bad("Archiwum ma nieoczekiwaną strukturę.")
    return roots[0]


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else ""


def _copy(source: Path, dest: Path) -> int:
    copied = 0
    for file in sorted(p for p in source.rglob("*") if p.is_file()):
        rel = PurePosixPath(file.relative_to(source).as_posix())
        if _protected(rel):
            continue
        out = dest.joinpath(*rel.parts)
        if out.is_file() and out.read_bytes() == file.read_bytes():
            continue
        out.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(file, out)
        copied += 1
    return copied


def _run(command: list[str], cwd: Path, what: str) -> None:
    done = subprocess.run(  # noqa: S603
        command, cwd=cwd, capture_output=True, text=True, timeout=900, check=False
    )
    if done.returncode != 0:
        raise _bad(
            f"{what} nie powiodło się. Szczegóły: {(done.stderr or done.stdout).strip()[-400:]}"
        )


async def apply_archive(settings: Settings, chunks: Any) -> dict[str, Any]:
    """Zapisuje przysłane archiwum ZIP i zleca instalatorowi aktualizację z niego."""
    if not installer_managed():
        raise _bad(
            "Aktualizacja z pliku działa tylko w instalacji z kreatora (install.cmd, install.sh).",
            "update.not_installer",
            409,
        )
    if _lock.locked():
        raise _bad("Aktualizacja już trwa.", "update.busy", 409)
    async with _lock:
        file = updates_dir(settings) / "upload.zip"
        size = 0
        with file.open("wb") as out:
            async for chunk in chunks:
                size += len(chunk)
                if size > MAX_UPLOAD_BYTES:
                    out.close()
                    file.unlink(missing_ok=True)
                    raise _bad("Plik jest za duży.", "update.too_large", 413)
                out.write(chunk)
        if not zipfile.is_zipfile(file):
            file.unlink(missing_ok=True)
            raise _bad("To nie jest archiwum ZIP.", "update.not_zip", 422)
        await asyncio.to_thread(start_installer_update, file)
        return {"restarting": True, "bytes": size}


async def apply(settings: Settings) -> dict[str, Any]:
    """Pobiera bieżącą wersję z GitHuba, kopiuje pliki, migruje bazę. Restart procesu zostaje po stronie użytkownika."""
    if not is_source_install() and not installer_managed():
        raise _bad(
            "Ta instalacja nie działa ze źródeł. Zaktualizuj ją pobraniem nowego obrazu.",
            "update.not_source",
            409,
        )
    if _lock.locked():
        raise _bad("Aktualizacja już trwa.", "update.busy", 409)
    async with _lock:
        info = await check(settings)
        if not info["available"]:
            raise _bad("Masz już najnowszą wersję.", "update.current", 409)
        repo, branch, headers = _source(settings)
        blob = await _get(
            f"{ARCHIVE_HOST}/{repo}/zip/refs/heads/{branch}", headers, limit=MAX_ARCHIVE_BYTES
        )
        if installer_managed():
            file = (
                updates_dir(settings) / f"{repo.replace('/', '-')}-{branch.replace('/', '-')}.zip"
            )
            file.write_bytes(blob)
            await asyncio.to_thread(start_installer_update, file)
            return {
                "from": info["current"],
                "to": info["latest"],
                "files": 0,
                "restart_required": False,
                "restarting": True,
            }

        def work() -> dict[str, Any]:
            with tempfile.TemporaryDirectory(prefix="xbpm-update-") as tmp:
                source = _unpack(blob, Path(tmp))
                new_versions = source / VERSIONS_PATH
                if not new_versions.is_file():
                    raise _bad("Pobrane pliki nie zawierają informacji o wersji.")
                before = {f: _digest(ROOT / f) for f in DEPENDENCY_FILES}
                copied = _copy(source, ROOT)
            if before["backend/pyproject.toml"] != _digest(
                ROOT / "backend/pyproject.toml"
            ) or before["frontend/package-lock.json"] != _digest(
                ROOT / "frontend/package-lock.json"
            ):
                _run(["node", "scripts/setup.mjs"], ROOT, "Instalacja zależności")
            _run(
                [sys.executable, "-m", "alembic", "upgrade", "head"],
                ROOT / "backend",
                "Migracja bazy",
            )
            return {"copied": copied}

        result = await asyncio.to_thread(work)
        return {
            "from": info["current"],
            "to": info["latest"],
            "files": result["copied"],
            "restart_required": True,
        }
