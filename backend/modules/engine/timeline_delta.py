# SPDX-License-Identifier: LicenseRef-ABPM
"""Oś czasu po kawałku: przy trwającym przebiegu ekran dostaje tylko to, czego jeszcze nie ma.

Zdarzenie jest **ustalone** w chwili ``T``, gdy się skończyło i przebieg poszedł z niego dalej (albo stoi od minuty).
Znacznik ``since`` to ``T`` i skrót ustalonych wtedy zdarzeń razem z definicją procesu. Serwer liczy ten skrót na
nowo z bieżących danych. Zgodny oznacza, że odbiorca ma te zdarzenia dokładnie takie, więc wystarczy reszta.
Niezgodny (wznowienie od wcześniejszego kroku, nowa wersja definicji, spóźniony zapis) daje całą oś. Serwer nic
nie pamięta między zapytaniami, więc działa to tak samo na każdym węźle.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime
from typing import Any

#: ostatni krok gałęzi nie ma następnego, więc ustala się dopiero po chwili spokoju
_QUIET_US = 60_000_000


def _us(stamp: str) -> int:
    return int(datetime.fromisoformat(stamp).timestamp() * 1_000_000)


def _settled(events: list[dict[str, Any]], moment: int) -> set[tuple[str, int]]:
    out: set[tuple[str, int]] = set()
    following: dict[str, dict[str, Any]] = {}
    for e in sorted(events, key=lambda e: (e["run_id"], e["seq"]), reverse=True):
        after = following.get(e["run_id"])
        following[e["run_id"]] = e
        if not e["finished_at"]:
            continue
        done = _us(e["finished_at"])
        moved_on = after is not None and _us(after["started_at"]) <= moment
        if done <= moment and (moved_on or done <= moment - _QUIET_US):
            out.add((e["run_id"], e["seq"]))
    return out


def _digest(spec: Any, events: list[dict[str, Any]], keys: set[tuple[str, int]]) -> str:
    rows = sorted(
        (e for e in events if (e["run_id"], e["seq"]) in keys),
        key=lambda e: (e["run_id"], e["seq"]),
    )
    text = json.dumps([spec, rows], sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(text.encode()).hexdigest()[:24]


def apply(timeline: dict[str, Any], since: str = "") -> dict[str, Any]:
    """Cała oś czasu albo, przy zgodnym znaczniku ``since``, tylko zdarzenia spoza ustalonych (``delta``).

    Każde zdarzenie dostaje ``final`` (ustalone według nowego znacznika ``cursor``): odbiorca trzyma je i dokleja
    do nich następną odpowiedź.
    """
    events: list[dict[str, Any]] = timeline["events"]
    spec = timeline["spec"]
    known: set[tuple[str, int]] | None = None
    moment = 0
    head, _, digest = since.partition(".")
    if head.isdigit() and digest:
        moment = int(head)
        keys = _settled(events, moment)
        if _digest(spec, events, keys) == digest:
            known = keys
    stamps = [_us(x) for e in events for x in (e["started_at"], e["finished_at"]) if x]
    # przy kawałku chwila się nie cofa, inaczej odbiorca trzymałby więcej, niż obejmuje skrót
    latest = max([*stamps, moment if known is not None else 0], default=0)
    settled = _settled(events, latest)
    out = {
        **timeline,
        "cursor": f"{latest}.{_digest(spec, events, settled)}",
        "events": [
            {**e, "final": (e["run_id"], e["seq"]) in settled}
            for e in events
            if known is None or (e["run_id"], e["seq"]) not in known
        ],
    }
    if known is not None:
        out["delta"] = True
        del out["spec"]
    return out
