# SPDX-License-Identifier: LicenseRef-ABPM
"""Liczby raportu z par (decyzja, przewidywanie). Bez bazy.

Jednostką jest niezależna decyzja: odpowiedź zbiorcza na 50 spraw to jedna, trafiona tylko wtedy, gdy przewidywanie
zgadza się we wszystkich sprawach. Poniżej ``MIN_SAMPLE`` decyzji nie ma żadnego procentu, tylko „za mało danych”.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from modules.autonomy.model import MIN_SAMPLE, Decided, Prediction, lower_bound, needed

#: progi do wyboru w raporcie
TARGETS = (0.9, 0.95, 0.99)
DEFAULT_TARGET = 0.9
#: warunek porzucenia z planu: mniej przewidywalnych decyzji nie uzasadnia dalszych etapów
WORTH = 0.2

Pair = tuple[Decided, Prediction]


def _units(pairs: Sequence[Pair]) -> list[list[Pair]]:
    out: dict[str, list[Pair]] = {}
    for pair in pairs:
        out.setdefault(pair[0].batch or pair[0].case.id, []).append(pair)
    return list(out.values())


def measure(pairs: Sequence[Pair]) -> dict[str, Any]:
    """Zgodność par, które mają przewidywanie. Procenty dopiero przy wystarczającej liczbie decyzji."""
    units = _units([p for p in pairs if p[1].outcome is not None])
    total = len(units)
    out: dict[str, Any] = {
        "measured": total,
        "agreed": None,
        "agreement": None,
        "lower": None,
        "baseline": None,
    }
    if total >= MIN_SAMPLE:
        hits = sum(all(p.outcome == d.outcome for d, p in unit) for unit in units)
        usual = sum(all(p.baseline == d.outcome for d, p in unit) for unit in units)
        out |= {
            "agreed": hits,
            "agreement": hits / total,
            "lower": lower_bound(hits, total),
            "baseline": usual / total,
        }
    return out


def _classes(pairs: Sequence[Pair], target: float) -> tuple[list[dict[str, Any]], int, int]:
    """Rodzaje decyzji (przedział cech i przewidywana decyzja), liczba przewidywalnych i tych bez dość danych.

    Decyzja zbiorcza, która wpadła w kilka przedziałów, liczy się do sum raz. Wygrywa ostrożniejsza ocena."""
    groups: dict[tuple[Any, ...], list[Pair]] = {}
    for unit in _units(pairs):
        for pair in unit:
            p = pair[1]
            groups.setdefault((p.outcome, p.rule), []).append(pair)
    shown: list[dict[str, Any]] = []
    good, few, bad = set[str](), set[str](), set[str]()
    for (predicted, rule), members in groups.items():
        ids = {d.batch or d.case.id for d, _p in members}
        numbers = measure(members)
        if predicted is None or numbers["measured"] < MIN_SAMPLE:
            few |= ids
            continue
        if predicted == "changed":
            status = "human"
            bad |= ids  # człowiek dopisuje dane, więc nie ma czego zdjąć
        elif numbers["lower"] >= target:
            status = "predictable"
            good |= ids
        elif numbers["measured"] < needed(target):
            status = "few"
            few |= ids
        else:
            status = "below"
            bad |= ids
        shown.append(
            {
                "rule": [c.to_dict() for c in rule],
                "predicted": predicted,
                "status": status,
                **numbers,
            }
        )
    shown.sort(key=lambda c: (-c["measured"], str(c["rule"])))
    return shown, len(good - few - bad), len(few - bad)


def step_stats(pairs: Sequence[Pair], target: float) -> dict[str, Any]:
    classes, predictable, few = _classes(pairs, target)
    return {
        "decisions": len(_units(pairs)),
        "cases": len(pairs),
        "batches": len({d.batch for d, _p in pairs if d.batch}),
        **measure(pairs),
        "predictable": predictable,
        "few": few,
        "classes": classes,
    }


def summary(steps: Sequence[tuple[dict[str, Any], Sequence[Pair]]]) -> dict[str, Any]:
    """Wynik procesu z kroków, które mogą kiedyś iść bez człowieka (bez obowiązkowych)."""
    counted = [(info, pairs) for info, pairs in steps if not info["required"]]
    decisions = sum(info["decisions"] for info, _pairs in counted)
    good = sum(info["predictable"] for info, _pairs in counted)
    few = sum(info["few"] for info, _pairs in counted)
    if decisions < MIN_SAMPLE:
        verdict, share = "few", None
    else:
        share = good / decisions
        if share >= WORTH:
            verdict = "worth"
        elif (good + few) / decisions < WORTH:
            verdict = "abandon"
        else:
            verdict = "few"
    return {
        "decisions": decisions,
        "cases": sum(info["cases"] for info, _pairs in counted),
        "batches": sum(info["batches"] for info, _pairs in counted),
        **measure([pair for _info, pairs in counted for pair in pairs]),
        "predictable": good,
        "few": few,
        "share": share,
        "verdict": verdict,
        "required": sum(info["decisions"] for info, _pairs in steps if info["required"]),
        "steps": [info for info, _pairs in steps],
    }
