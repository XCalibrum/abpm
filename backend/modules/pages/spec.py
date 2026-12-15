# SPDX-License-Identifier: LicenseRef-ABPM
"""Specyfikacja strony: komponenty ułożone w dół, każdy związany z obiektem (A22). Klucze pól to klucze pól obiektu."""

from __future__ import annotations

from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.core.filter_expr import Condition, FilterGroup

MAX_COMPONENTS = 30
MAX_COLUMNS = 20
MAX_ROWS = 200
MAX_GROUPS = 50
IDENT = r"^[a-z][a-z0-9_]{0,39}$"

ComponentType = Literal["table", "kpi", "chart", "record", "filter", "markdown", "section", "image"]
Metric = Literal["count", "sum", "avg", "min", "max"]
ChartKind = Literal["bar", "line", "pie"]
Op = Literal["eq", "ne", "gt", "gte", "lt", "lte", "contains"]
#: wartość filtra: tekst, liczba albo ``param:<nazwa>`` (wartość z komponentu „Filtr” strony)
PARAM_PREFIX = "param:"
OBJECT_TYPES = frozenset({"table", "kpi", "chart", "record", "filter"})


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


#: warunek filtra komponentu: ``{field, op, value}``, wartość stała albo ``param:<nazwa>`` (filtr strony)
FilterSpec = Condition


class ImageCrop(_Strict):
    """Kadr zdjęcia jako ułamki oryginału (0 do 1), taki sam jak w elemencie „Grafika” formularzy."""

    x: float = Field(default=0, ge=0, le=1)
    y: float = Field(default=0, ge=0, le=1)
    w: float = Field(default=1, gt=0, le=1)
    h: float = Field(default=1, gt=0, le=1)

    @model_validator(mode="after")
    def _inside(self) -> Self:
        if self.x + self.w > 1.0001 or self.y + self.h > 1.0001:
            raise ValueError("Kadr wychodzi poza zdjęcie.")
        return self


class Related(_Strict):
    """Rekordy innego obiektu powiązane z pokazanym rekordem: ``related.match_field == rekord[source_field]``."""

    title: str = Field(default="", max_length=120)
    object_id: str = Field(min_length=1, max_length=36)
    match_field: str = Field(min_length=1, max_length=40)
    source_field: str = Field(min_length=1, max_length=40)
    columns: list[str] = Field(default_factory=list, max_length=MAX_COLUMNS)
    limit: int = Field(default=20, ge=1, le=MAX_ROWS)
    #: pole powiązanego obiektu, którego wartość otwiera wyniki zadań tego rekordu (np. numer zamówienia)
    result_field: str = Field(default="", max_length=40)
    #: pole z identyfikatorem przebiegu, który zapisał rekord (link „Przebieg”), oraz warunek ``retry_field = retry_value``,
    #: przy którym wiersz ma przycisk „Ponów”
    run_field: str = Field(default="", max_length=40)
    retry_field: str = Field(default="", max_length=40)
    retry_value: str = Field(default="", max_length=80)


class Component(_Strict):
    id: str = Field(pattern=IDENT)
    type: ComponentType
    title: str = Field(default="", max_length=160)
    #: pole zachowane dla starych stron i ignorowane: komponent zawsze wypełnia jedną kolumnę swojej sekcji
    size: Literal["full", "half"] = "full"
    #: kolumna sekcji (od 0), w której stoi komponent; komponenty jednej kolumny układają się w dół w kolejności listy.
    #: Poza zakres liczby kolumn sekcji jest przycinana, przed pierwszą sekcją jest jedna kolumna
    column: int = Field(default=0, ge=0, le=3)
    #: „sekcja”: układ kolejnych komponentów w tylu kolumnach (1 do 4), do następnej sekcji; przed pierwszą sekcją jedna kolumna
    layout_columns: int = Field(default=2, ge=1, le=4)
    object_id: str | None = Field(default=None, min_length=1, max_length=36)
    #: wyrażenie filtra (grupy I/LUB z nawiasami), dawna lista z ``group`` wczytuje się jako drzewo
    filters: FilterGroup = Field(default_factory=FilterGroup)
    #: tabela, rekord: pola do pokazania (puste = wszystkie). Filtr strony: kolejne pola z wartościami do wyboru
    columns: list[str] = Field(default_factory=list, max_length=MAX_COLUMNS)
    #: tabela: sortowanie i liczba wierszy
    sort: str = Field(default="", max_length=40)
    desc: bool = False
    limit: int = Field(default=20, ge=1, le=MAX_ROWS)
    #: tabela: stronicowanie po ``limit`` wierszy (przyciski poprzednia i następna strona)
    paginate: bool = False
    #: karta wartości i wykres: miara (``count`` nie potrzebuje pola)
    metric: Metric = "count"
    field: str = Field(default="", max_length=40)
    #: wykres: pole grupujące (data grupowana po miesiącu, gdy ``by_month``), rodzaj wykresu
    group_by: str = Field(default="", max_length=40)
    by_month: bool = False
    chart: ChartKind = "bar"
    #: filtr strony: nazwa parametru (``param:<nazwa>`` w filtrach), pole obiektu z wartościami do wyboru
    param: str = Field(default="", pattern=r"^([a-z][a-z0-9_]{0,39})?$")
    #: rekord (Customer 360): pole obiektu, które porównujemy z parametrem strony, i powiązane obiekty
    key_field: str = Field(default="", max_length=40)
    related: list[Related] = Field(default_factory=list, max_length=5)
    #: tekst Markdown
    text: str = Field(default="", max_length=20_000)
    #: „grafika”: zdjęcie z biblioteki (``files.images``), kadr (``None`` = całe) i szerokość w px (0 = pełna szerokość)
    image_id: str = Field(default="", max_length=36)
    crop: ImageCrop | None = None
    width: int = Field(default=0, ge=0, le=4000)

    @model_validator(mode="after")
    def _check(self) -> Self:
        t = self.type
        if t in OBJECT_TYPES and not self.object_id:
            raise ValueError("Wybierz obiekt dla komponentu.")
        if t in ("kpi", "chart") and self.metric != "count" and not self.field:
            raise ValueError("Wybierz pole, z którego liczymy miarę.")
        if t == "chart" and not self.group_by:
            raise ValueError("Wybierz pole, po którym grupujemy wykres.")
        if t == "filter" and not (self.param and self.field):
            raise ValueError("Filtr strony potrzebuje nazwy parametru i pola.")
        if t == "record" and not (self.param and self.key_field):
            raise ValueError("Rekord potrzebuje parametru strony i pola klucza.")
        if t == "markdown" and not self.text:
            raise ValueError("Wpisz tekst.")
        if t == "image" and not self.image_id:
            raise ValueError("Wybierz zdjęcie z biblioteki.")
        if t != "image":
            self.image_id, self.crop, self.width = "", None, 0
        return self


class PageSpec(_Strict):
    name: str = Field(min_length=2, max_length=120)
    description: str = Field(default="", max_length=2000)
    components: list[Component] = Field(default_factory=list, max_length=MAX_COMPONENTS)

    @model_validator(mode="after")
    def _unique(self) -> Self:
        ids = [c.id for c in self.components]
        if len(ids) != len(set(ids)):
            raise ValueError("Identyfikator komponentu występuje dwa razy.")
        params = [c.param for c in self.components if c.type == "filter"]
        if len(params) != len(set(params)):
            raise ValueError("Nazwa parametru filtra strony występuje dwa razy.")
        return self
