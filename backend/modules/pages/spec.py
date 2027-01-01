# SPDX-License-Identifier: LicenseRef-ABPM
"""Specyfikacja strony: komponenty ułożone w dół, każdy związany z obiektem (A22). Klucze pól to klucze pól obiektu."""

from __future__ import annotations

import re
from typing import Annotated, Literal, Self
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.core.filter_expr import Condition, FilterGroup
from modules.pages import style

MAX_COMPONENTS = 60
MAX_ITEMS = 40
MAX_POINTS = 20
Point = Annotated[str, Field(max_length=200)]
MAX_COLUMNS = 20
MAX_ROWS = 200
MAX_GROUPS = 50
IDENT = r"^[a-z][a-z0-9_]{0,39}$"

ComponentType = Literal[
    "table",
    "kpi",
    "chart",
    "record",
    "filter",
    "markdown",
    "section",
    "image",
    "clock",
    "timeline",
    "chat",
    "form",
    "button",
    "gallery",
    "calendar",
    "kanban",
    "style",
    "navbar",
    "hero",
    "cards",
    "faq",
    "footer",
    "addon",
]
#: klocki wizytówki (zwykłej strony WWW): tylko treść wpisana przez autora, bez danych z obiektów
SITE_TYPES = frozenset({"navbar", "hero", "cards", "faq", "footer"})
#: sekcja: tło pod całą szerokością, odstępy i wyrównanie treści
Background = Literal["none", "soft", "accent", "dark", "gradient", "image"]
Spacing = Literal["s", "m", "l"]
Align = Literal["left", "center"]
ContentWidth = Literal["normal", "narrow", "full"]
Metric = Literal["count", "sum", "avg", "min", "max"]
#: bar = słupki poziome, column = pionowe, area = linia z wypełnieniem, donut = koło z otworem
ChartKind = Literal["bar", "column", "line", "area", "pie", "donut"]
#: grupowanie dat (``none`` = wartość bez zmian, dawne ``by_month`` działa jak ``month``)
DateUnit = Literal["none", "day", "week", "month", "quarter", "year"]
#: kolejność grup: ``auto`` = po etykiecie dla dat i linii, inaczej od największej wartości
ChartOrder = Literal["auto", "label_asc", "label_desc", "value_asc", "value_desc"]
ChartStack = Literal["none", "stacked", "percent"]
ChartLegend = Literal["auto", "bottom", "right", "none"]
Palette = Literal["default", "cool", "warm", "mono"]
NumberFormat = Literal["auto", "integer", "decimal", "compact", "percent"]
ClockStyle = Literal["digital", "analog", "text"]
#: style graficzne stron, te same co w ustawieniu ``ui.page_style``
PageLook = Literal["", "plain", "aurora", "sketch", "neon", "gazette", "blocks"]
#: oś czasu: zakres widoku (``auto`` = dopasowany do rekordów) i kierunek osi
TimelineScale = Literal["auto", "day", "week", "month", "quarter", "year"]
Orientation = Literal["horizontal", "vertical"]
#: galeria: kafelki w siatce, rzędy według kategorii (jak w serwisie z filmami) albo pokaz slajdów
GalleryView = Literal["grid", "rows", "slides"]
CalendarView = Literal["week", "day"]
Weekdays = Literal["workdays", "all"]
SlotMinutes = Literal[15, 30, 45, 60, 90, 120]
MAX_BOX_FIELDS = 12
MAX_DETAIL_FIELDS = 100
#: strefa czasowa IANA (np. ``Europe/Warsaw``), pusta = strefa przeglądarki oglądającego
TIMEZONE = r"^([A-Za-z][A-Za-z0-9_+\-]{0,30}(/[A-Za-z0-9_+\-]{1,30}){0,2})?$"
MAX_SERIES = 8
MAX_TOP = 50
Op = Literal["eq", "ne", "gt", "gte", "lt", "lte", "contains"]
#: wartość filtra: tekst, liczba albo ``param:<nazwa>`` (wartość z komponentu „Filtr” strony)
PARAM_PREFIX = "param:"
OBJECT_TYPES = frozenset({"table", "kpi", "chart", "record", "filter", "timeline", "form"})
#: formularz: nowy rekord albo edycja rekordu (wskazanego filtrem strony albo wybranego przez oglądającego)
FormMode = Literal["create", "edit"]
#: parametr strony z identyfikatorem rekordu, z którym ją otwarto (wiersz tabeli, box osi czasu, przycisk).
#: Nazwa z podkreśleniem nie może się zderzyć z parametrem filtra strony
RECORD_PARAM = "_record"
#: termin wybrany w kalendarzu (początek i koniec), przekazywany formularzowi
START_PARAM = "_start"
END_PARAM = "_end"
SLOT_PARAMS = (START_PARAM, END_PARAM)
#: zalogowany gość (strona „Gość z kodem”): jego id w katalogu gości i adres. Wartość wstawia wyłącznie serwer
GUEST_PARAM = "_guest"
GUEST_EMAIL_PARAM = "_guest_email"
GUEST_PARAMS = (GUEST_PARAM, GUEST_EMAIL_PARAM)
#: komponenty, które mogą otwierać inną stronę (``open_page_id``)
LINKING = frozenset(
    {"button", "table", "timeline", "record", "kpi", "gallery", "calendar", "kanban"}
)
ButtonAction = Literal["page", "url", "process"]
MAX_URL = 2000


def web_url(value: str) -> bool:
    """Tylko pełne adresy http i https, bez spacji, znaków sterujących i ukośników wstecznych."""
    if not value or len(value) > MAX_URL or "\\" in value or any(c <= " " for c in value):
        return False
    try:
        parts = urlsplit(value)
        _ = parts.port
    except ValueError:
        return False
    return parts.scheme in ("http", "https") and bool(parts.hostname)


_MAIL = re.compile(r"^mailto:[^\s<>\"'@?]+@[^\s<>\"'@?]+\.[^\s<>\"'@?]+(\?[^\s<>\"']*)?$")
_TEL = re.compile(r"^tel:\+?[0-9()\-.]{3,30}$")
_ANCHOR = re.compile(r"^#[a-z0-9][a-z0-9-]{0,39}$")
_PAGE_LINK = re.compile(r"^page:([A-Za-z0-9-]{1,36})$")
PAGE_PREFIX = "page:"
ANCHOR = r"^([a-z0-9][a-z0-9-]{0,39})?$"


def safe_link(value: str) -> bool:
    """Cel linku w klockach wizytówki: kotwica (``#sekcja``), strona XBPM (``page:<id>``), adres http(s),
    ``mailto:`` albo ``tel:``. Pusty = bez linku."""
    if not value or _ANCHOR.match(value) or _PAGE_LINK.match(value):
        return True
    if value.startswith("mailto:"):
        return len(value) <= MAX_URL and bool(_MAIL.match(value))
    if value.startswith("tel:"):
        return bool(_TEL.match(value))
    return web_url(value)


#: klucz nazwanego układu rekordu obiektu (pusty = układ domyślny obiektu)
LAYOUT = r"^([a-z][a-z0-9_]{0,39})?$"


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


class BoxField(_Strict):
    """Pole w boxie rekordu na osi czasu: kolejność jak na liście, własna etykieta (pusta = etykieta pola)."""

    key: str = Field(min_length=1, max_length=40)
    label: str = Field(default="", max_length=60)
    show_label: bool = True


class ProcessInput(_Strict):
    """Parametr procesu uruchamianego przyciskiem, który dostaje wartość z parametru strony zamiast z formularza."""

    key: str = Field(min_length=1, max_length=40)
    param: str = Field(pattern=r"^([a-z][a-z0-9_]{0,39}|_record)$")


class SectionImage(_Strict):
    """Grafika w sekcji formularza: zdjęcie z biblioteki nad polami."""

    image_id: str = Field(min_length=1, max_length=36)
    crop: ImageCrop | None = None
    width: int = Field(default=0, ge=0, le=4000)
    alt: str = Field(default="", max_length=160)


class Prefill(_Strict):
    """Pole formularza wypełniane z parametru strony (np. lekarz z linku, termin z kalendarza). Oglądający widzi
    wartość, ale jej nie zmienia."""

    field: str = Field(min_length=1, max_length=40)
    param: str = Field(pattern=r"^([a-z][a-z0-9_]{0,39}|_record|_start|_end|_guest|_guest_email)$")


class FormItem(_Strict):
    """Pole formularza na stronie: klucz pola obiektu i własne teksty (pusta etykieta = etykieta pola obiektu)."""

    key: str = Field(min_length=1, max_length=40)
    label: str = Field(default="", max_length=120)
    help: str = Field(default="", max_length=500)


class FormSection(_Strict):
    title: str = Field(default="", max_length=80)
    columns: int = Field(default=2, ge=1, le=4)
    halign: Literal["left", "center", "right"] = "left"
    valign: Literal["top", "middle", "bottom"] = "top"
    images: list[SectionImage] = Field(default_factory=list, max_length=10)
    fields: list[FormItem] = Field(default_factory=list, max_length=100)


class Item(_Strict):
    """Jedna pozycja klocka wizytówki: przycisk banera, kafel, pytanie z odpowiedzią, pozycja menu albo link stopki."""

    #: stały identyfikator (tłumaczenia i kolejność), nadawany przez edytor albo serwer
    id: str = Field(default="", max_length=40, pattern=r"^([a-z][a-z0-9_]{0,39})?$")
    title: str = Field(default="", max_length=160)
    #: treść (Markdown): opis kafla, odpowiedź na pytanie
    text: str = Field(default="", max_length=4000)
    #: kafel: etykietka (np. „Polecana”) i duża wartość (np. cena) z dopiskiem
    badge: str = Field(default="", max_length=40)
    value: str = Field(default="", max_length=24)
    unit: str = Field(default="", max_length=40)
    image_id: str = Field(default="", max_length=36)
    #: cel linku, zob. ``safe_link``
    link: str = Field(default="", max_length=MAX_URL)
    link_label: str = Field(default="", max_length=80)
    #: stopka: nagłówek kolumny, w której stoi link
    group: str = Field(default="", max_length=60)
    #: wyróżniony przycisk albo kafel
    primary: bool = False
    #: kafel: punkty z „ptaszkiem” (np. co zawiera oferta), każdy osobno
    points: list[Point] = Field(default_factory=list, max_length=MAX_POINTS)

    @model_validator(mode="after")
    def _safe(self) -> Self:
        self.points = [p for p in self.points if p]
        if not safe_link(self.link):
            raise ValueError(
                "Link to sekcja na stronie, strona w XBPM, adres http(s), e-mail albo telefon."
            )
        return self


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
    #: wykres: drugie pole grupujące dzieli każdą grupę na serie (słupki, kolumny, linia, obszar)
    series_by: str = Field(default="", max_length=40)
    stack: ChartStack = "none"
    date_unit: DateUnit = "none"
    order: ChartOrder = "auto"
    #: tylko tyle największych grup (0 = wszystkie), reszta znika albo trafia do grupy „Inne”
    top: int = Field(default=0, ge=0, le=MAX_TOP)
    others: bool = False
    #: pomija rekordy bez wartości pola grupującego
    skip_empty: bool = False
    #: suma narastająca w kolejności grup
    cumulative: bool = False
    palette: Palette = "default"
    legend: ChartLegend = "auto"
    show_values: bool = False
    grid: bool = True
    x_title: str = Field(default="", max_length=60)
    y_title: str = Field(default="", max_length=60)
    #: linia celu na osi wartości
    target: float | None = None
    target_label: str = Field(default="", max_length=60)
    #: karta wartości i wykres: format liczb, przedrostek i przyrostek (np. waluta)
    number_format: NumberFormat = "auto"
    prefix: str = Field(default="", max_length=12)
    suffix: str = Field(default="", max_length=12)
    #: zegar: styl, strefa czasowa, format 12 godzin, sekundy i data
    clock_style: ClockStyle = "digital"
    timezone: str = Field(default="", max_length=64, pattern=TIMEZONE)
    hour12: bool = False
    seconds: bool = True
    show_date: bool = True
    #: oś czasu: pola początku i końca (pusty koniec = punkt w czasie), kolor boxa według wartości pola,
    #: zakres widoku, kierunek osi, wskaźnik „teraz”, pola boxa i pola szczegółów (puste = wszystkie poza poufnymi)
    start_field: str = Field(default="", max_length=40)
    end_field: str = Field(default="", max_length=40)
    color_field: str = Field(default="", max_length=40)
    scale: TimelineScale = "auto"
    orientation: Orientation = "horizontal"
    show_now: bool = True
    box: list[BoxField] = Field(default_factory=list, max_length=MAX_BOX_FIELDS)
    detail_columns: list[str] = Field(default_factory=list, max_length=MAX_DETAIL_FIELDS)
    #: rekord, formularz, szczegóły osi czasu: nazwany układ rekordu obiektu (pusty = domyślny, pola z ``columns``)
    layout: str = Field(default="", max_length=40, pattern=LAYOUT)
    #: chat z agentem: agent, powitanie, wysokość okna rozmowy w px i lista wcześniejszych rozmów oglądającego
    agent_id: str = Field(default="", max_length=36)
    greeting: str = Field(default="", max_length=2000)
    height: int = Field(default=480, ge=240, le=1200)
    show_history: bool = True
    #: klocek dodatku (np. rozmowa głosowa z Talkera): dodatek, nazwa klocka i wskazany element
    addon_id: str = Field(default="", max_length=40, pattern=r"^([a-z][a-z0-9_-]*)?$")
    block: str = Field(default="", max_length=40, pattern=r"^([a-z][a-z0-9_-]*)?$")
    item_id: str = Field(default="", max_length=64)
    #: formularz: tryb, napis na przycisku i komunikat po zapisie (pola z ``columns`` albo ``layout``)
    form_mode: FormMode = "create"
    submit_label: str = Field(default="", max_length=60)
    success_text: str = Field(default="", max_length=300)
    #: formularz: własny układ pól (sekcje i kolumny). Pusty = układ rekordu (``layout``, ``columns`` albo z obiektu)
    sections: list[FormSection] = Field(default_factory=list, max_length=30)
    #: filtr strony: nazwa parametru (``param:<nazwa>`` w filtrach), pole obiektu z wartościami do wyboru
    #: ``_record`` (rekord i formularz) = rekord, z którym otwarto stronę
    param: str = Field(default="", pattern=r"^([a-z][a-z0-9_]{0,39}|_record)?$")
    #: rekord (Customer 360): pole obiektu, które porównujemy z parametrem strony, i powiązane obiekty
    key_field: str = Field(default="", max_length=40)
    related: list[Related] = Field(default_factory=list, max_length=5)
    #: tekst Markdown
    text: str = Field(default="", max_length=20_000)
    #: „grafika”: zdjęcie z biblioteki (``files.images``), kadr (``None`` = całe) i szerokość w px (0 = pełna szerokość)
    image_id: str = Field(default="", max_length=36)
    crop: ImageCrop | None = None
    width: int = Field(default=0, ge=0, le=4000)
    #: przycisk, tabela, oś czasu, karta rekordu i wartości: strona otwierana kliknięciem (pusta = bez przejścia)
    open_page_id: str = Field(default="", max_length=36)
    #: przycisk: co robi, adres http(s), otwieranie w nowej karcie i przekazanie parametrów tej strony dalej
    action: ButtonAction = "page"
    url: str = Field(default="", max_length=MAX_URL)
    new_tab: bool = True
    pass_params: bool = True
    #: przycisk „uruchom proces”: proces i parametry wypełniane z parametrów strony (pozostałe wpisuje oglądający)
    process_id: str = Field(default="", max_length=36)
    process_inputs: list[ProcessInput] = Field(default_factory=list, max_length=100)
    #: formularz: pola o wartościach przekazanych ze strony (tylko nowy rekord)
    prefill: list[Prefill] = Field(default_factory=list, max_length=20)
    #: galeria i kanban: pole tytułu kafelka (puste = nazwa rekordu), pozostałe pola kafelka z ``columns``
    title_field: str = Field(default="", max_length=40)
    #: galeria: pole „Plik” ze zdjęciem albo filmem, układ i automatyczna zmiana slajdów co tyle sekund
    media_field: str = Field(default="", max_length=40)
    gallery_view: GalleryView = "grid"
    autoplay: int = Field(default=0, ge=0, le=60)
    #: kalendarz: tydzień albo dzień, godziny pracy, długość terminu, dni tygodnia i czy można wybierać terminy.
    #: Początek i koniec rekordu w ``start_field`` i ``end_field``, pola pokazywane na zajętym terminie w ``box``
    calendar_view: CalendarView = "week"
    day_from: int = Field(default=8, ge=0, le=23)
    day_to: int = Field(default=18, ge=1, le=24)
    slot_minutes: SlotMinutes = 30
    weekdays: Weekdays = "workdays"
    bookable: bool = True
    #: kanban: kolumny z pola wyboru ``group_by``, czy karty można przenosić (zapis rekordu)
    movable: bool = True
    #: „style” (widoczny tylko w edytorze): dodatkowy CSS strony, zawsze oczyszczony (``pages.style``). Dotyczy
    #: kontenera strony, klasy ``xp-*``
    css: str = Field(default="", max_length=style.MAX_CSS)
    #: „style”: strona nie bierze stylu graficznego z Ustawień (``ui.page_style``), tylko ``look`` (pusty = zwykły)
    system_off: bool = False
    look: PageLook = ""
    #: klocki wizytówki: pozycje (przyciski, kafle, pytania, linki), mały nadtytuł (sekcja, baner), druga linia
    #: nagłówka banera w kolorze akcentu, punkty pod banerem i dopisek na dole stopki (np. prawa autorskie)
    points: list[Point] = Field(default_factory=list, max_length=MAX_POINTS)
    items: list[Item] = Field(default_factory=list, max_length=MAX_ITEMS)
    eyebrow: str = Field(default="", max_length=80)
    accent: str = Field(default="", max_length=160)
    note: str = Field(default="", max_length=600)
    #: sekcja: tło, odstępy, szerokość treści i kotwica (cel linków ``#…``), bez nagłówka na gotowej stronie.
    #: ``align`` działa też w banerze
    background: Background = "none"
    spacing: Spacing = "m"
    align: Align = "left"
    content_width: ContentWidth = "normal"
    anchor: str = Field(default="", max_length=40, pattern=ANCHOR)
    hide_title: bool = False

    def page_links(self) -> set[str]:
        """Strony, do których prowadzą pozycje klocka."""
        return {m.group(1) for i in self.items if (m := _PAGE_LINK.match(i.link))}

    def image_ids(self) -> set[str]:
        """Zdjęcia z biblioteki pokazywane przez komponent (poza grafikami sekcji formularza)."""
        own = {i.image_id for i in self.items} | {self.image_id}
        return {i for i in own if i}

    @model_validator(mode="after")
    def _check(self) -> Self:
        t = self.type
        if t == "style":
            self.css = style.clean(self.css).css
        else:
            self.css = ""
            self.system_off = False
        if not self.system_off:
            self.look = ""
        if t in OBJECT_TYPES and not self.object_id:
            raise ValueError("Wybierz obiekt dla komponentu.")
        if t in ("kpi", "chart") and self.metric != "count" and not self.field:
            raise ValueError("Wybierz pole, z którego liczymy miarę.")
        if t == "chart" and not self.group_by:
            raise ValueError("Wybierz pole, po którym grupujemy wykres.")
        if t == "filter" and not (self.param and self.field):
            raise ValueError("Filtr strony potrzebuje nazwy parametru i pola.")
        if t == "record" and self.param != RECORD_PARAM and not (self.param and self.key_field):
            raise ValueError("Rekord potrzebuje parametru strony i pola klucza.")
        if t == "kanban" and not self.group_by:
            raise ValueError("Wybierz pole statusu dla kolumn.")
        if t == "calendar":
            if not self.start_field:
                raise ValueError("Wybierz pole z datą początku.")
            if self.end_field and self.end_field == self.start_field:
                raise ValueError("Pole końca musi być inne niż pole początku.")
            if self.day_to <= self.day_from:
                raise ValueError("Godzina końca dnia musi być późniejsza niż początku.")
        if t != "form" or self.form_mode != "create":
            self.prefill = []
        if len({p.field for p in self.prefill}) != len(self.prefill):
            raise ValueError("Pole jest wypełniane dwa razy.")
        if self.param == RECORD_PARAM:
            if t not in ("record", "form"):
                raise ValueError("Ten komponent nie może brać rekordu z linku.")
            self.key_field = ""
        if t == "button":
            self._check_button()
        else:
            self.action, self.url, self.new_tab, self.pass_params = "page", "", True, True
            self.process_id, self.process_inputs = "", []
        if t not in LINKING:
            self.open_page_id = ""
        if t == "markdown" and not self.text:
            raise ValueError("Wpisz tekst.")
        if t == "image" and not self.image_id:
            raise ValueError("Wybierz zdjęcie z biblioteki.")
        if t != "addon":
            self.addon_id = self.block = self.item_id = ""
        elif not (self.addon_id and self.block):
            raise ValueError("Klocek dodatku potrzebuje nazwy dodatku i klocka.")
        if t == "chat" and not self.agent_id:
            raise ValueError("Wybierz agenta, z którym można rozmawiać.")
        if (
            t == "form"
            and self.form_mode == "edit"
            and self.param != RECORD_PARAM
            and bool(self.param) != bool(self.key_field)
        ):
            raise ValueError("Rekord z filtra strony potrzebuje parametru i pola klucza.")
        if t == "timeline" and not self.start_field:
            raise ValueError("Wybierz pole z datą początku.")
        if t == "timeline" and self.end_field and self.end_field == self.start_field:
            raise ValueError("Pole końca musi być inne niż pole początku.")
        if t == "chart" and self.series_by and self.series_by == self.group_by:
            raise ValueError("Pole serii musi być inne niż pole grupujące.")
        if t == "form" and self.form_mode == "create":
            self.filters = FilterGroup()  # nowy rekord nie ma czego filtrować
        if t != "form":
            self.sections = []
        keys = [f.key for sec in self.sections for f in sec.fields]
        if len(keys) != len(set(keys)):
            raise ValueError("Pole występuje w formularzu dwa razy.")
        if self.sections:
            self.layout, self.columns = "", []
        if t not in ("image", "hero", "navbar", "footer", "section"):
            self.image_id = ""
        if t != "image":
            self.crop, self.width = None, 0
        self._check_site()
        return self

    def _check_site(self) -> None:
        """Ustawienia klocków wizytówki i sekcji zostają tylko tam, gdzie działają."""
        t = self.type
        if t != "section":
            self.background, self.spacing, self.content_width = "none", "m", "normal"
            self.anchor, self.hide_title = "", False
        if t not in ("section", "hero"):
            self.eyebrow, self.align = "", "left"
        if t != "hero":
            self.accent = ""
        if t != "footer":
            self.note = ""
        self.points = [p for p in self.points if p] if t == "hero" else []
        if t not in SITE_TYPES:
            self.items = []
        taken = {i.id for i in self.items if i.id}
        if len(taken) != sum(1 for i in self.items if i.id):
            raise ValueError("Identyfikator pozycji występuje dwa razy.")
        n = 0
        for item in self.items:
            if not item.id:
                n += 1
                while f"i{n}" in taken:
                    n += 1
                item.id = f"i{n}"
                taken.add(item.id)

    def _check_button(self) -> None:
        """Zostają tylko ustawienia wybranego działania. Przycisk bez wskazanej strony (np. po imporcie) jest
        dozwolony, ale nic nie robi."""
        if self.action != "page":
            self.open_page_id, self.pass_params = "", True
        if self.action != "url":
            self.url, self.new_tab = "", True
        if self.action != "process":
            self.process_id, self.process_inputs = "", []
        if self.action == "url" and not web_url(self.url):
            raise ValueError("Wpisz pełny adres zaczynający się od http:// albo https://.")
        if self.action == "process" and not self.process_id:
            raise ValueError("Wybierz proces, który przycisk ma uruchomić.")
        keys = [i.key for i in self.process_inputs]
        if len(keys) != len(set(keys)):
            raise ValueError("Parametr procesu występuje dwa razy.")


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
        if sum(c.type == "style" for c in self.components) > 1:
            raise ValueError("Strona ma jeden element „Style”.")
        if RECORD_PARAM in params:
            raise ValueError("Ta nazwa parametru jest zarezerwowana.")
        return self
