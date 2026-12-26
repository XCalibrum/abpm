# SPDX-License-Identifier: LicenseRef-ABPM
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from app.core import listing


@dataclass
class Item:
    name: str
    folder_id: str | None = None
    created_at: datetime = datetime(2026, 1, 1)
    updated_at: datetime = datetime(2026, 1, 1)


def test_polish_order_and_letters():
    names = ["Łąka", "Las", "Mak", "Źródło", "Zupa", "2 koty", "ćwik", "Cyrk"]
    found = listing.arrange([Item(n) for n in names])
    assert [i.name for i in found.items] == [
        "2 koty",
        "Cyrk",
        "ćwik",
        "Las",
        "Łąka",
        "Mak",
        "Zupa",
        "Źródło",
    ]
    assert found.letters == [("C", 2), ("L", 2), ("M", 1), ("Z", 2), ("#", 1)]


def test_dates_sort_newest_first_and_ties_by_name():
    rows = [
        Item("B", updated_at=datetime(2026, 1, 1)),
        Item("A", updated_at=datetime(2026, 1, 1)),
        Item("C", updated_at=datetime(2026, 2, 1)),
    ]
    assert [i.name for i in listing.arrange(rows, sort="updated").items] == ["C", "A", "B"]
    oldest = listing.arrange(rows, sort="updated", direction="asc", limit=2, offset=1)
    assert [i.name for i in oldest.items] == ["B", "C"] and oldest.total == 3
