# SPDX-License-Identifier: LicenseRef-ABPM
"""Pomiar skanera na zmyślonych przykładach (``fixtures/pomiar.json``).

Zestaw powstał przed pierwszym uruchomieniem i nie jest dobierany pod wynik: są w nim też błędy, których skaner z zasady
nie widzi (wartość z innego wiersza, godziny, małe liczby), i dane policzone przez agenta, które bez dowodu są alarmem.
Progi w asercjach pilnują tylko, żeby wynik się nie pogorszył. Liczby: ``pytest modules/proof/tests/test_measure.py -s``.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path

import pytest

from modules.proof import Finding, Material, ToolOutput, analyze

CASES = json.loads((Path(__file__).parent / "fixtures" / "pomiar.json").read_text(encoding="utf-8"))
#: ciąg cyfr z separatorami w środku, celowo niezależny od rozpoznawania w module
_DIGITS = re.compile(r"\d")


def findings(case: dict, result: str) -> list[Finding]:
    tools = [ToolOutput(f"t{i}", f"u{i}", "usluga", t) for i, t in enumerate(case["tools"], 1)]
    return analyze(Material(result=result, prompt=case["prompt"], tools=tools)).findings


def alarm_at(case: dict, result: str, start: int, end: int) -> bool:
    return any(
        f.state == "naked" and f.atom.start < end and start < f.atom.end
        for f in findings(case, result)
    )


def rate(part: int, whole: int) -> str:
    return f"{part}/{whole} = {100 * part / whole:.1f}%"


def test_fixture_is_consistent():
    for case in CASES:
        for err in case["errors"]:
            assert case["result"].count(err["from"]) == 1, (case["name"], err)
        for text in case["derived"]:
            assert text in case["result"], (case["name"], text)


def test_injected_errors_are_detected():
    seen: Counter[str] = Counter()
    caught: Counter[str] = Counter()
    missed = []
    copied = copied_hit = 0
    for case in CASES:
        for err in case["errors"]:
            at = case["result"].index(err["from"])
            changed = case["result"].replace(err["from"], err["to"])
            seen[err["type"]] += 1
            found = alarm_at(case, changed, at, at + len(err["to"]))
            if not any(d in err["from"] for d in case["derived"]):
                copied += 1
                copied_hit += found
            if found:
                caught[err["type"]] += 1
            else:
                missed.append(f"{case['name']}: {err['from']} -> {err['to']} ({err['type']})")
    total, hit = sum(seen.values()), sum(caught.values())
    print(f"\nWykryte wstrzyknięte błędy: {rate(hit, total)}")
    # dane policzone przez agenta są alarmem także wtedy, gdy są dobre, więc ich „wykrycie” niczego nie mówi
    print(f"  w tym w danych przepisanych ze źródła: {rate(copied_hit, copied)}")
    for kind, count in sorted(seen.items()):
        print(f"  {kind}: {rate(caught[kind], count)}")
    print("Niewykryte:\n  " + "\n  ".join(missed))
    assert hit / total >= 0.85


def test_single_digit_changes_are_detected():
    """Każda cyfra każdego wyniku zmieniona osobno: pomiar bez ręcznego doboru błędów."""
    total = hit = 0
    for case in CASES:
        text = case["result"]
        for m in _DIGITS.finditer(text):
            changed = text[: m.start()] + str((int(m.group()) + 3) % 10) + text[m.end() :]
            total += 1
            hit += alarm_at(case, changed, m.start(), m.end())
    print(f"\nWykryte zmiany jednej cyfry: {rate(hit, total)}")
    assert hit / total >= 0.80


def test_false_alarms_on_correct_results():
    direct = derived = all_direct = all_derived = unknown = clean = 0
    alarms = []
    for case in CASES:
        spans = [
            (m.start(), m.end())
            for text in case["derived"]
            for m in re.finditer(re.escape(text), case["result"])
        ]
        naked = 0
        for f in findings(case, case["result"]):
            is_derived = any(a < f.atom.end and f.atom.start < b for a, b in spans)
            all_derived += is_derived
            all_direct += not is_derived
            unknown += f.state == "unknown"
            if f.state == "naked":
                naked += 1
                derived += is_derived
                direct += not is_derived
                if not is_derived:
                    alarms.append(f"{case['name']}: {f.atom.text}")
        clean += naked == 0
    print(f"\nFałszywe alarmy, dane przepisane ze źródła: {rate(direct, all_direct)}")
    print(f"Fałszywe alarmy, dane policzone lub dodane przez agenta: {rate(derived, all_derived)}")
    print(f"Fałszywe alarmy łącznie: {rate(direct + derived, all_direct + all_derived)}")
    print(f"Bez rozstrzygnięcia: {rate(unknown, all_direct + all_derived)}")
    print(f"Wyniki bez żadnego alarmu: {rate(clean, len(CASES))}")
    print("Alarmy na przepisanych danych:\n  " + "\n  ".join(alarms))
    assert direct / all_direct < 0.05


@pytest.mark.parametrize("case", CASES, ids=lambda c: c["name"])
def test_cut_source_never_gives_false(case):
    """Ten sam zestaw z uciętym źródłem: ani jednego „fałsz”, także na błędnych wynikach."""
    cut = {**case, "tools": [*case["tools"], '{"items":[{"no":"FV\n[ucięto 5120 znaków]']}
    for err in case["errors"]:
        changed = case["result"].replace(err["from"], err["to"])
        assert [f for f in findings(cut, changed) if f.state == "naked"] == []
