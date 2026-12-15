# SPDX-License-Identifier: LicenseRef-ABPM
"""Specyfikacja obiektu: pola z typami z formularzy (``forms``). Klucz pola powstaje z etykiety i jest stały."""

from __future__ import annotations

from typing import Any, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from modules import forms

MAX_FIELDS = 50
MAX_OBJECTS = 200
MAX_RECORDS = 100_000
#: rodzaje pól obiektu: typy danych z formularzy bez pól wyłącznie do wyświetlania i tabeli
ObjectFieldType = Literal[
    "text", "textarea", "number", "date", "boolean", "choice", "multi", "reference", "file"
]
#: zmiana typu pola dozwolona tylko na zgodny (ADR-002 pkt 7)
COMPATIBLE: dict[str, frozenset[str]] = {
    "text": frozenset({"textarea"}),
    "textarea": frozenset({"text"}),
    "number": frozenset({"text", "textarea"}),
    "date": frozenset({"text", "textarea"}),
    "boolean": frozenset({"text"}),
    "choice": frozenset({"text", "textarea"}),
    "multi": frozenset(),
    "reference": frozenset(),
    "file": frozenset(),
}


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class ObjectField(_Strict):
    #: puste = zostanie nadany z etykiety (stały po zapisie)
    key: str = Field(default="", pattern=r"^([a-z][a-z0-9_]{0,39})?$")
    label: str = Field(min_length=1, max_length=120)
    type: ObjectFieldType = "text"
    required: bool = False
    unique: bool = False
    filterable: bool = False
    #: opcje wyboru: ``key`` to zapisywana wartość (z etykiety, stały), ``label`` tylko do wyświetlania
    options: list[forms.FormOption] = Field(default_factory=list, max_length=forms.MAX_OPTIONS)
    #: ``reference``: id obiektu, do którego rekordów pole się odwołuje (wartość = id rekordu)
    ref_object: str = Field(default="", max_length=36)
    #: sekcja, w której pole jest pokazywane (nagłówek grupy w widoku obiektu i formularzu rekordu); puste = bez sekcji
    section: str = Field(default="", max_length=80)
    #: pole usunięte z definicji: ukryte, a dane w rekordach zostają (ADR-002 pkt 7)
    hidden: bool = False
    #: wartość szyfrowana w bazie (klucz jak dla poświadczeń), poza indeksem i wektorami, agent widzi maskę
    confidential: bool = Field(
        default=False,
        description=(
            "Poufne: wartość szyfrowana w bazie, odszyfrowana tylko przy odczycie przez uprawnionych. Pole poufne nie "
            "może być unikalne ani filtrowalne (indeks trzymałby jawny tekst), nie trafia do wyszukiwania "
            "wektorowego, a agent dostaje [POUFNE] zamiast wartości."
        ),
    )

    @field_validator("options", mode="before")
    @classmethod
    def _legacy_options(cls, raw: Any) -> Any:
        """Stary zapis ``["A", "B"]`` → ``[{key: "A", label: "A"}, ...]`` (klucz = etykieta, zapisane wartości zostają)."""
        if not isinstance(raw, list):
            return raw
        return [{"key": o, "label": o} if isinstance(o, str) else o for o in raw]

    @model_validator(mode="after")
    def _check(self) -> Self:
        if self.type in forms.OPTION_TYPES:
            self._normalize_options()
        elif self.options:
            raise ValueError("Opcje mają tylko pola wyboru.")
        if self.type == "reference":
            if not self.ref_object:
                raise ValueError("Wskaż obiekt, do którego odwołuje się pole.")
        elif self.ref_object:
            self.ref_object = ""
        if self.unique and self.type in ("multi", "boolean", "textarea", "reference", "file"):
            raise ValueError("Unikalne może być pole tekstowe, liczbowe, daty albo wyboru.")
        if self.type == "file":
            self.filterable = False  # po pliku się nie filtruje
        if self.confidential:
            if self.unique:
                raise ValueError(
                    "Pole poufne nie może być unikalne: indeks trzymałby jawną wartość."
                )
            if self.type in ("reference", "file"):
                raise ValueError(
                    "Poufne może być pole z wartością (tekst, liczba, data, wybór), nie odwołanie ani plik."
                )
            self.filterable = False  # indeks filtrów trzymałby jawny tekst
        return self

    def _normalize_options(self) -> None:
        """Puste opcje odpadają, klucz powstaje z etykiety (unikalny w polu), powtórzenie to błąd."""
        kept = [o for o in self.options if o.label.strip() or o.key.strip()]
        if not kept:
            raise ValueError("Pole wyboru potrzebuje co najmniej jednej opcji.")
        explicit = [o.key for o in kept if o.key]
        if len(set(explicit)) != len(explicit):
            raise ValueError("Opcje nie mogą się powtarzać.")
        used = set(explicit)
        for o in kept:
            o.label = o.label.strip() or o.key
            if not o.key:
                base = forms.slugify(o.label, "opcja")
                key, n = base, 2
                while key in used:
                    key, n = f"{base}_{n}", n + 1
                o.key = key
                used.add(key)
        if len({o.label for o in kept}) != len(kept):
            raise ValueError("Opcje nie mogą się powtarzać.")
        self.options = kept


MAX_SECTIONS = 30
MAX_SECTION_IMAGES = 5


class SectionImage(_Strict):
    """Grafika w sekcji układu: zdjęcie z biblioteki nad polami sekcji, bez wartości w rekordach."""

    image_id: str = Field(min_length=1, max_length=36)
    #: kadr w ułamkach oryginału (``None`` = całe zdjęcie) i szerokość w px (0 = pełna szerokość)
    crop: forms.ImageCrop | None = None
    width: int = Field(default=0, ge=0, le=4000)
    #: opis alternatywny
    alt: str = Field(default="", max_length=160)


class ObjectSection(_Strict):
    """Sekcja układu obiektu: nagłówek i liczba kolumn. Pola trafiają do niej przez ``ObjectField.section``."""

    title: str = Field(default="", max_length=80)
    columns: int = Field(default=1, ge=1, le=4)
    #: ułożenie elementów w komórkach: poziomo i pionowo
    halign: Literal["left", "center", "right"] = "left"
    valign: Literal["top", "middle", "bottom"] = "top"
    #: grafiki sekcji (nad polami, w podanej kolejności)
    images: list[SectionImage] = Field(default_factory=list, max_length=MAX_SECTION_IMAGES)


class ObjectSpec(_Strict):
    #: ApiName obiektu: puste = z nazwy (przy tworzeniu) albo bez zmiany (przy zapisie); dawny klucz trafia do historii
    key: str = Field(default="", pattern=r"^([a-z][a-z0-9_]{0,39})?$")
    name: str = Field(min_length=2, max_length=120)
    description: str = Field(default="", max_length=2000)
    fields: list[ObjectField] = Field(default_factory=list, max_length=MAX_FIELDS)
    #: układ: sekcje w kolejności z liczbą kolumn (także puste). Brak = sekcje z pól, po dwie kolumny
    sections: list[ObjectSection] | None = Field(
        default=None,
        max_length=MAX_SECTIONS,
        description=(
            "Układ formularza rekordu: sekcje w kolejności, każda z liczbą kolumn 1 do 4. Pole trafia do sekcji "
            "przez fields[].section równe title, kolejność pól w sekcji to kolejność w fields. Sekcja może mieć images (do 5): "
            "{image_id z biblioteki zdjęć, crop {x, y, w, h} w ułamkach oryginału, width w px, alt}, pokazywane nad polami. "
            "Pominięte = bez zmiany."
        ),
    )

    @model_validator(mode="after")
    def _keys(self) -> Self:
        """Nadaje klucze z etykiet i pilnuje unikalności kluczy w obiekcie."""
        used: set[str] = {f.key for f in self.fields if f.key}
        seen: set[str] = set()
        for f in self.fields:
            if not f.key:
                base = forms.slugify(f.label)
                key, n = base, 2
                while key in used:
                    key, n = f"{base[:36]}_{n}", n + 1
                f.key = key
                used.add(key)
            elif f.key in seen:
                raise ValueError(f"Klucz pola „{f.key}” się powtarza.")
            seen.add(f.key)
        return self
