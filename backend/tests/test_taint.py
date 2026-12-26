# SPDX-License-Identifier: LicenseRef-ABPM
"""Etykieta pochodzenia: łączenie, źródła, zapis i odczyt."""

from __future__ import annotations

import itertools

import pytest

from app.core.taint import (
    CLEAN,
    FOREIGN,
    INTERNAL,
    MAX_SOURCES,
    ORDER,
    OWN_DATA,
    TRUSTED,
    Mark,
    foreign,
    join,
    worst,
)


def test_worst_label_wins_regardless_of_order():
    for labels in itertools.permutations((*ORDER, None)):
        assert worst(*labels) == FOREIGN
    assert worst(TRUSTED, INTERNAL) == INTERNAL
    assert worst() == worst(None) == TRUSTED


def test_join_collects_sources_once_and_limits_only_the_list():
    a, b = foreign("web", "a.example"), foreign("file", "umowa.pdf")
    both = join(CLEAN, a, OWN_DATA, b, a, None)
    assert both.foreign and [x.name for x in both.sources] == ["a.example", "umowa.pdf"]
    many = join(*(foreign("web", str(i)) for i in range(MAX_SOURCES + 5)))
    assert many.foreign and len(many.sources) == MAX_SOURCES
    assert join(CLEAN, OWN_DATA) == OWN_DATA and join() == CLEAN


def test_confirmation_needs_every_foreign_part():
    seen, unseen = foreign("mail").seen_by_human(), foreign("web")
    assert seen.confirmed and seen.foreign  # zatwierdzenie nie czyści etykiety
    assert join(seen, CLEAN, OWN_DATA).confirmed
    assert not join(seen, unseen).confirmed
    assert not CLEAN.seen_by_human().confirmed


def test_mark_survives_json():
    mark = join(foreign("web_form", "  Zgłoszenia \n www "), OWN_DATA).seen_by_human()
    assert Mark.from_dict(mark.to_dict()) == mark
    assert mark.sources[0].name == "Zgłoszenia www"


@pytest.mark.parametrize("raw", [None, "foreign", 3, [], {}, {"label": "zła"}, {"label": None}])
def test_broken_record_is_no_mark(raw):
    assert Mark.from_dict(raw) is None


def test_broken_sources_do_not_lose_the_label():
    mark = Mark.from_dict({"label": "foreign", "sources": [1, {"name": "x"}, {"kind": "web"}]})
    assert mark is not None and mark.foreign and [x.kind for x in mark.sources] == ["web"]
