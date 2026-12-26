# SPDX-License-Identifier: LicenseRef-ABPM
"""Etykiety pochodzenia danych (układ odpornościowy, etap 1: sama obserwacja).

Każda wartość pochodzi ze źródła zaufanego (definicja procesu, człowiek z firmy), wewnętrznego (własne dane firmy) albo
obcego (poczta, formularz publiczny, WWW, partner). Wartość złożona z kilku innych dostaje najgorszą z ich etykiet.
Etykieta mówi, skąd wartość pochodzi, a nie czy jest prawdziwa albo groźna. Moduł nie zna innych modułów ani bazy.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace
from typing import Any, Literal, cast

Label = Literal["trusted", "internal", "foreign"]

TRUSTED: Label = "trusted"
INTERNAL: Label = "internal"
FOREIGN: Label = "foreign"
#: od najlepszej do najgorszej
ORDER: tuple[Label, ...] = (TRUSTED, INTERNAL, FOREIGN)

#: ile źródeł pamiętamy przy jednej wartości (etykieta zostaje pełna, ucinana jest tylko lista)
MAX_SOURCES = 20
MAX_NAME = 160


def clean_label(value: Any) -> Label | None:
    return cast(Label, value) if value in ORDER else None


def worst(*labels: Label | None) -> Label:
    """Najgorsza z etykiet. Brak etykiety nic nie wnosi, a bez żadnej wartość jest zaufana."""
    return max((x for x in labels if x is not None), key=ORDER.index, default=TRUSTED)


@dataclass(frozen=True)
class Source:
    """Skąd przyszła obca wartość: rodzaj (``web_form``, ``event``, ``web``, ``service``…) i nazwa dla człowieka."""

    kind: str
    name: str = ""

    def to_dict(self) -> dict[str, str]:
        return {"kind": self.kind, "name": self.name}


@dataclass(frozen=True)
class Mark:
    """Etykieta z listą obcych źródeł. ``confirmed``: obcą wartość widział i zatwierdził człowiek w kroku procesu.
    To informacja do raportu, etykieta zostaje obca."""

    label: Label = TRUSTED
    sources: tuple[Source, ...] = ()
    confirmed: bool = False

    @property
    def foreign(self) -> bool:
        return self.label == FOREIGN

    def unconfirmed(self) -> Mark:
        return replace(self, confirmed=False)

    def seen_by_human(self) -> Mark:
        return replace(self, confirmed=self.foreign)

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {"label": self.label}
        if self.sources:
            out["sources"] = sources_to_json(self.sources)
        if self.confirmed:
            out["confirmed"] = True
        return out

    @classmethod
    def from_dict(cls, raw: Any) -> Mark | None:
        """Etykieta z zapisanego stanu. Niepoprawny zapis daje ``None``, nigdy wyjątek."""
        if not isinstance(raw, Mapping) or (label := clean_label(raw.get("label"))) is None:
            return None
        return cls(label, sources_from_json(raw.get("sources")), raw.get("confirmed") is True)


CLEAN = Mark()
OWN_DATA = Mark(INTERNAL)


def foreign(kind: str, name: str = "") -> Mark:
    return Mark(FOREIGN, (Source(kind, " ".join(str(name).split())[:MAX_NAME]),))


def join(*marks: Mark | None) -> Mark:
    """Etykieta wartości złożonej: wygrywa najgorsza, źródła się sumują. Zatwierdzona jest tylko wtedy, gdy człowiek
    zatwierdził każdą obcą część."""
    given = [m for m in marks if m is not None]
    label = worst(*(m.label for m in given))
    sources = tuple(dict.fromkeys(x for m in given for x in m.sources))[:MAX_SOURCES]
    return Mark(label, sources, label == FOREIGN and all(m.confirmed for m in given if m.foreign))


def sources_to_json(sources: Iterable[Source]) -> list[dict[str, str]]:
    return [x.to_dict() for x in sources]


def sources_from_json(raw: Any) -> tuple[Source, ...]:
    items = raw if isinstance(raw, list) else []
    found = (
        Source(str(x["kind"])[:20], str(x.get("name") or "")[:MAX_NAME])
        for x in items
        if isinstance(x, Mapping) and x.get("kind")
    )
    return tuple(dict.fromkeys(found))[:MAX_SOURCES]
