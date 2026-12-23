# SPDX-License-Identifier: LicenseRef-ABPM
"""Formularz zadania manualnego: sekcje z polami. Użytkownik wpisuje tylko etykiety — klucz pola
(nazwa techniczna) powstaje z etykiety i nie zmienia się przy późniejszej zmianie etykiety."""

from __future__ import annotations

import re
from datetime import date, datetime, time
from typing import Any, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.core import safe_regex
from app.core.filter_expr import FilterGroup

FieldType = Literal[
    "text",
    "textarea",
    "number",
    "date",
    "boolean",
    "choice",
    "multi",
    "spacer",
    "info",
    #: grafika ze zdjęciem z biblioteki (``image_id``), z kadrem i szerokością
    "image",
    "table",
    "status",
    "amount",
    "data",
    "json",
    "object",
    #: parametr wejściowy procesu: jeden rekord obiektu ``object_id``, wartość to id rekordu
    "record",
    #: parametr wejściowy procesu: plik dołączany przy starcie, wartość to opis pliku z magazynu (A25)
    "file",
    #: parametr wejściowy procesu: osoba (wartość to id użytkownika) albo grupa użytkowników (id grupy)
    "user",
    "group",
]
#: pola z wyborem osoby albo grupy (okno z szukaniem i stronami), wartość to identyfikator
PRINCIPAL_TYPES = ("user", "group")
OPTION_TYPES = ("choice", "multi")
#: pola wyniku tylko do odczytu: status (wartość na etykietę i kolor), kwota (liczba z walutą w ``unit``),
#: dane (pary klucz i wartość z obiektu), JSON (zwijany, do skopiowania)
RESULT_TYPES = ("status", "amount", "data", "json")
#: pola bez własnej wartości w wynikach: pusta linia, tekst (Markdown w ``value``) i obiekt (rekordy obiektu
#: do sprawdzenia i poprawy w zadaniu manualnym, obsługuje je silnik)
DISPLAY_TYPES = ("spacer", "info", "object", "image")
#: skąd pochodzi wartość pola formularza podglądu: wpisuje człowiek / wynik wcześniejszego kroku / stała
Source = Literal["manual", "step", "const", "system", "input"]
#: którą część wyniku kroku bierze pole: podsumowanie (cały tekst), link (pierwszy adres), plik (pierwszy artefakt);
#: przy ``source = system`` — dane przebiegu: komunikat i krok błędu, nazwa procesu, link do przebiegu, czas startu
Part = Literal[
    "summary",
    "link",
    "file",
    "error_message",
    "error_step",
    "process_name",
    "run_link",
    "started_at",
    "table",
    "field",
    "data",
    "tool_response",
]
MAX_TABLE_COLUMNS = 20
MAX_TABLE_ROWS = 500
MAX_FIELDS = 100
MAX_SECTIONS = 20
MAX_OPTIONS = 200
#: format pola „data”: sama data, data z godziną albo sama godzina (wartość jako tekst ISO bez sekund)
DateFormat = Literal["date", "datetime", "time"]
DATE_PATTERNS: dict[str, str] = {
    "date": r"^\d{4}-\d{2}-\d{2}$",
    "datetime": r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$",
    "time": r"^\d{2}:\d{2}$",
}


def parse_date_value(fmt: str, text: str) -> date | datetime | time | None:
    """Tekst w formacie pola → obiekt do porównań; zły format = ``None``."""
    if not re.match(DATE_PATTERNS[fmt], text):
        return None
    try:
        if fmt == "date":
            return date.fromisoformat(text)
        if fmt == "datetime":
            return datetime.fromisoformat(text)
        return time.fromisoformat(text)
    except ValueError:
        return None


_POLISH = str.maketrans("ąćęłńóśźż", "acelnoszz")


def slugify(label: str, fallback: str = "pole") -> str:
    """Klucz z etykiety: małe litery bez ogonków, ``_`` zamiast spacji, zaczyna się od litery."""
    s = re.sub(r"[^a-z0-9]+", "_", label.lower().translate(_POLISH)).strip("_")[:40]
    if not s or not s[0].isalpha():
        s = f"{fallback}_{s}".strip("_")
    return s


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class TableColumn(_Strict):
    #: puste = zostanie nadany z etykiety; wielkość liter dowolna, bo kolumny mogą nazywać się jak pola danych (``cardAction``)
    key: str = Field(default="", pattern=r"^([A-Za-z][A-Za-z0-9_]{0,63})?$")
    label: str = Field(min_length=1, max_length=80)
    #: wygląd kolumny: wyrównanie, sposób pokazania wartości i szerokość względem pozostałych
    align: Literal["left", "center", "right"] = "left"
    format: Literal["text", "number", "date", "link", "badge"] = "text"
    width: Literal["narrow", "auto", "wide"] = "auto"


class ImageCrop(_Strict):
    """Kadr zdjęcia jako ułamki oryginału (0 do 1): lewy górny róg oraz szerokość i wysokość."""

    x: float = Field(default=0, ge=0, le=1)
    y: float = Field(default=0, ge=0, le=1)
    w: float = Field(default=1, gt=0, le=1)
    h: float = Field(default=1, gt=0, le=1)

    @model_validator(mode="after")
    def _inside(self) -> Self:
        if self.x + self.w > 1.0001 or self.y + self.h > 1.0001:
            raise ValueError("Kadr wychodzi poza zdjęcie")
        return self


class FormOption(_Strict):
    """Opcja wyboru: ``key`` to wartość w wyniku (stabilna), ``label`` tylko do wyświetlania."""

    #: puste = zostanie nadany z etykiety (``FormField`` pilnuje unikalności w polu)
    key: str = Field(default="", max_length=80)
    label: str = Field(default="", max_length=160)
    #: pole „status”: kolor etykiety (puste = neutralny)
    tone: Literal["", "success", "danger", "warning", "info"] = ""


class FormField(_Strict):
    #: puste = zostanie nadany z etykiety (``Form`` pilnuje unikalności w całym formularzu)
    key: str = Field(default="", pattern=r"^([a-z][a-z0-9_]{0,63})?$")
    label: str = Field(
        default="", max_length=160
    )  # pusta tylko dla "spacer" i "image" (opis alternatywny)
    type: FieldType = "text"
    required: bool = True
    help: str = Field(default="", max_length=500)
    options: list[FormOption] = Field(default_factory=list, max_length=MAX_OPTIONS)
    #: tylko blok podglądu/akceptacji: wiązanie z danymi z procesu (UI buduje je z list, bez wpisywania ścieżek)
    source: Source = "manual"
    step: str = Field(default="", max_length=40)
    part: Part = "summary"
    #: AI wybiera najlepsze źródło / wylicza wartość (``prompt`` = jak ją wyznaczyć)
    ai: bool = False
    #: ``pick`` = AI wybiera źródło z procesu, ``generate`` = AI tworzy dane według opisu (stałe dane i tabele)
    ai_mode: Literal["pick", "generate"] = "pick"
    prompt: str = Field(default="", max_length=1000)
    #: stała wartość (``source = const``)
    value: str = Field(default="", max_length=5000)
    #: tabela: kolumny i tryb wyboru wierszy (żaden / jeden / wiele); wiersze pochodzą z kroku (``part = table``)
    columns: list[TableColumn] = Field(default_factory=list, max_length=MAX_TABLE_COLUMNS)
    select: Literal["none", "one", "many"] = "one"
    #: wygląd tabeli: nagłówek kolumn, naprzemienne tło wierszy, zagęszczone wiersze
    show_header: bool = True
    striped: bool = True
    compact: bool = False
    #: tabela ze stałą zawartością (``source = const``): wiersze wpisane w kreatorze, klucze = klucze kolumn
    rows: list[dict[str, str]] = Field(default_factory=list, max_length=MAX_TABLE_ROWS)
    #: ``part = field``: klucz pola z wcześniejszego zadania manualnego/podglądu (``step``)
    field: str = Field(default="", max_length=64)
    #: ``part = data`` albo ``tool_response`` oraz ``source = input``: ścieżka w danych, np. ``Credit_Req_Header_F5503201.0.NameAlpha``
    path: str = Field(default="", max_length=200)
    #: ``part = tool_response``: operacja narzędzia, której odpowiedź czytamy
    operation: str = Field(default="", max_length=64)
    #: czy człowiek może zmienić wypełnioną wartość
    editable: bool = True
    #: pole „record” (parametr wejściowy procesu): tylko ``object_id``, wartość = id rekordu tego obiektu
    #: pole „obiekt”: typ obiektu, skąd rekordy dla instancji (krok „Odczytaj z obiektu” w ``records_from``
    #: albo warunki ``filters`` z wartościami ze źródeł) i czy poprawki zapisują się w obiekcie
    object_id: str = Field(default="", max_length=36)
    records_from: str = Field(default="", max_length=40)
    filters: FilterGroup = Field(default_factory=FilterGroup)
    save: bool = True
    #: liczba: dopuszczalny zakres, krok i jednostka (tylko wyświetlana)
    min: float | None = None
    max: float | None = None
    step_by: float | None = Field(default=None, gt=0)
    unit: str = Field(default="", max_length=20)
    #: data: format i dopuszczalny zakres (w formacie pola)
    date_format: DateFormat = "date"
    min_date: str = Field(default="", max_length=20)
    max_date: str = Field(default="", max_length=20)
    #: tekst i tekst wielolinijkowy: największa długość i opcjonalny wzorzec (wyrażenie regularne)
    max_length: int | None = Field(default=None, ge=1, le=20_000)
    pattern: str = Field(default="", max_length=200)
    #: pole „grafika”: zdjęcie z biblioteki, kadr (``None`` = całe) i szerokość w px (0 = pełna szerokość)
    image_id: str = Field(default="", max_length=36)
    crop: ImageCrop | None = None
    width: int = Field(default=0, ge=0, le=4000)

    @field_validator("options", mode="before")
    @classmethod
    def _legacy_options(cls, raw: Any) -> Any:
        """Stary zapis ``["A", "B"]`` → ``[{key: "A", label: "A"}, ...]`` (klucz = etykieta, wartości zostają)."""
        if not isinstance(raw, list):
            return raw
        return [{"key": o, "label": o} if isinstance(o, str) else o for o in raw]

    @model_validator(mode="after")
    def _options(self) -> Self:
        if self.type in DISPLAY_TYPES:
            self.required, self.options, self.source = False, [], "manual"
            if self.type == "info":
                # treść statyczna (``value``) albo wygenerowana przez AI według wymagania w ``prompt``
                self.value = "" if self.ai else self.value.strip()
            elif self.type == "image":
                self.value, self.ai, self.prompt = "", False, ""
            else:
                self.value, self.ai, self.prompt = "", False, ""
        elif not self.label:
            raise ValueError("Etykieta pola nie może być pusta")
        if self.type != "image":
            self.image_id, self.crop, self.width = "", None, 0
        if self.type != "object":
            if self.type != "record":
                self.object_id = ""
            self.records_from, self.filters, self.save = "", FilterGroup(), True
        elif self.records_from:
            self.filters = FilterGroup()
        if self.type == "table":
            used: set[str] = set()
            for col in self.columns:
                base = col.key or slugify(col.label, "kolumna")
                key, n = base, 2
                while key in used:
                    key, n = f"{base}_{n}", n + 1
                col.key = key
                used.add(key)
            if not self.columns and self.source != "step":
                raise ValueError("Dodaj co najmniej jedną kolumnę tabeli")
            keys = {c.key for c in self.columns}
            # stałe wiersze mają sens tylko dla tabeli o stałej zawartości; obce klucze odpadają
            self.rows = (
                [
                    {k: str(v) for k, v in row.items() if k in keys}
                    for row in self.rows
                    if isinstance(row, dict)
                ]
                if self.source == "const"
                else []
            )
        else:
            self.columns = []
            self.rows = []
        if self.type in OPTION_TYPES:
            self._normalize_options()
        elif self.type == "status":
            if self.options:
                self._normalize_options()
        else:
            self.options = []
        if self.type in RESULT_TYPES and self.type != "amount":
            self.editable = False
        if self.part in ("data", "tool_response", "field") or self.source == "input":
            self.path = self.path.strip()
        else:
            self.path = ""
        if self.part != "tool_response":
            self.operation = ""
        self._normalize_ranges()
        return self

    def _normalize_options(self) -> None:
        """Puste opcje odpadają, klucz powstaje z etykiety (unikalny w polu), powtórzenie to błąd."""
        kept = [o for o in self.options if o.label.strip() or o.key.strip()]
        if not kept:
            raise ValueError("Dodaj co najmniej jedną opcję wyboru")
        explicit = [o.key for o in kept if o.key]
        if len(set(explicit)) != len(explicit):
            raise ValueError("Opcje wyboru nie mogą się powtarzać")
        used = set(explicit)
        for o in kept:
            o.label = o.label.strip() or o.key
            if not o.key:
                base = slugify(o.label, "opcja")
                key, n = base, 2
                while key in used:
                    key, n = f"{base}_{n}", n + 1
                o.key = key
                used.add(key)
        if len({o.label for o in kept}) != len(kept):
            raise ValueError("Opcje wyboru nie mogą się powtarzać")
        self.options = kept
        if self.source == "const" and self.value and self.type in OPTION_TYPES:
            picked = (
                [v for v in self.value.split(",") if v] if self.type == "multi" else [self.value]
            )
            known = {o.key for o in kept}
            if any(v not in known for v in picked):
                raise ValueError("Wartość stała musi być jedną z opcji")

    def _normalize_ranges(self) -> None:
        if self.type in ("number", "amount"):
            if self.min is not None and self.max is not None and self.min > self.max:
                raise ValueError("Najmniejsza wartość nie może przekraczać największej")
        else:
            self.min = self.max = self.step_by = None
            self.unit = ""
        if self.type == "date":
            for name in ("min_date", "max_date"):
                text = getattr(self, name)
                if text and parse_date_value(self.date_format, text) is None:
                    raise ValueError(f"Zakres dat musi mieć format pola ({self.date_format})")
            if self.min_date and self.max_date and self.min_date > self.max_date:
                raise ValueError("Najwcześniejsza data nie może być późniejsza niż najpóźniejsza")
        else:
            self.date_format, self.min_date, self.max_date = "date", "", ""
        if self.type in ("text", "textarea"):
            if self.pattern and (issue := safe_regex.problem(self.pattern)):
                raise ValueError(issue)
        else:
            self.max_length, self.pattern = None, ""

    def option_key(self, raw: Any) -> str | None:
        """Klucz opcji dla wartości podanej jako klucz albo etykieta (np. przez AI); nieznana = ``None``."""
        if not isinstance(raw, str):
            return None
        for o in self.options:
            if o.key == raw:
                return o.key
        for o in self.options:
            if o.label == raw:
                return o.key
        return None

    def option_label(self, key: Any) -> str:
        return next((o.label for o in self.options if o.key == key), str(key))

    @property
    def is_input(self) -> bool:
        return self.type not in DISPLAY_TYPES


class FormSection(_Strict):
    title: str = Field(default="", max_length=160)
    #: układ sekcji: jedna albo dwie kolumny (pola zachowują kolejność)
    columns: Literal[1, 2, 3, 4] = 1
    #: ułożenie elementów w komórkach sekcji: poziomo (lewo, środek, prawo) i pionowo (góra, środek, dół)
    halign: Literal["left", "center", "right"] = "left"
    valign: Literal["top", "middle", "bottom"] = "top"
    fields: list[FormField] = Field(default_factory=list, max_length=MAX_FIELDS)


class Form(_Strict):
    #: tryb tylko do odczytu: pola pokazane jako tekst, człowiek tylko akceptuje albo odrzuca
    read_only: bool = False
    sections: list[FormSection] = Field(default_factory=list, max_length=MAX_SECTIONS)

    @model_validator(mode="after")
    def _keys(self) -> Self:
        fields = self.all_fields()
        if len(fields) > MAX_FIELDS:
            raise ValueError(f"Formularz ma najwyżej {MAX_FIELDS} pól")
        used = {f.key for f in fields if f.key}
        explicit = [f.key for f in fields if f.key]
        if len(explicit) != len(set(explicit)):
            raise ValueError("Klucz pola występuje dwa razy")
        if self.read_only:
            for f in (
                fields
            ):  # tylko do odczytu: człowiek niczego nie zmienia, więc „do zmiany” nie ma sensu
                f.editable = False
        for f in fields:
            if f.key:
                continue
            base = slugify(f.label, {"spacer": "linia", "image": "grafika"}.get(f.type, "pole"))
            key, n = base, 2
            while key in used:
                key, n = f"{base}_{n}", n + 1
            f.key = key
            used.add(key)
        return self

    def all_fields(self) -> list[FormField]:
        return [f for s in self.sections for f in s.fields]

    def input_fields(self) -> list[FormField]:
        """Pola z wartością (bez pustych linii i tekstów informacyjnych)."""
        return [f for f in self.all_fields() if f.is_input]

    @property
    def empty(self) -> bool:
        return not self.input_fields()
