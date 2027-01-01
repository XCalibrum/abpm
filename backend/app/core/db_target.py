# SPDX-License-Identifier: LicenseRef-ABPM
"""Wybrana w Ustawieniach baza danych samej aplikacji (plik ``<data_dir>/database.json``).

Adres bazy jest potrzebny, zanim cokolwiek da się z niej przeczytać, więc nie może leżeć w bazie. Plik trzyma go
zaszyfrowanego kluczem instalacji. Obok adresu jest ``base``: wartość ``ABPM_DATABASE_URL`` z chwili przełączenia.
Gdy ktoś zmieni tę zmienną ręcznie, plik przestaje obowiązywać i liczy się zmienna (droga awaryjna).
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy.engine import make_url

from app.core import crypto
from app.core.config import Settings

FILE = "database.json"
_CONTEXT = "database-target"


@dataclass(frozen=True)
class Stored:
    base: str
    url: str
    previous: str | None
    switched_at: str


def path_of(settings: Settings) -> Path:
    return Path(settings.data_dir) / FILE


def load(settings: Settings) -> Stored | None:
    """Zapisany wybór albo ``None``. Uszkodzony plik albo zły klucz zatrzymuje start: cicha praca na starej bazie
    rozdzieliłaby dane na dwie."""
    path = path_of(settings)
    if not path.is_file():
        return None
    try:
        data = crypto.unseal(json.loads(path.read_text(encoding="utf-8"))["sealed"], _CONTEXT)
        stored = Stored(data["base"], data["url"], data.get("previous"), data["switched_at"])
    except (ValueError, KeyError, TypeError) as exc:
        raise RuntimeError(
            f"Nie można odczytać wybranej bazy danych z pliku {path}. Przywróć klucz szyfrowania instalacji albo "
            "usuń ten plik, żeby wrócić do bazy z ABPM_DATABASE_URL."
        ) from exc
    return stored if stored.base == settings.database_url else None


def effective_url(settings: Settings) -> str:
    stored = load(settings)
    return stored.url if stored else settings.database_url


def save(settings: Settings, url: str, previous: str | None, switched_at: str = "") -> None:
    path = path_of(settings)
    path.parent.mkdir(parents=True, exist_ok=True)
    data = {
        "base": settings.database_url,
        "url": url,
        "previous": previous,
        "switched_at": switched_at or datetime.now(UTC).isoformat(),
    }
    parsed = make_url(url)
    kind = parsed.get_backend_name()
    body = {
        # jawnie tylko to, czego potrzebuje instalator do kopii zapasowej
        "kind": kind,
        "file": str(Path(parsed.database or "").resolve()) if kind == "sqlite" else None,
        "sealed": crypto.seal(data, _CONTEXT),
    }
    tmp = path.with_suffix(".tmp")
    tmp.unlink(missing_ok=True)
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump(body, fh, ensure_ascii=False)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, path)


def reseal(settings: Settings) -> bool:
    """Rotacja klucza instalacji: ten sam wybór zaszyfrowany bieżącym kluczem."""
    stored = load(settings)
    if stored is None:
        return False
    save(settings, stored.url, stored.previous, stored.switched_at)
    return True


def describe(url: str) -> dict[str, Any]:
    """Opis bazy do pokazania: bez hasła."""
    parsed = make_url(url)
    if parsed.get_backend_name() == "sqlite":
        return {"kind": "sqlite", "database": str(Path(parsed.database or "").resolve())}
    return {
        "kind": "postgresql",
        "host": parsed.host,
        "port": parsed.port or 5432,
        "database": parsed.database,
        "username": parsed.username,
        "ssl": str(parsed.query.get("ssl", "prefer")),
    }
