# SPDX-License-Identifier: LicenseRef-ABPM
"""Model, przedział ufności, liczby raportu, cechy i odcisk definicji (bez bazy, dane zmyślone)."""

from __future__ import annotations

import random
from datetime import UTC, datetime, timedelta

import pytest

from modules.autonomy import features
from modules.autonomy.definition import fingerprint
from modules.autonomy.model import (
    Case,
    Condition,
    Decided,
    Feature,
    Prediction,
    _tidy,
    lower_bound,
    needed,
    nice,
    replay,
)
from modules.autonomy.report import step_stats, summary
from modules.forms import Form
from modules.human import HumanTask
from modules.processes import ProcessSpec

START = datetime(2026, 1, 1, tzinfo=UTC)


def _sale(n: int, amount: float, outcome: str, batch: str | None = None) -> Decided:
    at = START + timedelta(hours=n)
    found = {"form.kwota": Feature("form.kwota", "Kwota", amount)}
    return Decided(Case(f"t{n:05}", at, found), at + timedelta(minutes=5), outcome, batch)


def _by_amount(count: int, limit: float = 200) -> list[Decided]:
    """Człowiek przyjmuje sprawy do ``limit``, a droższe odrzuca."""
    rnd = random.Random(7)  # noqa: S311
    out = []
    for n in range(count):
        amount = float(rnd.randint(1, 400))
        out.append(_sale(n, amount, "approve" if amount <= limit else "reject"))
    return out


def test_split_is_readable_and_beats_the_usual_decision():
    pairs = replay(_by_amount(300))
    _last, p = pairs[-1]
    assert next((c.label, c.op, c.value) for c in p.rule) in (
        ("Kwota", "le", 200.0),
        ("Kwota", "gt", 200.0),
    )
    stats = step_stats(pairs, 0.9)
    assert stats["agreement"] > 0.9 > 0.7 > stats["baseline"]
    assert {c["status"] for c in stats["classes"]} & {"predictable"}


def test_replay_never_looks_ahead():
    """Zmiana wszystkiego, co stało się później, nie zmienia żadnego wcześniejszego przewidywania."""
    history = _by_amount(200)
    whole = replay(history)
    for cut in (4, 30, 57, 120, 199):
        later = [
            Decided(d.case, d.done, "reject" if d.outcome == "approve" else "approve", "zbiorcza")
            for d in history[cut:]
        ]
        changed = replay([*history[:cut], *later])
        assert [p for _d, p in changed[: cut + 1]] == [p for _d, p in whole[: cut + 1]]


def test_decision_made_after_the_task_was_created_is_unknown_to_it():
    """Dwadzieścia zadań otwartych naraz: żadne nie zna odpowiedzi na pozostałe."""
    found = {"form.kwota": Feature("form.kwota", "Kwota", 1.0)}
    history = [
        Decided(Case(f"t{n}", START, found), START + timedelta(minutes=n + 1), "approve")
        for n in range(20)
    ]
    assert {p.outcome for _d, p in replay(history)} == {None}
    # decyzja z tej samej chwili co utworzenie zadania też nie jest wcześniejsza
    late = Decided(Case("x", history[4].done, found), history[4].done + timedelta(1), "approve")
    assert dict((d.case.id, p) for d, p in replay([*history[:5], late]))["x"].outcome is None


def test_noise_is_not_split():
    rnd = random.Random(3)  # noqa: S311
    history = [_sale(n, rnd.randint(1, 400), rnd.choice(["approve", "reject"])) for n in range(200)]
    rules = {p.rule for _d, p in replay(history)}
    assert len(rules - {()}) <= 2
    assert step_stats(replay(history), 0.9)["predictable"] == 0


def test_batch_of_fifty_counts_as_one_decision():
    batch = [_sale(n, 10, "approve", "b1") for n in range(50)]
    stats = step_stats(replay([*batch, _sale(99, 10, "approve")]), 0.9)
    assert (stats["cases"], stats["decisions"], stats["batches"]) == (51, 2, 1)
    # w nauce też: 50 spraw z jednej odpowiedzi to za mało na przewidywanie
    assert replay([*batch, _sale(99, 10, "approve")])[-1][1].outcome is None
    # przeciw jednej decyzji zbiorczej wygrywa dziesięć zwykłych
    singles = [_sale(60 + n, 10, "reject") for n in range(10)]
    assert replay([*batch, *singles, _sale(99, 10, "reject")])[-1][1].outcome == "reject"


def test_batch_is_a_hit_only_when_every_case_agrees():
    guess = Prediction("approve", "approve")
    pairs = [(_sale(n, 1, "approve"), guess) for n in range(29)]
    pairs += [(_sale(50, 1, "approve", "b"), guess), (_sale(51, 1, "reject", "b"), guess)]
    stats = step_stats(pairs, 0.9)
    assert (stats["measured"], stats["agreed"]) == (30, 29)


def test_small_sample_has_no_percent():
    stats = step_stats(replay([_sale(n, 1, "approve") for n in range(34)]), 0.9)
    assert stats["measured"] == 29
    assert stats["agreement"] is stats["lower"] is stats["baseline"] is stats["agreed"] is None
    assert stats["classes"] == [] and stats["few"] == 34


@pytest.mark.parametrize(
    ("hits", "total", "expected"),
    [(10, 10, 0.7411), (299, 299, 0.9900), (9, 10, 0.6058), (50, 100, 0.4136), (0, 10, 0.0)],
)
def test_lower_bound_matches_clopper_pearson(hits, total, expected):
    assert lower_bound(hits, total) == pytest.approx(expected, abs=2e-4)


def test_threshold_99_needs_about_three_hundred_decisions():
    assert [needed(t) for t in (0.9, 0.95, 0.99)] == [30, 59, 299]
    assert lower_bound(298, 298) < 0.99 <= lower_bound(299, 299) + 1e-12


def _info(decisions: int, predictable: int, few: int, required: bool = False):
    pair = {"cases": decisions, "batches": 0, "required": required}
    return {"decisions": decisions, "predictable": predictable, "few": few, **pair}, []


def test_verdict_and_required_steps():
    assert summary([_info(100, 30, 0)])["verdict"] == "worth"
    assert summary([_info(100, 5, 10)])["verdict"] == "abandon"
    assert summary([_info(100, 5, 40)])["verdict"] == "few"
    tiny = summary([_info(29, 29, 0)])
    assert (tiny["verdict"], tiny["share"]) == ("few", None)
    both = summary([_info(100, 0, 0), _info(400, 400, 0, required=True)])
    assert (both["decisions"], both["required"], both["verdict"]) == (100, 400, "abandon")


def test_case_changed_by_the_human_is_never_predictable():
    pairs = replay([_sale(n, 1, "changed") for n in range(80)])
    stats = step_stats(pairs, 0.9)
    assert [c["status"] for c in stats["classes"]] == ["human"]
    assert stats["predictable"] == 0 and stats["agreement"] == 1


def test_nice_thresholds():
    assert [nice(x) for x in (0, 183, 240, 0.034, 7400, -183)] == [0, 200, 200, 0.03, 8000, -200]


def test_same_range_has_one_name():
    low, high = Condition("k", "K", "gt", 100.0), Condition("k", "K", "le", 400.0)
    kind = Condition("a", "A", "is", "x")
    wide = Condition("k", "K", "le", 500.0)
    assert _tidy([wide, low, kind, high]) == _tidy([kind, high, low]) == (kind, low, high)


def test_missing_value_goes_to_the_other_side():
    case = Case("a", START, {})
    assert not Condition("k", "", "le", 5).holds(case) and Condition("k", "", "gt", 5).holds(case)
    assert not Condition("k", "", "is", True).holds(case)
    one = Case("b", START, {"k": Feature("k", "", 1)})
    assert not Condition("k", "", "is", True).holds(one)  # liczba 1 to nie „tak”


# ---------------------------------------------------------------- cechy


def _form(*fields: dict) -> Form:
    return Form.model_validate({"sections": [{"fields": list(fields)}]})


def _task(**extra) -> HumanTask:
    base = {"kind": "review", "allow_reject": True, "final": False, "prefill": {}, "response": {}}
    return HumanTask(**{**base, **extra})


def test_features_are_only_measurable_values():
    form = _form(
        {"key": "kwota", "label": "Kwota", "type": "number"},
        {"key": "typ", "label": "Typ", "type": "choice", "options": ["A", "B"]},
        {"key": "pilne", "label": "Pilne", "type": "boolean"},
        {"key": "klient", "label": "Klient", "type": "text"},
        {"key": "opiekun", "label": "Opiekun", "type": "user"},
        {"key": "pesel", "label": "PESEL", "type": "number"},
        {"key": "nr_konta", "label": "Nr konta", "type": "number"},
        {"key": "pole", "label": "Hasło (password)", "type": "number"},
        {"key": "marza", "label": "Marża", "type": "number"},
        {"key": "ryzyko", "label": "Ryzyko", "type": "choice", "options": ["niskie"]},
        {"key": "dzien", "label": "Dzień", "type": "date"},
    )
    values = {
        "kwota": "120.5",
        "typ": "A",
        "pilne": True,
        "klient": "Jan Zmyślony",
        "opiekun": "u1",
        "pesel": 1,
        "nr_konta": 2,
        "pole": 3,
        "marza": "[POUFNE]",  # pole poufne rekordu przychodzi zamaskowane
        "ryzyko": "[POUFNE]",
        "dzien": "2026-01-01",
    }
    found = features.of_task(_task(prefill=values), form, Form(), None, attempt=2, foreign=False)
    assert {k: f.value for k, f in found.items()} == {
        "sys.attempt": 2,
        "sys.final": False,
        "sys.foreign": False,
        "form.kwota": 120.5,
        "form.typ": "A",
        "form.pilne": True,
    }


def test_outcome_tells_an_edit_from_plain_approval():
    form = _form({"key": "kwota", "label": "Kwota", "type": "number"})
    task = _task(form=form.model_dump(), prefill={"kwota": 5}, undecided=[])
    task.response = {"decision": "approve", "values": {"kwota": 5}, "text": "Ładnie"}
    assert features.outcome(task) == "approve"
    task.response = {"decision": "approve", "values": {"kwota": 6}}
    assert features.outcome(task) == "changed"
    task.response = {"decision": "reject", "text": "Nie"}
    assert features.outcome(task) == "reject"


def test_only_real_decisions_are_measured():
    assert features.measured(_task()) and features.measured(_task(kind="approval"))
    assert not features.measured(_task(allow_reject=False))
    assert not features.measured(_task(world_id="w"))
    for kind in ("question", "manual", "ack", "repair", "repair_process"):
        assert not features.measured(_task(kind=kind)), kind


# ---------------------------------------------------------------- odcisk definicji


def _spec(**changes) -> ProcessSpec:
    step = {"pool": "system", "kind": "review", "form": {"sections": []}}
    data = {
        "name": "Zwroty",
        "pools": [{"id": "system", "system": True}],
        "steps": [
            {**step, "id": "a", "title": "A", **changes.get("a", {})},
            {**step, "id": "b", "title": "B", **changes.get("b", {})},
            {**step, "id": "c", "title": "C", **changes.get("c", {})},
        ],
        "edges": [
            {"id": "e1", "source": "a", "target": "b"},
            {"id": "e2", "source": "b", "target": "c"},
        ],
        "start": "a",
        "description": changes.get("description", ""),
    }
    return ProcessSpec.model_validate(data)


def test_history_is_cut_by_this_step_and_everything_before_it():
    old = fingerprint(_spec(), "b")
    for change in ({"a": {"instructions": "x"}}, {"b": {"instructions": "x"}}):
        assert fingerprint(_spec(**change), "b") != old, change
    for change in (
        {"c": {"instructions": "x"}},
        {"b": {"title": "Nowa nazwa", "notify": True}},
        {"b": {"assignees": {"user_ids": ["u1"]}}},
        {"description": "x"},
    ):
        assert fingerprint(_spec(**change), "b") == old, change
