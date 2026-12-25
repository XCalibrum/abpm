# SPDX-License-Identifier: LicenseRef-ABPM
"""Rozpoznawanie liczb, dat i identyfikatorów oraz skaner na pojedynczych przypadkach."""

from __future__ import annotations

import time
from decimal import Decimal

import pytest

from modules.proof import Material, ToolOutput, analyze
from modules.proof.atoms import extract


def states(result: str, *tools: str, prompt: str = "", name: str = "usluga") -> dict[str, str]:
    outputs = [ToolOutput(f"t{i}", f"u{i}", name, t) for i, t in enumerate(tools, 1)]
    done = analyze(Material(result=result, prompt=prompt, tools=outputs))
    return {f.atom.text: f.state for f in done.findings}


@pytest.mark.parametrize(
    ("text", "value"),
    [
        ("1 240,50 zł", "1240.50"),
        ("1\u00a0240,50 zł", "1240.50"),
        ("1\u202f240,50", "1240.50"),
        ("1.240,50", "1240.50"),
        ("1,240.50", "1240.50"),
        ("1240.5", "1240.5"),
        ("1 050,00", "1050"),
        ("PLN1240", "1240"),
        ("1,2 tys. zł", "1200"),
        ("30-dniowy", "30"),
        ("15kg", "15"),
    ],
)
def test_number_notations(text, value):
    (atom,) = extract(text)
    assert atom.kind == "number"
    assert Decimal(value) in {r.value for r in atom.readings}


@pytest.mark.parametrize(
    "text",
    [
        "24.12.2026",
        "24.12.2026 r.",
        "24-12-2026",
        "2026-12-24",
        "2026-12-24T10:00:00Z",
        "24 grudnia 2026",
        "December 24, 2026",
    ],
)
def test_date_notations(text):
    (atom,) = extract(text)
    assert (atom.kind, atom.dates) == ("date", ("2026-12-24",))


def test_positions_point_into_the_original_text():
    text = "1. Faktura FV/12/2026 (https://example.com/99) na **1 240,50 zł** do 24.12.2026."
    assert [(a.kind, text[a.start : a.end]) for a in extract(text)] == [
        ("id", "FV/12/2026"),
        ("number", "1 240,50"),
        ("date", "24.12.2026"),
    ]


def test_invalid_date_is_not_a_date():
    assert all(a.kind != "date" for a in extract("45.13.2026 oraz 2026-02-31"))


def test_identifier_needs_whole_match():
    source = '{"no": "FV/120/2026"}'
    assert states("FV/12/2026", source) == {"FV/12/2026": "naked"}
    assert states("fv-120-2026", source) == {"fv-120-2026": "grounded"}


def test_value_from_input_is_grounded_and_marked():
    done = analyze(Material(result="Kwota 510 zł", prompt="Zapłać 510 zł"))
    assert [(f.state, f.source) for f in done.findings] == [("grounded", "input")]


def test_rounding_is_marked_and_one_digit_is_not_enough():
    done = analyze(Material(result="około 1,2 tys. zł", prompt="1240,50"))
    assert [(f.state, f.approx) for f in done.findings] == [("grounded", True)]
    assert states("około 5 tys. zł", '{"a": 4700}') == {"5": "naked"}


def test_cut_result_gives_unknown():
    cut = '{"items": [{"total": 100}' + "\n[ucięto 9000 znaków]"
    assert states("Kwota 7777 zł i 100 zł", cut) == {"7777": "unknown", "100": "grounded"}


def test_text_written_by_the_agent_is_not_a_source():
    assert states("Suma 7777 zł", "Zapisano: 7777 zł", name="Write") == {"7777": "naked"}


def test_moment_near_midnight_matches_polish_day():
    source = '{"at": "2026-12-24T23:30:00Z"}'
    assert states("25.12.2026 i 24.12.2026", source) == {
        "25.12.2026": "grounded",
        "24.12.2026": "grounded",
    }


@pytest.mark.parametrize(
    "text",
    [
        "1," * 60_000,
        "a-" * 60_000,
        "1 " * 60_000,
        "```abpm-x\n" * 12_000,
        "9" * 120_000,
        "1.1" * 40_000,
    ],
)
def test_hostile_text_is_scanned_in_reasonable_time(text):
    started = time.perf_counter()
    analyze(Material(result=text, prompt=text))
    assert time.perf_counter() - started < 15
