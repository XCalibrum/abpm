# SPDX-License-Identifier: LicenseRef-ABPM
"""Pomiar skanera i twierdzeń ``calc`` na zmyślonych przykładach.

Dwa zestawy: ``pomiar.json`` (powstał w etapie 1, na nim stroimy) i ``pomiar_kontrolny.json`` (zatwierdzony w gicie, zanim
pierwszy raz policzono na nim wynik, kodu pod niego nie zmieniamy). Są w nich też błędy, których skaner z zasady nie widzi
(wartość z innego wiersza, godziny, małe liczby), wartości z wiedzy agenta i agent, który nie zgłosił działania albo pomylił
ścieżkę. Bloki ``abpm-proof`` napisał człowiek według zasady z ``rules.py``: pomiar mówi, jak działa sprawdzacz, gdy agent
stosuje zasadę, a nie jak często prawdziwy model ją stosuje.

Pierwszy, ślepy wynik zestawu kontrolnego (2026-12-26): wykrywalność 82/89 = 92,1 %, fałszywe alarmy 7/120 = 5,8 %, więc
powyżej celu 5 %. Trzy z siedmiu alarmów to godzina przed dwukropkiem („o 9:30:”), błąd rozpoznawania poprawiony już po
tym pomiarze. Późniejsze liczby z tego zestawu nie są więc niezależne.

Trzy sposoby liczenia:
- ``bez dowodu``: tak jak w etapie 1, agent nie dodaje bloku,
- ``błąd w tekście``: działanie w bloku jest dobre, a agent źle przepisał wartość do tekstu,
- ``błąd wszędzie``: agent pomylił się w liczeniu i tę samą złą wartość podał w bloku.

Alarm to wartość, którą krok pokaże jako niepotwierdzoną. Progi w asercjach pilnują, żeby wynik się nie pogorszył.
Liczby: ``pytest modules/proof/tests/test_measure.py -s``.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path

import pytest

from modules.proof import RULE, Finding, Material, ToolOutput, analyze, is_unproven

FIXTURES = Path(__file__).parent / "fixtures"
SETS = {
    "strojenie": json.loads((FIXTURES / "pomiar.json").read_text(encoding="utf-8")),
    "kontrolny": json.loads((FIXTURES / "pomiar_kontrolny.json").read_text(encoding="utf-8")),
}
ALL = [pytest.param(c, id=f"{name}: {c['name']}") for name, cases in SETS.items() for c in cases]
#: ciąg cyfr z separatorami w środku, celowo niezależny od rozpoznawania w module
_DIGITS = re.compile(r"\d")


def block(case: dict, wrong: dict | None = None) -> str:
    """Blok agenta. ``wrong``: agent pomylił się w liczeniu, więc zła wartość jest też w twierdzeniu."""
    claims = [dict(c) for c in case.get("proof", [])]
    if not claims:
        return ""
    if wrong:
        for c in claims:
            if c["value"] in wrong["from"] or wrong["from"] in c["value"]:
                c["value"] = wrong["to"]
    return f"\n\n```abpm-proof\n{json.dumps({'claims': claims}, ensure_ascii=False)}\n```"


def findings(case: dict, result: str, proof: str = "") -> list[Finding]:
    tools = [ToolOutput(f"t{i}", f"u{i}", "usluga", t) for i, t in enumerate(case["tools"], 1)]
    return analyze(Material(result=result + proof, prompt=case["prompt"], tools=tools)).findings


def alarm_at(case: dict, result: str, start: int, end: int, proof: str = "") -> bool:
    return any(
        is_unproven(f) and f.atom.start < end and start < f.atom.end
        for f in findings(case, result, proof)
    )


def rate(part: int, whole: int) -> str:
    return f"{part}/{whole} = {100 * part / whole:.1f}%"


@pytest.mark.parametrize("name", SETS)
def test_fixture_is_consistent(name):
    for case in SETS[name]:
        for err in case["errors"]:
            assert case["result"].count(err["from"]) == 1, (case["name"], err)
        for text in case["derived"]:
            assert text in case["result"], (case["name"], text)


@pytest.mark.parametrize("mode", ["bez dowodu", "błąd w tekście", "błąd wszędzie"])
@pytest.mark.parametrize("name", SETS)
def test_injected_errors_are_detected(name, mode):
    seen: Counter[str] = Counter()
    caught: Counter[str] = Counter()
    missed = []
    derived = derived_hit = 0
    for case in SETS[name]:
        for err in case["errors"]:
            at = case["result"].index(err["from"])
            changed = case["result"].replace(err["from"], err["to"])
            is_derived = any(d in err["from"] or err["from"] in d for d in case["derived"])
            proof = "" if mode == "bez dowodu" else block(case)
            if mode == "błąd wszędzie" and is_derived:
                proof = block(case, err)
            seen[err["type"]] += 1
            found = alarm_at(case, changed, at, at + len(err["to"]), proof)
            derived += is_derived
            derived_hit += is_derived and found
            if found:
                caught[err["type"]] += 1
            else:
                missed.append(f"{case['name']}: {err['from']} -> {err['to']} ({err['type']})")
    total, hit = sum(seen.values()), sum(caught.values())
    print(f"\n[{name}, {mode}] wykryte wstrzyknięte błędy: {rate(hit, total)}")
    print(f"  w danych policzonych: {rate(derived_hit, derived)}")
    print(f"  w danych przepisanych: {rate(hit - derived_hit, total - derived)}")
    print("  niewykryte:\n    " + "\n    ".join(missed))
    assert hit / total >= 0.85


@pytest.mark.parametrize("name", SETS)
def test_single_digit_changes_are_detected(name):
    """Każda cyfra każdego wyniku zmieniona osobno: pomiar bez ręcznego doboru błędów."""
    total = hit = 0
    for case in SETS[name]:
        text, proof = case["result"], block(case)
        for m in _DIGITS.finditer(text):
            changed = text[: m.start()] + str((int(m.group()) + 3) % 10) + text[m.end() :]
            total += 1
            hit += alarm_at(case, changed, m.start(), m.end(), proof)
    print(f"\n[{name}] wykryte zmiany jednej cyfry: {rate(hit, total)}")
    assert hit / total >= 0.80


@pytest.mark.parametrize("mode", ["bez dowodu", "z dowodem"])
@pytest.mark.parametrize("name", SETS)
def test_false_alarms_on_correct_results(name, mode):
    direct = derived = all_direct = all_derived = unknown = clean = 0
    alarms = []
    for case in SETS[name]:
        spans = [
            (m.start(), m.end())
            for text in case["derived"]
            for m in re.finditer(re.escape(text), case["result"])
        ]
        flagged = 0
        for f in findings(case, case["result"], block(case) if mode == "z dowodem" else ""):
            is_derived = any(a < f.atom.end and f.atom.start < b for a, b in spans)
            all_derived += is_derived
            all_direct += not is_derived
            alarm = is_unproven(f)
            unknown += f.state == "unknown" and not alarm
            if alarm:
                flagged += 1
                derived += is_derived
                direct += not is_derived
                alarms.append(f"{case['name']}: {f.atom.text} ({f.reason})")
        clean += flagged == 0
    total = rate(direct + derived, all_direct + all_derived)
    print(f"\n[{name}, {mode}] fałszywe alarmy łącznie: {total}")
    print(f"  dane przepisane: {rate(direct, all_direct)}, policzone: {rate(derived, all_derived)}")
    print(f"  bez rozstrzygnięcia: {rate(unknown, all_direct + all_derived)}")
    print(f"  wyniki bez żadnego alarmu: {rate(clean, len(SETS[name]))}")
    print("  alarmy:\n    " + "\n    ".join(alarms))
    assert direct / all_direct < 0.05
    if mode == "z dowodem":
        assert (direct + derived) / (all_direct + all_derived) < 0.05


@pytest.mark.parametrize("name", SETS)
def test_overhead_from_text_length(name):
    """Narzut zasady i bloku liczony z długości tekstu (tokeny są do niej proporcjonalne)."""
    base = sum(len(c["prompt"]) + sum(map(len, c["tools"])) + len(c["result"]) for c in SETS[name])
    blocks = [len(block(c)) for c in SETS[name]]
    results = sum(len(c["result"]) for c in SETS[name])
    print(f"\n[{name}] zasada: {len(RULE)} znaków, blok średnio {sum(blocks) / len(blocks):.0f}")
    print(f"  blok do długości wyniku: {rate(sum(blocks), results)}")
    whole = len(RULE) * len(blocks) + sum(blocks)
    print(f"  zasada i blok do samej treści (polecenie, źródła, wynik): {rate(whole, base)}")


@pytest.mark.parametrize("case", ALL)
def test_cut_source_never_gives_false(case):
    """Ten sam zestaw z uciętym źródłem: ani jednego „fałsz”, także na błędnych wynikach."""
    cut = {**case, "tools": [*case["tools"], '{"items":[{"no":"FV\n[ucięto 5120 znaków]']}
    for err in case["errors"]:
        changed = case["result"].replace(err["from"], err["to"])
        assert [f for f in findings(cut, changed) if f.state == "naked"] == []
