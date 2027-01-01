# SPDX-License-Identifier: LicenseRef-ABPM
"""Specyfikacja obiektu: pola z typami z formularzy (``forms``). Klucz pola powstaje z etykiety i jest stały."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from typing import Any, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.core import filter_expr
from app.core.filter_expr import FilterGroup
from modules import forms
from modules.objects import formula as formulas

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


MAX_EDGES = 500
MAX_RULES = 30


class Edge(_Strict):
    """Dozwolona zmiana wartości: z ``source`` na ``target`` (klucze opcji)."""

    source: str = Field(max_length=200)
    target: str = Field(max_length=200)


class Point(_Strict):
    x: float = Field(ge=-100_000, le=100_000)
    y: float = Field(ge=-100_000, le=100_000)


class Transitions(_Strict):
    """Przejścia wartości pola wyboru. Zmiana wartości w rekordzie tylko po strzałce."""

    edges: list[Edge] = Field(default_factory=list, max_length=MAX_EDGES)
    #: wartości, z którymi można zacząć (pusty rekord). Brak = dowolna
    start: list[str] = Field(default_factory=list, max_length=forms.MAX_OPTIONS)
    #: położenie wartości na diagramie (tylko wygląd)
    positions: dict[str, Point] = Field(default_factory=dict, max_length=forms.MAX_OPTIONS)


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
    #: pole daty: sama data, data z godziną (rezerwacje, terminy) albo sama godzina. Domyślnego nie zapisujemy
    date_format: forms.DateFormat = Field(default="date", exclude_if=lambda v: v == "date")
    #: wartość szyfrowana w bazie (klucz jak dla poświadczeń), poza indeksem i wektorami, agent widzi maskę
    confidential: bool = Field(
        default=False,
        description=(
            "Poufne: wartość szyfrowana w bazie, odszyfrowana tylko przy odczycie przez uprawnionych. Pole poufne nie "
            "może być unikalne ani filtrowalne (indeks trzymałby jawny tekst), nie trafia do wyszukiwania "
            "wektorowego, a agent dostaje [POUFNE] zamiast wartości."
        ),
    )

    column: str = Field(
        default="",
        max_length=200,
        exclude_if=lambda v: not v,
        description="Tylko obiekt zewnętrzny: kolumna źródła z wartością pola (puste = jak key).",
    )
    transitions: Transitions | None = Field(
        default=None,
        exclude_if=lambda v: v is None,
        description=(
            "Tylko pole choice. Przejścia wartości: {edges: [{source, target}], start: [wartości początkowe, puste = "
            "dowolna]}. Wartości to klucze albo etykiety opcji. Serwer odrzuca zmianę wartości bez strzałki."
        ),
    )
    controlled_by: str = Field(
        default="",
        max_length=40,
        exclude_if=lambda v: not v,
        description=(
            "Pole choice albo multi: klucz pola choice, które steruje dostępnymi wartościami (lista zależna). "
            "Działa razem z dependency, także łańcuchowo (A steruje B, B steruje C)."
        ),
    )
    dependency: dict[str, list[str]] = Field(
        default_factory=dict,
        max_length=forms.MAX_OPTIONS,
        exclude_if=lambda v: not v,
        description=(
            "Lista zależna: {wartość pola sterującego: [dozwolone wartości tego pola]}. Wartość sterująca bez wpisu "
            "nie daje żadnej opcji."
        ),
    )
    record_type: bool = Field(
        default=False,
        exclude_if=lambda v: not v,
        description=(
            "Systemowe pole „Typ obiektu” (najwyżej jedno, type choice): options to typy rekordów. "
            "type_values zawęża wartości pozostałych list dla typu."
        ),
    )
    default_type: str = Field(
        default="",
        exclude_if=lambda v: not v,
        description=(
            "Tylko wymagane pole record_type: typ nowego rekordu, gdy nikt go nie poda. Puste albo nieznane "
            "zamienia się na pierwszy typ."
        ),
    )
    type_values: dict[str, dict[str, list[str]]] = Field(
        default_factory=dict,
        max_length=forms.MAX_OPTIONS,
        exclude_if=lambda v: not v,
        description=(
            "Tylko pole record_type: {typ: {klucz pola choice/multi: [dozwolone wartości]}}. Pole bez wpisu dla typu "
            "ma wszystkie wartości."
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
        if self.type != "date":
            self.date_format = "date"
        if self.type in forms.OPTION_TYPES:
            self._normalize_options()
        elif self.options:
            raise ValueError("Opcje mają tylko pola wyboru.")
        if self.type != "choice":
            self.transitions = None
            self.record_type, self.type_values = False, {}
        if self.type not in forms.OPTION_TYPES or self.record_type:
            self.controlled_by = ""
        if not self.controlled_by:
            self.dependency = {}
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


MAX_LAYOUTS = 20
#: klucz układu rekordu (pusty = z nazwy, stały po zapisie, bo wskazują go komponenty stron)
LAYOUT_KEY = r"^([a-z][a-z0-9_]{0,39})?$"


class LayoutSection(_Strict):
    """Sekcja nazwanego układu rekordu: nagłówek, liczba kolumn i pola w kolejności."""

    title: str = Field(default="", max_length=80)
    columns: int = Field(default=2, ge=1, le=4)
    fields: list[str] = Field(default_factory=list, max_length=MAX_FIELDS)
    halign: Literal["left", "center", "right"] = "left"
    valign: Literal["top", "middle", "bottom"] = "top"
    images: list[SectionImage] = Field(default_factory=list, max_length=MAX_SECTION_IMAGES)


class RecordLayout(_Strict):
    """Nazwany układ widoku rekordu: wybrane pola w sekcjach. Pojawia się, gdy rekord spełnia ``when`` (kolejność
    układów to pierwszeństwo), a bez pasującego warunku obowiązuje domyślny (zamiast układu z pól)."""

    key: str = Field(default="", pattern=LAYOUT_KEY)
    name: str = Field(min_length=1, max_length=80)
    default: bool = False
    sections: list[LayoutSection] = Field(min_length=1, max_length=MAX_SECTIONS)
    #: warunek pokazania układu na polach rekordu, pusty = układ nie włącza się sam
    when: FilterGroup = Field(default_factory=FilterGroup)


MAX_FREE_VALUES = 20


RuleOp = Literal["eq", "ne", "gt", "gte", "lt", "lte", "contains", "empty", "filled"]


class RuleCondition(_Strict):
    field: str = Field(min_length=1, max_length=40)
    op: RuleOp = "eq"
    value: Any = None


class RuleGroup(_Strict):
    """Warunki jak w filtrze rekordów, dodatkowo ``empty`` i ``filled`` (bez wartości)."""

    op: Literal["and", "or"] = "and"
    items: list[RuleCondition | RuleGroup] = Field(default_factory=list, max_length=50)


def rule_conditions(group: RuleGroup, depth: int = 1) -> Iterator[RuleCondition]:
    if depth > 4:
        raise ValueError("Warunek może mieć najwyżej 4 poziomy grup.")
    for item in group.items:
        if isinstance(item, RuleGroup):
            yield from rule_conditions(item, depth + 1)
        else:
            yield item


class ValidationRule(_Strict):
    """Reguła walidacji: gdy warunek błędu (``when`` albo ``formula``) jest spełniony, rekord się nie zapisuje
    i pokazuje ``message``."""

    key: str = Field(default="", pattern=LAYOUT_KEY)
    name: str = Field(min_length=1, max_length=80)
    formula: str = Field(default="", max_length=formulas.MAX_CHARS)
    when: RuleGroup | None = Field(default=None, exclude_if=lambda v: v is None)
    #: komunikat w języku podstawowym, inne języki: tłumaczenia ``object:<id>:rule:<key>``
    message: str = Field(min_length=1, max_length=500)
    #: pole, przy którym pokazać błąd (puste = nad formularzem)
    field: str = Field(default="", max_length=40)
    active: bool = True

    @model_validator(mode="before")
    @classmethod
    def _without_problem(cls, raw: Any) -> Any:
        """Odczyt dopisuje ``problem``, więc odesłana definicja nie może się na nim wywrócić."""
        if isinstance(raw, dict):
            return {k: v for k, v in raw.items() if k != "problem"}
        return raw

    @field_validator("formula")
    @classmethod
    def _syntax(cls, value: str) -> str:
        if value.strip():
            formulas.parse(value)
        return value

    @model_validator(mode="after")
    def _one_condition(self) -> Self:
        if self.formula.strip():
            self.when = None
        elif self.when is None or not list(rule_conditions(self.when)):
            raise ValueError(f"Reguła „{self.name}” nie ma warunku.")
        return self


def rule_problem(rule: ValidationRule, keys: set[str]) -> str | None:
    """Dlaczego reguła nie pasuje do pól (``None`` = pasuje)."""
    names = (
        {c.field for c in rule_conditions(rule.when)}
        if rule.when
        else formulas.parse(rule.formula).names
    )
    unknown = sorted(names - keys)
    if unknown:
        return f"Reguła „{rule.name}”: nie ma pola „{unknown[0]}”."
    if rule.field and rule.field not in keys:
        return f"Reguła „{rule.name}”: nie ma pola „{rule.field}”."
    return None


class Booking(_Strict):
    """Rezerwacje: dwa rekordy tego samego zasobu nie mogą zajmować tego samego czasu. Pilnuje tego serwer przy
    każdym zapisie (formularz, strona, proces, agent, API). Pusty ``start_field`` = wyłączone."""

    start_field: str = Field(default="", max_length=40)
    #: pusty = liczy się sam początek (ten sam termin to konflikt)
    end_field: str = Field(default="", max_length=40)
    #: czego dotyczy rezerwacja (lekarz, salka). Pusty = jeden zasób na cały obiekt
    resource_field: str = Field(default="", max_length=40)
    #: rekordy z takimi wartościami tego pola nie zajmują terminu (np. status „odwołana”)
    free_field: str = Field(default="", max_length=40)
    free_values: list[str] = Field(default_factory=list, max_length=MAX_FREE_VALUES)


def booking_problem(rule: Booking, fields: list[dict[str, Any]]) -> str | None:
    """Dlaczego reguła nie pasuje do pól (``None`` = pasuje)."""
    by_key = {f["key"]: f for f in fields if not f.get("hidden")}
    used = [rule.start_field, rule.end_field, rule.resource_field, rule.free_field]
    for key in filter(None, used):
        field = by_key.get(key)
        if field is None:
            return f"Rezerwacje: nie ma pola „{key}”."
        if field.get("confidential") or field.get("type") in ("file", "multi", "textarea"):
            return f"Rezerwacje: pole „{field['label']}” nie może być użyte."
    start = by_key[rule.start_field]
    end = by_key.get(rule.end_field)
    if start["type"] != "date" or start.get("date_format", "date") == "time":
        return "Rezerwacje: początek musi być polem daty albo daty z godziną."
    if end is not None and (
        end["type"] != "date" or end.get("date_format", "date") != start.get("date_format", "date")
    ):
        return "Rezerwacje: koniec musi być polem tego samego rodzaju co początek."
    if end is not None and rule.end_field == rule.start_field:
        return "Rezerwacje: koniec musi być innym polem niż początek."
    return None


class External(_Strict):
    """Źródło rekordów obiektu zewnętrznego: tabela albo zapytanie w usłudze z łącznikiem (np. baza danych)."""

    service_id: str = Field(min_length=1, max_length=36)
    environment: str = Field(
        default="", max_length=20, description="Środowisko usługi, puste = domyślne."
    )
    source: Literal["table", "query"] = Field(
        default="table", description="table: resource, query: zapytanie tylko do odczytu."
    )
    resource: str = Field(default="", max_length=400, description="Nazwa tabeli z listy usługi.")
    query: str = Field(default="", max_length=20_000)
    key: list[str] = Field(
        min_length=1, max_length=5, description="Kolumny, które razem wskazują jeden wiersz."
    )
    allow_create: bool = False
    allow_update: bool = False
    allow_delete: bool = False
    changed_field: str = Field(
        default="",
        max_length=64,
        description="Pole daty zmiany rekordu (typ data). Ustawione zakłada usługę wyzwalającą „Rekord zewnętrzny”, "
        "która odpytuje system i uruchamia procesy dla zmienionych rekordów. Puste: bez wyzwalacza.",
    )

    @model_validator(mode="after")
    def _source(self) -> Self:
        if self.source == "table":
            self.query = ""
            if not self.resource:
                raise ValueError("Wybierz tabelę.")
        else:
            self.resource = ""
            if not self.query:
                raise ValueError("Wpisz zapytanie.")
        if len(set(self.key)) != len(self.key) or not all(self.key):
            raise ValueError("Kolumny klucza nie mogą się powtarzać ani być puste.")
        return self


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
    #: nazwane układy widoku rekordu (wygląd, bez wersji). Brak = bez zmiany
    layouts: list[RecordLayout] | None = Field(
        default=None,
        max_length=MAX_LAYOUTS,
        description=(
            "Nazwane układy widoku rekordu: {key (puste = z nazwy, potem stały), name, default, when, sections: "
            "[{title, columns 1 do 4, fields: klucze pól w kolejności}]}. when to warunek na polach rekordu "
            "{op: and|or, items: [{field, op: eq|ne|gt|gte|lt|lte|contains, value}]} (bez pól plikowych i poufnych): "
            "pierwszy od góry układ z pasującym warunkiem zastępuje domyślny. Najwyżej jeden default: true, obowiązuje, "
            "gdy żaden warunek nie pasuje, i zastępuje układ z pól w formularzu rekordu i na stronach. Komponenty stron "
            "(record, form, timeline) mogą wskazać układ kluczem w polu layout. Pominięte = bez zmiany, [] = bez układów."
        ),
    )

    rules: list[ValidationRule] | None = Field(
        default=None,
        max_length=MAX_RULES,
        description=(
            "Reguły walidacji, działają od razu: {key (puste = z nazwy), name, formula, message (komunikat dla "
            "użytkownika), field (przy którym polu pokazać błąd, opcjonalnie), active}. formula to warunek BŁĘDU "
            'w składni Pythona na kluczach pól, np. status == "zamkniete" and blank(powod). Wartości wyboru to klucze '
            "opcji, daty to tekst RRRR-MM-DD. Funkcje: blank, len, lower, number, contains, starts_with, "
            "days(od, do), today(), now(), old(pole), changed(pole), a is_new oznacza nowy rekord. "
            "Pominięte = bez zmiany, [] = bez reguł."
        ),
    )

    booking: Booking | None = Field(
        default=None,
        description=(
            "Rezerwacje bez nakładania: {start_field (pole daty albo daty z godziną), end_field, resource_field (np. "
            "lekarz, salka), free_field i free_values (np. status odwołana)}. Serwer odrzuca zapis na zajęty termin, "
            "także przy równoczesnych zapisach. Pominięte = bez zmiany, {start_field: ''} = wyłączone."
        ),
    )

    external: External | None = Field(
        default=None,
        exclude_if=lambda v: v is None,
        description=(
            "Obiekt zewnętrzny: rekordy zostają w systemie usługi. Podaje się tylko przy tworzeniu, potem źródło "
            "zmienia osobne działanie. Pola mają wtedy column."
        ),
    )

    @model_validator(mode="after")
    def _booking(self) -> Self:
        if self.booking and self.booking.start_field and all(f.key for f in self.fields):
            problem = booking_problem(self.booking, [f.model_dump() for f in self.fields])
            if problem:
                raise ValueError(problem)
        return self

    @model_validator(mode="after")
    def _rules(self) -> Self:
        """Klucze reguł z nazw, unikalne nazwy i klucze."""
        if not self.rules:
            return self
        names = [r.name.lower() for r in self.rules]
        if len(set(names)) != len(names):
            raise ValueError("Nazwy reguł walidacji nie mogą się powtarzać.")
        used = {r.key for r in self.rules if r.key}
        if len(used) != sum(1 for r in self.rules if r.key):
            raise ValueError("Klucze reguł walidacji się powtarzają.")
        for rule in self.rules:
            if not rule.key:
                base = forms.slugify(rule.name, "regula")[:36]
                key, n = base, 2
                while key in used:
                    key, n = f"{base}_{n}", n + 1
                rule.key = key
                used.add(key)
        return self

    @model_validator(mode="after")
    def _layouts(self) -> Self:
        """Klucze układów z nazw, unikalne nazwy i klucze, jeden domyślny, pola tylko z definicji (bez powtórzeń)."""
        if not self.layouts:
            return self
        if sum(1 for x in self.layouts if x.default) > 1:
            raise ValueError("Tylko jeden układ rekordu może być domyślny.")
        names = [x.name.lower() for x in self.layouts]
        if len(set(names)) != len(names):
            raise ValueError("Nazwy układów rekordu nie mogą się powtarzać.")
        used = {x.key for x in self.layouts if x.key}
        seen: set[str] = set()
        known = {f.key for f in self.fields if f.key}
        hidden_values = {f.key for f in self.fields if f.confidential or f.type == "file"}
        for layout in self.layouts:
            layout.when = filter_expr.map_conditions(layout.when, lambda c: c if c.field else None)
            for c in filter_expr.conditions(layout.when):
                if c.field in hidden_values or (known and c.field not in known):
                    raise ValueError(
                        f"Układ „{layout.name}”: warunek nie może używać pola „{c.field}” "
                        "(nieznane, plikowe albo poufne)."
                    )
            if not layout.key:
                base = forms.slugify(layout.name, "uklad")[:36]
                key, n = base, 2
                while key in used:
                    key, n = f"{base}_{n}", n + 1
                layout.key = key
                used.add(key)
            elif layout.key in seen:
                raise ValueError(f"Klucz układu „{layout.key}” się powtarza.")
            seen.add(layout.key)
            placed: set[str] = set()
            for sec in layout.sections:
                unknown = [k for k in sec.fields if known and k not in known]
                if unknown:
                    raise ValueError(f"Układ „{layout.name}”: nieznane pole „{unknown[0]}”.")
                sec.fields = [k for k in dict.fromkeys(sec.fields) if k not in placed]
                placed.update(sec.fields)
        return self

    @model_validator(mode="after")
    def _keys(self) -> Self:
        """Nadaje klucze z etykiet i pilnuje unikalności kluczy w obiekcie."""
        # klucza typu obiektu nikt nie ustawia: zawsze ``object_type`` (z numerem, gdy zajęty)
        for f in self.fields:
            if f.record_type:
                taken = {o.key for o in self.fields if o is not f}
                f.key, n = "object_type", 2
                while f.key in taken:
                    f.key, n = f"object_type_{n}", n + 1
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

    @model_validator(mode="after")
    def _values(self) -> Self:
        """Przejścia, zależności i typy: tylko istniejące pola i opcje (etykieta opcji zamienia się na klucz),
        to, co wskazywało usunięte, znika."""
        if sum(1 for f in self.fields if f.record_type) > 1:
            raise ValueError("Obiekt może mieć tylko jedno pole typu obiektu.")
        by_key = {f.key: f for f in self.fields}
        keys_of = {
            f.key: {**{o.label: o.key for o in f.options}, **{o.key: o.key for o in f.options}}
            for f in self.fields
        }

        def known(field: str, values: list[str]) -> list[str]:
            found = keys_of.get(field, {})
            return list(dict.fromkeys(found[v] for v in values if v in found))

        for f in self.fields:
            if f.transitions is not None:
                f.transitions = _transitions(f, keys_of[f.key])
            ctrl = by_key.get(f.controlled_by)
            if f.controlled_by and (ctrl is None or ctrl.type != "choice"):
                f.controlled_by, f.dependency = "", {}
            if f.controlled_by:
                source = keys_of[f.controlled_by]
                f.dependency = {
                    source[v]: known(f.key, got) for v, got in f.dependency.items() if v in source
                }
            if f.record_type:
                f.type_values = _type_values(f, keys_of, by_key, known)
            f.default_type = _default_type(f, keys_of[f.key]) if f.record_type else ""
        for f in self.fields:
            seen = {f.key}
            current = f
            while current.controlled_by:
                if current.controlled_by in seen:
                    raise ValueError(f"Pole „{f.label}”: listy zależne tworzą pętlę.")
                seen.add(current.controlled_by)
                current = by_key[current.controlled_by]
        return self


def _transitions(field: ObjectField, keys: dict[str, str]) -> Transitions | None:
    assert field.transitions is not None
    pairs = dict.fromkeys(
        (keys[e.source], keys[e.target])
        for e in field.transitions.edges
        if e.source in keys and e.target in keys and keys[e.source] != keys[e.target]
    )
    if not pairs:
        return None
    return Transitions(
        edges=[Edge(source=a, target=b) for a, b in pairs],
        start=list(dict.fromkeys(keys[v] for v in field.transitions.start if v in keys)),
        positions={keys[v]: p for v, p in field.transitions.positions.items() if v in keys},
    )


def _default_type(field: ObjectField, keys: dict[str, str]) -> str:
    """Wymagany typ ma zawsze domyślny, przy diagramie przejść spośród wartości początkowych."""
    if not field.required:
        return ""
    allowed = (field.transitions.start if field.transitions else []) or [
        o.key for o in field.options
    ]
    given = keys.get(field.default_type, "")
    return given if given in allowed else allowed[0]


def _type_values(
    field: ObjectField,
    keys_of: dict[str, dict[str, str]],
    by_key: dict[str, ObjectField],
    known: Callable[[str, list[str]], list[str]],
) -> dict[str, dict[str, list[str]]]:
    types = keys_of[field.key]
    out: dict[str, dict[str, list[str]]] = {}
    for kind, narrowed in field.type_values.items():
        entry = {
            name: known(name, values)
            for name, values in narrowed.items()
            if name != field.key and name in by_key and by_key[name].type in forms.OPTION_TYPES
        }
        if kind in types and entry:
            out[types[kind]] = entry
    return out
