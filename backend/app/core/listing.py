# SPDX-License-Identifier: LicenseRef-ABPM
"""Strona listy zasobów liczona na serwerze: foldery, szukanie, filtry, litera, sortowanie.

Wywołujący podaje wiersze już zawężone uprawnieniami. Reszta dzieje się w Pythonie, więc działa identycznie na
SQLite i PostgreSQL, także dla filtrów po polach z JSON. Litera i kolejność nazw jak w przeglądarce (``listState.ts``).
"""

from __future__ import annotations

import unicodedata
from collections.abc import Callable, Collection, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Literal, Protocol

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import DomainError

SortKey = Literal["name", "created", "updated"]
SortDir = Literal["asc", "desc"]

#: największa strona listy
MAX_PAGE = 200
#: ile identyfikatorów w jednym zapytaniu (limit parametrów SQLite)
_CHUNK = 900
OTHER_LETTER = "#"
#: rozdziela kilka wartości jednego filtra (nazwy i etykiety miewają przecinki)
VALUE_SEP = "|"
_ALPHABET = {c: i for i, c in enumerate("aąbcćdeęfghijklłmnńoópqrsśtuvwxyzźż")}


class Row(Protocol):
    @property
    def name(self) -> str: ...
    @property
    def folder_id(self) -> str | None: ...
    @property
    def created_at(self) -> datetime: ...
    @property
    def updated_at(self) -> datetime: ...


def picked(value: str | None) -> list[str]:
    """Wartości jednego filtra: kilka naraz to „a|b”, pusto to filtr wyłączony."""
    return [v for v in (value or "").split(VALUE_SEP) if v]


def only(value: str | None, allowed: Collection[str], field: str) -> None:
    """Każda z wartości filtra musi być znana (inaczej 422)."""
    if any(v not in allowed for v in picked(value)):
        raise DomainError(
            "listing.bad_filter", f"Nieznana wartość filtra: {field}.", status_code=422
        )


def _plain(text: str) -> str:
    decomposed = unicodedata.normalize("NFD", text)
    bare = "".join(c for c in decomposed if not unicodedata.category(c).startswith("M"))
    return bare.replace("ł", "l").replace("Ł", "L")


def letter_of(name: str) -> str:
    """Pierwsza litera nazwy bez ogonków (Ł to L), cyfry i znaki to ``#``."""
    first = _plain(name.strip())[:1].upper()
    return first if first.isalpha() else OTHER_LETTER


def name_key(name: str) -> tuple[tuple[int, int], ...]:
    """Klucz sortowania po polsku: znaki, potem cyfry, potem litery w kolejności polskiego alfabetu."""
    out: list[tuple[int, int]] = []
    for c in name.casefold():
        if c not in _ALPHABET:
            c = _plain(c)[:1] or c
        if c in _ALPHABET:
            out.append((2, _ALPHABET[c]))
        else:
            out.append((1 if c.isdigit() else 0, ord(c)))
    return tuple(out)


@dataclass
class Listed[T]:
    #: elementy bieżącej strony
    items: list[T]
    #: liczba wszystkich pasujących (po wszystkich filtrach)
    total: int
    #: litery początkowe pasujących przed filtrem litery, z liczbą pozycji
    letters: list[tuple[str, int]]
    #: liczba elementów w każdym folderze, bez filtrów (podpisy kafelków folderów)
    folder_counts: dict[str, int]
    #: liczba wszystkich elementów przed filtrami
    all_total: int


def arrange[T: Row](
    rows: Sequence[T],
    *,
    known_folders: Collection[str] = (),
    in_folder: str | None = None,
    q: str = "",
    match: Callable[[T], bool] | None = None,
    first: Callable[[T], bool] | None = None,
    letter: str = "",
    sort: SortKey = "name",
    direction: SortDir | None = None,
    limit: int | None = None,
    offset: int = 0,
) -> Listed[T]:
    """``first``: pozycje, które idą na początek (kolejność w obu grupach zostaje). ``in_folder``: id folderu albo ``root``. Element z folderu, którego oglądający nie widzi (cudzy), liczy się
    do katalogu głównego. ``limit=None`` = bez stron."""
    folder_counts: dict[str, int] = {}
    for r in rows:
        if r.folder_id:
            folder_counts[r.folder_id] = folder_counts.get(r.folder_id, 0) + 1
    known = set(known_folders)
    needle = q.strip().casefold()

    def keep(r: T) -> bool:
        if in_folder is not None:
            home = r.folder_id if r.folder_id in known else None
            if home != (None if in_folder == "root" else in_folder):
                return False
        if needle and needle not in r.name.casefold():
            return False
        return match is None or match(r)

    found = [r for r in rows if keep(r)]
    counts: dict[str, int] = {}
    for r in found:
        counts[letter_of(r.name)] = counts.get(letter_of(r.name), 0) + 1
    letters = sorted(counts.items(), key=lambda x: (x[0] == OTHER_LETTER, name_key(x[0])))
    if letter:
        found = [r for r in found if letter_of(r.name) == letter]
    reverse = (direction or ("asc" if sort == "name" else "desc")) == "desc"
    found.sort(key=lambda r: name_key(r.name))
    if sort == "name":
        if reverse:
            found.reverse()
    else:
        # sortowanie stabilne: równe daty zostają w kolejności nazw
        found.sort(
            key=lambda r: r.created_at if sort == "created" else r.updated_at, reverse=reverse
        )
    if first is not None:
        found.sort(key=lambda r: not first(r))
    total = len(found)
    page = found if limit is None else found[offset : offset + limit]
    return Listed(page, total, letters, folder_counts, len(rows))


def id_set(value: str) -> list[str]:
    """Identyfikatory z parametru zapytania (po przecinku), najwyżej ``MAX_PAGE``."""
    return [x for x in value.split(",") if x][:MAX_PAGE]


async def load_in_order[M](s: AsyncSession, model: type[M], ids: Sequence[str]) -> list[M]:
    """Pełne encje w kolejności ``ids``. Lista czyta lekkie wiersze (nazwa, folder, daty), a całość tylko dla
    pozycji, które naprawdę wychodzą w odpowiedzi."""
    found: dict[str, M] = {}
    key: Any = model.id  # type: ignore[attr-defined]
    for start in range(0, len(ids), _CHUNK):
        for row in await s.scalars(select(model).where(key.in_(ids[start : start + _CHUNK]))):
            found[row.id] = row  # type: ignore[attr-defined]
    return [found[i] for i in ids if i in found]
