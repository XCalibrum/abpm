# SPDX-License-Identifier: LicenseRef-ABPM
"""Wyrok na wynik kroku: które wartości nie mają potwierdzenia w źródle i czy agent może to jeszcze poprawić.

Wyrok nie zawiera żadnych treści ze źródeł, tylko fragmenty wyniku agenta, które i tak widać w kroku.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from app.core.redaction import redact
from modules.proof.claims import strip_proof
from modules.proof.scan import Finding
from modules.proof.service import Analysis

#: najwięcej wymienionych wartości w zapisanym wyroku
MAX_LISTED = 50
_MAX_TEXT = 120
#: powody, przy których wartość pokazujemy jako niepotwierdzoną
UNPROVEN = frozenset(
    {
        "not_in_sources",
        "claim_refuted",
        "claim_unknown",
        "inherited",
        "declared",
        "other_agent",
    }
)
#: z nich te, które agent może naprawić sam: resztę dostał z zewnątrz albo jawnie zgłosił jako własną wiedzę
FIXABLE = frozenset({"not_in_sources", "claim_refuted", "claim_unknown"})
NOTE = "Niepotwierdzone w źródle"
#: końcowe linie umowy z silnikiem i bloki danych: poprawka, która je zgubiła, zmieniłaby przebieg procesu
_KEEP = ("WERDYKT:", "```abpm-data", "```abpm-table")


@dataclass(frozen=True)
class Unproven:
    text: str
    reason: str


@dataclass(frozen=True)
class StepProof:
    """Sprawdzony wynik kroku."""

    unproven: tuple[Unproven, ...]
    #: wartości z potwierdzeniem i te, których nie dało się sprawdzić (źródło ucięte, liczba zbyt pospolita)
    confirmed: int
    unchecked: int

    @property
    def fixable(self) -> tuple[Unproven, ...]:
        return tuple(u for u in self.unproven if u.reason in FIXABLE)

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "confirmed": self.confirmed,
            "unchecked": self.unchecked,
            "unproven_count": len(self.unproven),
            "unproven": [{"text": u.text, "reason": u.reason} for u in self.unproven[:MAX_LISTED]],
        }
        return out


def is_unproven(finding: Finding) -> bool:
    return finding.reason in UNPROVEN and finding.state != "grounded"


def judge(analysis: Analysis) -> StepProof:
    listed: dict[tuple[str, str], None] = {}
    confirmed = unchecked = 0
    for f in analysis.findings:
        if is_unproven(f):
            text = str(redact(" ".join(f.atom.text.split()), text=True))[:_MAX_TEXT]
            listed[(text, f.reason)] = None
        elif f.state == "grounded":
            confirmed += 1
        else:
            unchecked += 1
    return StepProof(tuple(Unproven(*key) for key in listed), confirmed, unchecked)


def better(before: str, after: str, was: StepProof, now: StepProof) -> bool:
    """Czy poprawiony wynik można przyjąć zamiast pierwszego: cały, z tymi samymi blokami i nie gorszy."""
    old, new = strip_proof(before), strip_proof(after)
    if not new or len(new) * 2 < len(old):
        return False
    if any(mark in old and mark not in new for mark in _KEEP):
        return False
    return len(now.fixable) < len(was.fixable)


def note(unproven: Sequence[dict[str, Any]], total: int | None = None) -> str:
    """„Niepotwierdzone w źródle: 3 720,00, FV/12” (pusty tekst, gdy wszystko ma pokrycie)."""
    names = list(dict.fromkeys(str(u.get("text", "")) for u in unproven if u.get("text")))
    if not names:
        return ""
    more = max(0, (total or 0) - len(unproven))
    tail = f" i jeszcze {more}" if more else ""
    return f"{NOTE}: {', '.join(names)}{tail}"


__all__ = [
    "FIXABLE",
    "NOTE",
    "UNPROVEN",
    "StepProof",
    "Unproven",
    "better",
    "is_unproven",
    "judge",
    "note",
]
