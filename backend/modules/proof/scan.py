# SPDX-License-Identifier: LicenseRef-ABPM
"""Skaner gołych twierdzeń: liczby, daty i identyfikatory z tekstu wyniku, których nie ma w źródłach."""

from __future__ import annotations

from collections.abc import Collection, Iterable, Sequence
from dataclasses import dataclass, replace
from typing import Literal

from modules.proof.atoms import Atom, extract
from modules.proof.claims import INPUT, Verdict
from modules.proof.evidence import Evidence

State = Literal["grounded", "naked", "unknown"]
#: najdłuższy skanowany wynik i największa liczba pozycji raportu
MAX_RESULT_CHARS = 200_000
MAX_FINDINGS = 1000


@dataclass(frozen=True)
class Finding:
    atom: Atom
    state: State
    #: ``t3``, ``input``, ``earlier``, ``context`` albo ``claim:c2``
    source: str = ""
    #: ``not_in_sources`` | ``claim_refuted`` | ``inherited`` | ``source_cut`` | ``too_small`` | ``claim_unknown``
    #: | ``declared`` (własna wiedza agenta) | ``other_agent`` (tylko w odpowiedzi innego agenta albo w pamięci)
    reason: str = ""
    approx: bool = False


def atom_key(atom: Atom) -> str:
    """Wspólny klucz tej samej danej w wynikach kolejnych kroków."""
    if atom.kind == "id":
        return f"id:{atom.compact}"
    if atom.kind == "date":
        return f"date:{atom.dates[0]}"
    return f"number:{atom.readings[0].value.normalize()}"


#: twierdzenie wskazuje źródło albo działanie, które daje inną wartość (a nie jest tylko źle zapisane)
_CONTRADICTED = frozenset({"result_differs", "value_differs", "text_differs"})


def _claimed(
    verdicts: Iterable[Verdict], outcome: str, reasons: Collection[str] | None = None
) -> Evidence:
    ev = Evidence()
    for v in verdicts:
        if reasons is not None and v.reason not in reasons:
            continue
        if v.outcome == outcome and v.claim.value is not None:
            ev.add_value(f"claim:{v.claim.id}", v.claim.value)
    return ev


def scan(
    text: str,
    evidence: Evidence,
    verdicts: Sequence[Verdict] = (),
    suspect: Collection[str] = (),
    suspect_unknown: Collection[str] = (),
    hearsay: Evidence | None = None,
) -> tuple[list[Finding], bool]:
    """(pozycje w kolejności tekstu, czy raport jest niepełny).

    ``suspect`` i ``suspect_unknown`` to klucze danych, których wcześniejszy krok nie potwierdził. Gdy taka dana
    wraca tylko z danych wejściowych kroku, nie zyskuje na wiarygodności przez samo przepisanie.
    """
    atoms = extract(text[:MAX_RESULT_CHARS])
    confirmed, open_ = _claimed(verdicts, "confirmed"), _claimed(verdicts, "unknown")
    declared, wrong = _claimed(verdicts, "opinion"), _claimed(verdicts, "refuted", _CONTRADICTED)
    out: list[Finding] = []
    for atom in atoms[:MAX_FINDINGS]:
        hit = evidence.find(atom)
        if hit and hit.source == INPUT and not atom.small:
            key = atom_key(atom)
            if key in suspect:
                out.append(Finding(atom, "naked", INPUT, "inherited"))
                continue
            if key in suspect_unknown:
                out.append(Finding(atom, "unknown", INPUT, "inherited"))
                continue
        claim = confirmed.find(atom)
        bad = wrong.find(atom)
        if bad and not bad.approx and not (claim and not claim.approx):
            out.append(Finding(atom, "naked", bad.source, "claim_refuted"))
        elif atom.small and not (claim and not claim.approx):
            out.append(Finding(atom, "unknown", reason="too_small"))
        elif hit and not (hit.approx and claim and not claim.approx):
            out.append(Finding(atom, "grounded", hit.source, approx=hit.approx))
        elif claim:
            out.append(Finding(atom, "grounded", claim.source, approx=claim.approx))
        elif pending := open_.find(atom):
            out.append(Finding(atom, "unknown", pending.source, "claim_unknown"))
        elif own := declared.find(atom):
            out.append(Finding(atom, "unknown", own.source, "declared"))
        elif told := hearsay.find(atom) if hearsay else None:
            out.append(Finding(atom, "unknown", told.source, "other_agent"))
        elif evidence.incomplete:
            out.append(Finding(atom, "unknown", reason="source_cut"))
        else:
            out.append(Finding(atom, "naked", reason="not_in_sources"))
    if evidence.incomplete:  # limit źródeł mógł zostać przekroczony dopiero w trakcie szukania
        out = [
            replace(f, state="unknown", reason="source_cut") if f.reason == "not_in_sources" else f
            for f in out
        ]
    return out, len(text) > MAX_RESULT_CHARS or len(atoms) > MAX_FINDINGS
