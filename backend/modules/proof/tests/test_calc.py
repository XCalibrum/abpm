# SPDX-License-Identifier: LicenseRef-ABPM
"""Działania ``calc`` na źródłach wskazanych w ``from``, numery wywołań z bramy i teksty zasady."""

from __future__ import annotations

import json
import time

import pytest

from modules.proof import (
    RULE,
    Material,
    ToolOutput,
    analyze,
    better,
    check_claims,
    fix_prompt,
    judge,
    note,
    parse_proof,
    strip_proof,
    tool_outputs,
)
from modules.proof.atoms import extract
from modules.proof.rules import own_prompt
from modules.proof.service import gather

ROWS = {
    "status": 200,
    "data": {
        "items": [
            {"total": 1240.5, "day": "2026-11-30"},
            {"total": 2479.5, "day": "2026-12-10"},
            {"total": None},
        ],
        "days": 30,
        "at": "2026-12-07",
        "name": "Przykład",
        "dual": "1.240",
    },
}
TOOLS = [
    ToolOutput("t1", "u1", "mcp__abpm__faktury", json.dumps(ROWS)),
    ToolOutput("t2", "u2", "Read", "     1\tCena 3.450,00 zł, VAT 23%, start 11.01.2027"),
    ToolOutput("t3", "u3", "mcp__abpm__delegate_to_agent", '{"kwota": 777}'),
    ToolOutput("t4", "u4", "Write", '{"kwota": 888}'),
]


def calc(expr: str, value, sources=("t1:items[*].total",), more: list | None = None):
    claim = {"id": "c1", "kind": "calc", "from": list(sources), "expr": expr, "value": value}
    text = f"```abpm-proof\n{json.dumps({'claims': [claim, *(more or [])]})}\n```"
    evidence = gather(TOOLS, [("input", "Rabat 15 procent")])
    return check_claims(parse_proof(text).claims, TOOLS, ["Rabat 15 procent"], evidence)[0]


@pytest.mark.parametrize(
    ("expr", "value", "sources"),
    [
        ("sum(s1)", "3 720,00 zł", ["t1:items[*].total"]),
        ("sum(s1)", 3720, ["[t1]:data.items[*].total"]),
        ("avg(s1)", "1 860", ["t1:items[*].total"]),
        ("count(s1)", 3, ["t1:items"]),
        ("max(s1)-min(s1)", "1239", ["t1:items[*].total"]),
        ("round(s1/s2*100, 1)", "50%", ["t1:items[0].total", "t1:items[1].total"]),
        ("s1/s2", "50%", ["t1:items[0].total", "t1:items[1].total"]),
        ("s1+s2", "6 stycznia 2027", ["t1:at", "t1:days"]),
        ("s2-s1", 7, ["t1:items[0].day", "t1:at"]),
        ("3450*(1+23/100)", "4243,50 zł", ["t2"]),
        ("3450*(1+23/100)", "4243,50 zł", ["Read"]),
        ('"11.01.2027"+30', "10.02.2027", ["t2", "t1"]),
        ("s1*(1-15/100)", "1054,43", ["t1:items[0].total", "input"]),
        ("s1*2", "2480", ["t1:dual"]),
        ("sum(s1)*1000", "3,72 mln", ["t1:items[*].total"]),
    ],
)
def test_calculation_from_sources_is_confirmed(expr, value, sources):
    verdict = calc(expr, value, sources)
    assert (verdict.outcome, verdict.reason) == ("confirmed", ""), verdict


@pytest.mark.parametrize(
    ("expr", "value", "sources", "outcome", "reason"),
    [
        ("sum(s1)", "3 270,00", ["t1:items[*].total"], "refuted", "result_differs"),
        ("s1+s2", "7 stycznia 2027", ["t1:at", "t1:days"], "refuted", "result_differs"),
        ("s1", 1, ["t1:nie.ma"], "refuted", "no_path"),
        ("s1", 1, ["t9:items"], "refuted", "no_such_call"),
        ("s1", 777, ["t3:kwota"], "unknown", "other_agent"),
        ("s1", 888, ["t4:kwota"], "refuted", "own_text"),
        ("s1", 1, ["t2:cena"], "unknown", "not_structured"),
        ("s1*3", 3721.5, ["t1:items[0].total"], "unknown", "constant_without_source"),
        ("100*12+60", 1260, [], "invalid", "no_operand"),
        ("s2", 1, ["t1:days"], "invalid", "bad_expr"),
        ("s1", "Przykład", ["t1:name"], "invalid", "no_value"),
        ("s1+1", 5, ["t1:name"], "invalid", "bad_expr"),
        ("s1/0", 5, ["t1:days"], "invalid", "not_computable"),
        ('s1+"abc"', 5, ["t1:days"], "invalid", "bad_expr"),
        ("c1+1", 5, ["t1:days"], "invalid", "bad_expr"),
    ],
)
def test_calculation_without_proof_is_not_confirmed(expr, value, sources, outcome, reason):
    verdict = calc(expr, value, sources)
    assert (verdict.outcome, verdict.reason) == (outcome, reason)


@pytest.mark.parametrize(
    "expr",
    [
        "__import__('os').system('echo')",
        "().__class__",
        "s1.__class__",
        "9**9**9",
        "[x for x in s1]",
        "(lambda: 1)()",
        "open('x')",
        "sum(s1, start=1)",
        "s1[0]",
        "1 if s1 else 2",
        "'2026-01-01'*99999999",
        "(" * 240 + "1" + ")" * 240,
        "-" * 490 + "1",
        "1" * 499,
        "round(s1, 99)",
    ],
)
def test_parser_refuses_everything_but_arithmetic(expr):
    started = time.monotonic()
    assert calc(expr, 1).outcome in ("invalid", "refuted")
    assert time.monotonic() - started < 1


def test_claims_reaching_each_other_do_not_loop():
    second = {"id": "c2", "kind": "calc", "from": ["c1"], "expr": "c1", "value": 5}
    assert calc("c2", 5, ["c2"], [second]).outcome in ("invalid", "unknown")


def events(*calls):
    out = []
    for i, (name, ref, text) in enumerate(calls):
        out.append(("tool_use", {"id": f"u{i}", "name": name}))
        data = {"tool_use_id": f"u{i}", "text": text}
        out.append(("tool_result", data | ({"ref": ref} if ref else {})))
    return out


def test_gateway_numbers_win_over_call_order():
    found = tool_outputs(events(("Read", "", "a"), ("x", "t2", "b"), ("y", "t1", "c")))
    assert [(t.ref, t.text) for t in found] == [("", "a"), ("t2", "b"), ("t1", "c")]
    plain = tool_outputs(events(("Read", "", "a"), ("x", "", "b")))
    assert [t.ref for t in plain] == ["t1", "t2"]


def test_numbered_call_from_earlier_turn_can_be_used():
    old = tool_outputs(events(("mcp__abpm__x", "t1", '{"a": 5000, "b": 700}')))
    text = (
        'Razem 5700.\n```abpm-proof\n{"claims":[{"id":"c1","kind":"calc",'
        '"from":["t1:a","t1:b"],"expr":"s1+s2","value":5700}]}\n```'
    )
    assert judge(analyze(Material(text, earlier_tools=old))).unproven == ()


def test_rule_and_fix_prompt_are_never_a_source():
    fix = fix_prompt([("99 999,00", "not_in_sources")])
    assert "99 999,00" in fix
    for prompt in (f"Zasady:\n- {RULE}\nLimit 500 zł", fix):
        assert judge(analyze(Material("Kwota 99 999,00 zł", prompt=prompt))).unproven
    assert own_prompt(f"Zasady:\n- {RULE}\nLimit 500 zł") == "Zasady:\n- \nLimit 500 zł"
    assert extract(RULE) == []  # sama zasada nie wnosi żadnej wartości


def test_table_and_data_blocks_are_checked_too():
    text = 'Gotowe.\n```abpm-table\n[{"kwota": "4 321,00"}]\n```\n```abpm-data\n{"nr": "FV/77/26"}\n```'
    found = judge(analyze(Material(text, prompt="Zrób tabelę")))
    assert [u.text for u in found.unproven] == ["4 321,00", "FV/77/26"]


def test_other_agents_text_is_not_a_source():
    tools = [ToolOutput("t1", "u1", "mcp__abpm__delegate_to_agent", "Kwota to 5 551,00 zł")]
    found = judge(analyze(Material("Kwota 5 551,00 zł", tools=tools)))
    assert [(u.text, u.reason) for u in found.unproven] == [("5 551,00", "other_agent")]
    assert found.fixable == ()


def test_refuted_claim_marks_value_that_exists_elsewhere():
    """Suma równa jednej z pozycji: sama wartość jest w źródle, ale działanie daje inną."""
    claim = {"id": "c1", "kind": "calc", "from": ["t1:items[*].total"], "expr": "sum(s1)"}
    text = f"Suma 1 240,50 zł\n```abpm-proof\n{json.dumps({'claims': [{**claim, 'value': '1 240,50'}]})}\n```"
    found = judge(analyze(Material(text, tools=TOOLS)))
    assert [(u.text, u.reason) for u in found.unproven] == [("1 240,50", "claim_refuted")]


def test_verdict_masks_secrets_and_has_no_source_text():
    secret = "ghp_" + "a1" * 15
    found = judge(analyze(Material(f"Klucz {secret} i kwota 9 876,00", tools=TOOLS)))
    dumped = json.dumps(found.to_dict(), ensure_ascii=False)
    assert secret not in dumped and "Przykład" not in dumped and "9 876,00" in dumped


@pytest.mark.parametrize(
    ("text", "cut"),
    [
        ("abc\n[ucięto 12 znaków]", True),
        ("abc…(obcięto)", True),
        ("a" * 100_000 + "…(obcięto)"[:0] + "…", True),
        ("zwykły tekst z wielokropkiem…", False),
    ],
)
def test_every_way_of_cutting_is_recognised(text, cut):
    assert ToolOutput("t1", "u1", "x", text).cut is cut


def test_better_keeps_first_result_when_fix_lost_something():
    bad = judge(analyze(Material("Kwota 9 876,00 zł")))
    good = judge(analyze(Material("Kwota nieznana")))
    whole = "Raport roczny: kwota 9 876,00 zł.\nWERDYKT: OK"
    assert better(whole, "Raport roczny: kwota do ustalenia.\nWERDYKT: OK", bad, good)
    assert not better(whole, "Poprawione.", bad, good)
    assert not better(whole, "Raport roczny: kwota do ustalenia.", bad, good)
    assert not better(whole, whole, bad, bad)


def test_strip_and_note():
    assert strip_proof("Tekst\n```abpm-proof\n{}\n```\nWERDYKT: OK") == "Tekst\n\nWERDYKT: OK"
    assert strip_proof("Tekst\n```abpm-proof\n{") == "Tekst"
    assert note([]) == ""
    assert note([{"text": "5"}, {"text": "5"}, {"text": "7"}], 9).endswith("5, 7 i jeszcze 6")


def test_time_before_colon_is_not_a_number():
    assert extract("o 9:30: spotkanie, 13:15, 10:00:59.") == []
