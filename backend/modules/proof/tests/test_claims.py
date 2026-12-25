# SPDX-License-Identifier: LicenseRef-ABPM
"""Parser bloku ``abpm-proof`` i wyroki na twierdzenia."""

from __future__ import annotations

import json

import pytest

from modules.proof import Material, ToolOutput, analyze, parse_proof

ORDERS = json.dumps(
    {
        "status": 200,
        "data": {
            "items": [
                {"no": "FV/12", "total": 1240.5, "paid": False, "due": "2026-12-24", "note": None},
                {"no": "FV/19", "total": "2 479,50 zł", "paid": True},
            ]
        },
    }
)
TOOLS = [
    ToolOutput("t1", "toolu_a", "mcp__erp__orders", ORDERS),
    ToolOutput("t2", "toolu_b", "WebFetch", "Klient zapłacił 300,00 zł dnia 24.12.2026."),
    ToolOutput("t3", "toolu_c", "mcp__erp__big", '{"data": {"x": 1' + "\n[ucięto 90000 znaków]"),
    ToolOutput("t4", "toolu_d", "mcp__erp__lost", None),
    ToolOutput(
        "t5", "toolu_e", "mcp__erp__demo", '{"status": 200, "mock": true, "data": {"x": 77}}'
    ),
    ToolOutput("t6", "toolu_f", "Write", "Zapisano 999"),
]


def block(*claims: object) -> str:
    return "Wynik.\n\n```abpm-proof\n" + json.dumps({"claims": list(claims)}) + "\n```"


def verdicts(*claims: object, prompt: str = "") -> dict[str, tuple[str, str]]:
    done = analyze(Material(result=block(*claims), prompt=prompt, tools=TOOLS))
    return {v.claim.id: (v.outcome, v.reason) for v in done.verdicts}


def quote(source: str | list[str], value: object, text: str = "", id_: str = "c1") -> dict:
    refs = source if isinstance(source, list) else [source]
    return {"id": id_, "kind": "quote", "from": refs, "value": value, "text": text}


@pytest.mark.parametrize(
    ("source", "value", "expected"),
    [
        ("t1:data.items[0].total", 1240.5, ("confirmed", "")),
        ("t1:items.0.total", "1 240,50 zł", ("confirmed", "")),
        ("toolu_a:items[1].total", 2479.5, ("confirmed", "")),
        ("t1:items[0].due", "24.12.2026", ("confirmed", "")),
        ("t1:items[0].paid", False, ("confirmed", "")),
        ("t1:items[0].paid", 0, ("refuted", "value_differs")),
        ("t1:items[0].total", 1420.5, ("refuted", "value_differs")),
        ("t1:items[0].total", -1240.5, ("refuted", "value_differs")),
        ("t1:items[0].note", "opłacona", ("refuted", "value_differs")),
        ("t1:items[7].total", 1240.5, ("refuted", "no_path")),
        ("t1:items[0].no", "FV/1", ("refuted", "value_differs")),
        ("t2", 300, ("confirmed", "")),
        ("t2", "2026-12-24", ("confirmed", "")),
        ("t2", 301, ("refuted", "not_in_source")),
        ("t3:x", 1, ("unknown", "source_cut")),
        ("t3", 555, ("unknown", "source_cut")),
        ("t4:x", 1, ("unknown", "source_missing")),
        ("t9:x", 1, ("refuted", "no_such_call")),
        ("t6", 999, ("refuted", "own_text")),
        ("input", 45, ("confirmed", "")),
        ("input", 46, ("refuted", "not_in_source")),
        (["t2", "t1:items[0].total"], 1240.5, ("refuted", "not_in_source")),
    ],
)
def test_quote(source, value, expected):
    assert verdicts(quote(source, value), prompt="Limit to 45 zł")["c1"] == expected


def test_text_must_say_the_same_as_value():
    ref = "t1:items[0].total"
    assert verdicts(quote(ref, 1240.5, "Faktura FV/12 na 1 240,50 zł"))["c1"][0] == "confirmed"
    assert verdicts(quote(ref, 1240.5, "Faktura na 1 420,50 zł"))["c1"] == (
        "refuted",
        "text_differs",
    )


def test_mock_source_is_marked():
    done = analyze(Material(result=block(quote("t5:x", 77)), tools=TOOLS))
    assert (done.verdicts[0].outcome, done.verdicts[0].mock) == ("confirmed", True)


A = quote("t1:items[0].total", 1240.5, id_="a")
B = quote("t1:items[1].total", 2479.5, id_="b")
WRONG = quote("t1:items[1].total", 9.5, id_="w")
OPEN = quote("t3:x", 5, id_="o")


def calc(expr: object, value: object, id_: str = "s") -> dict:
    return {"id": id_, "kind": "calc", "from": ["a", "b"], "expr": expr, "value": value}


@pytest.mark.parametrize(
    ("expr", "value", "expected"),
    [
        ("a+b", 3720, ("confirmed", "")),
        ("a + b", "3 720,00 zł", ("confirmed", "")),
        ("sum([a, b])", 3720, ("confirmed", "")),
        ("round(a / b * 100, 1)", 50.0, ("confirmed", "")),
        ("a/b", 0.5, ("confirmed", "")),
        ("a+b", 3270, ("refuted", "result_differs")),
        ("a+w", 1250, ("refuted", "operand_not_confirmed")),
        ("a+o", 1245.5, ("unknown", "operand_not_confirmed")),
        ("a*1.23", 1525.815, ("unknown", "constant_without_source")),
        ("a/0", 1, ("invalid", "not_computable")),
        ("a+brak", 1, ("invalid", "bad_expr")),
        ("s+1", 1, ("invalid", "bad_expr")),
        ("a**b", 1, ("invalid", "bad_expr")),
        ("__import__('os').getcwd()", 1, ("invalid", "bad_expr")),
        ("[a for a in (1,2)]", 1, ("invalid", "bad_expr")),
        ("(" * 240 + "a" + ")" * 240, 1240.5, ("invalid", "bad_expr")),
        ("1e999999*a", 1, ("invalid", "bad_expr")),
        ("round(a, 99999999)", 1, ("invalid", "bad_expr")),
        ("", 1, ("invalid", "no_expr")),
        (7, 1, ("invalid", "bad_expr")),
        ("a+b", None, ("invalid", "no_value")),
    ],
)
def test_calc(expr, value, expected):
    assert verdicts(A, B, WRONG, OPEN, calc(expr, value))["s"] == expected


def test_calc_loop_does_not_hang():
    found = verdicts(calc("y", 1, "x"), calc("x", 1, "y"))
    assert {outcome for outcome, _ in found.values()} <= {"invalid", "unknown"}


def test_long_chain_of_claims_does_not_crash():
    chain = [calc(f"c{i + 1}", 1240.5, f"c{i}") for i in range(198)]
    assert len(verdicts(*chain, quote("t1:items[0].total", 1240.5, id_="c198"))) == 199


def test_opinion_and_kinds_of_later_stages():
    found = verdicts(
        {"id": "o", "kind": "opinion", "from": ["a"], "text": "Zalega celowo"},
        {"id": "n", "kind": "absence", "from": ["t1"], "text": "Nie ma innych"},
        {"id": "e", "kind": "effect", "from": ["t1"], "text": "Zapisano"},
    )
    assert found == {
        "o": ("opinion", ""),
        "n": ("unchecked", "not_supported_yet"),
        "e": ("unchecked", "not_supported_yet"),
    }


def test_confirmed_calculation_clears_the_alarm_for_a_sum():
    prose = "Razem 3 720,00 zł.\n"
    bare = analyze(Material(result=prose, tools=TOOLS[:2]))
    proved = analyze(Material(result=prose + block(A, B, calc("a+b", 3720)), tools=TOOLS[:2]))
    assert [f.state for f in bare.findings] == ["naked"]
    assert [(f.state, f.source) for f in proved.findings] == [("grounded", "claim:s")]


@pytest.mark.parametrize(
    ("body", "error"),
    [
        ("{nie json", "bad_json"),
        ("[]", "bad_shape"),
        ('{"claims": 5}', "bad_shape"),
        ('{"claims": [{"id": "a", "value": NaN}]}', "bad_json"),
        ("[" * 100_000, "bad_json"),
        ("x" * 200_001, "too_big"),
    ],
)
def test_broken_block_is_reported_not_raised(body, error):
    proof = parse_proof(f"tekst\n```abpm-proof\n{body}\n```")
    assert (proof.found, proof.claims, proof.error) == (True, (), error)


def test_missing_and_unclosed_block():
    assert parse_proof("zwykły tekst").found is False
    assert parse_proof('```abpm-proof\n{"claims": []}').error == "not_closed"


def test_broken_items_do_not_spoil_the_good_ones():
    found = verdicts(
        "napis",
        None,
        {"id": 5},
        {"id": "a b"},
        {"id": "k", "kind": ["quote"]},
        {"id": "f", "kind": "quote", "from": {"t": 1}, "value": 1},
        {"id": "v", "kind": "quote", "from": ["t1"], "value": {"a": 1}},
        {"id": "h", "kind": "quote", "from": ["t1"], "value": 10**400},
        {"id": "n", "kind": "quote", "value": 1},
        quote("t2", 300, id_="ok"),
        quote("t2", 301, id_="ok"),
    )
    assert found.pop("ok") == ("confirmed", "")
    assert {outcome for outcome, _ in found.values()} == {"invalid"}
    assert len(found) == 10
