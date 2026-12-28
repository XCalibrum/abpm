# SPDX-License-Identifier: LicenseRef-ABPM
"""Wyciąganie powiązań z tekstu: tani krok bez AI (adresy MR i zgłoszeń) i odczyt odpowiedzi AI."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, replace

from modules.sources import relations

#: najwięcej wpisów z jednej pracy
MAX_ENTRIES = 8
#: rodzaje, których wartość musi dosłownie stać w przeczytanym tekście (model nie może jej wymyślić)
VERBATIM = ("issue", "merge_request", "link", "file")

_URL = r"https?://[^\s<>\"'`()\[\]{}|]+?"
_REFS = (
    ("merge_request", re.compile(_URL + r"/(?:-/merge_requests|pull|pullrequest)/\d+")),
    ("issue", re.compile(_URL + r"/browse/[A-Z][A-Z0-9]+-\d+")),
    ("issue", re.compile(_URL + r"/(?:-/)?issues/\d+")),
)


@dataclass(frozen=True)
class Entry:
    #: numer na liście dokumentów podanej modelowi (od 0)
    candidate: int
    kind: str
    value: str
    title: str = ""
    note: str = ""


def references(text: str) -> list[tuple[str, str]]:
    """Adresy MR i zgłoszeń ``(rodzaj, adres)`` w kolejności z tekstu."""
    found: dict[str, tuple[int, str]] = {}
    for kind, pattern in _REFS:
        for match in pattern.finditer(text):
            found.setdefault(match.group(0), (match.start(), kind))
    return [(kind, url) for url, (_, kind) in sorted(found.items(), key=lambda x: x[1][0])]


def key(kind: str, value: str) -> str:
    return hashlib.sha256(f"{kind}|{relations.value_key(value)}".encode()).hexdigest()[:24]


def merge(certain: list[Entry], proposed: list[Entry]) -> list[Entry]:
    """Pewne adresy z tekstu z opisami od modelu, a za nimi jego własne wpisy. Dokument pewnego wpisu zostaje."""
    described = {key(e.kind, e.value): e for e in reversed(proposed)}
    out = []
    for entry in certain:
        twin = described.pop(key(entry.kind, entry.value), None)
        out.append(replace(entry, title=twin.title, note=twin.note) if twin else entry)
    fixed = {key(e.kind, e.value) for e in certain}
    return out + [e for e in proposed if key(e.kind, e.value) not in fixed]


def parse(answer: str, text: str, candidates: int) -> list[Entry] | None:
    """Wpisy z odpowiedzi modelu. ``None``: odpowiedź nieczytelna (to błąd, a nie pusta lista)."""
    start, end = answer.find("{"), answer.rfind("}")
    try:
        data = json.loads(answer[start : end + 1]) if start >= 0 else None
        rows = data["powiazania"] if isinstance(data, dict) else None
    except (ValueError, KeyError):
        return None
    if not isinstance(rows, list):
        return None
    lower = text.casefold()
    out: list[Entry] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        number, kind = row.get("dokument"), str(row.get("rodzaj") or "")
        value = str(row.get("wartosc") or "").strip()
        if not isinstance(number, int) or not 1 <= number <= candidates:
            continue
        if kind not in relations.KINDS or not value or len(value) > relations.MAX_VALUE:
            continue
        if kind in VERBATIM and value.casefold() not in lower:
            continue
        out.append(
            Entry(
                number - 1,
                kind,
                value,
                str(row.get("nazwa") or "").strip()[: relations.MAX_TITLE],
                str(row.get("notatka") or "").strip()[: relations.MAX_NOTE],
            )
        )
    return out[:MAX_ENTRIES]
