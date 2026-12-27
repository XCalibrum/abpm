# SPDX-License-Identifier: LicenseRef-ABPM
"""Umowa tekstowa między silnikiem a agentem: znaczniki w odpowiedzi i budowa polecenia kroku.

Agent nie ma osobnych narzędzi silnika — jeśli ma dopytać człowieka albo ocenić cudzy wynik, kończy odpowiedź
znacznikiem ``PYTANIE:`` / ``WERDYKT:`` (silnik zatrzymuje się albo zawraca do poprawki).
"""

from __future__ import annotations

import json
import re
from typing import Any

MAX_QUESTIONS = 5
RESULT_LIMIT = 6000
MARKER = re.compile(
    r"^[\s>*_#-]*(PYTANIE|WERDYKT|BRAK_NARZEDZI)\s*[:：]\s*(.*?)[\s*_]*$", re.IGNORECASE
)
LOOKBACK = 25


def split_marker(text: str, name: str) -> tuple[str, str | None]:
    """(tekst bez znacznika, treść znacznika) — szuka ostatniego znacznika ``name`` w końcówce odpowiedzi.
    Treść = reszta linii znacznika i wszystkie linie po nim."""
    lines = text.rstrip().splitlines()
    for i in range(len(lines) - 1, max(-1, len(lines) - 1 - LOOKBACK), -1):
        m = MARKER.match(lines[i])
        if m and m.group(1).upper() == name:
            payload = "\n".join([m.group(2), *lines[i + 1 :]]).strip()
            return "\n".join(lines[:i]).rstrip(), payload
    return text.strip(), None


def rejected(payload: str | None) -> bool:
    """``WERDYKT: OK`` (albo brak znacznika) = przyjęte; cokolwiek zaczynającego się od „odrzuc/popraw” = odrzucone."""
    return bool(payload) and bool(
        re.match(r"^\W*(odrzuc|popraw|nie\b)", payload or "", re.IGNORECASE)
    )


def _clip(text: str, limit: int = RESULT_LIMIT) -> str:
    return text if len(text) <= limit else text[:limit] + "\n…(skrócone)"


#: narzędzie bramki MCP, którym agent doczytuje skrócone treści (``engine/excerpts.py``)
READ_TOOL = "step_read"


class Excerpts:
    """Skracanie treści dla agenta, który może je doczytać: oznaczenie mówi jak, a pełny tekst zostaje w ``parts``
    (część → tytuł i tekst)."""

    def __init__(self) -> None:
        self.parts: dict[str, tuple[str, str]] = {}

    def clip(self, part: str, title: str, text: str, limit: int = RESULT_LIMIT) -> str:
        if len(text) <= limit:
            return text
        self.parts[part] = (title, text)
        return (
            f"{text[:limit]}\n…(skrócone: pokazano pierwsze {limit} z {len(text)} znaków. Dalszy ciąg "
            f'czytaj narzędziem `{READ_TOOL}`: part="{part}", offset={limit})'
        )


READ_RULE = (
    f"Część treści jest skrócona. Gdy zadanie od niej zależy, doczytaj ją narzędziem `{READ_TOOL}` przed odpowiedzią "
    "(kolejne porcje aż do końca). Nie zgaduj tego, czego nie widzisz."
)


def _cut(reader: Excerpts | None, part: str, title: str, text: str) -> str:
    return _clip(text) if reader is None else reader.clip(part, title, text)


def _result(r: dict[str, Any], reader: Excerpts | None) -> str:
    return f"### {r['title']}\n{_cut(reader, 'wynik:' + str(r.get('step', '')), r['title'], r['text'])}"


def step_prompt(
    *,
    process: str,
    title: str,
    focus: str,
    input_text: str,
    results: list[dict[str, Any]],
    previous: str,
    notes: str,
    can_ask: bool,
    reviewer: bool,
    table_columns: list[list[tuple[str, str]]] | None = None,
    direct: bool = False,
    scoped: bool = False,
    reader: Excerpts | None = None,
) -> str:
    """``reader``: agent ma narzędzia i może doczytać to, co skrócone (bez niego samo „skrócone”)."""
    parts = [f"Proces „{process}”, Twój krok: „{title}”."]
    if focus:
        parts.append(f"Wskazówki do tego kroku:\n{focus}")
    if input_text.strip():
        title = "Dane wejściowe procesu"
        parts.append(f"{title}:\n{_cut(reader, 'dane', title, input_text)}")
    if results:
        body = "\n\n".join(_result(r, reader) for r in results if r.get("text"))
        if body:
            parts.append(f"Wyniki wcześniejszych kroków:\n{body}")
    if previous:
        cut = _cut(reader, "poprzednia", "Twoja poprzednia wersja wyniku", previous)
        parts.append(f"Twoja poprzednia wersja wyniku:\n{cut}")
    if notes:
        cut = _cut(reader, "uwagi", "Uwagi do poprawy", notes)
        parts.append(f"Uwagi do poprawy (uwzględnij je):\n{cut}")
    rules = [READ_RULE] if reader is not None and reader.parts else []
    if can_ask:
        rules.append(
            "Jeśli brakuje Ci informacji, bez których nie wykonasz kroku rzetelnie, zakończ odpowiedź "
            "linią `PYTANIE: <pytanie do człowieka>` i nic więcej — dostaniesz odpowiedź i dokończysz."
        )
    if reviewer:
        rules.append(
            "Oceń wynik wcześniejszego kroku. Zakończ odpowiedź linią `WERDYKT: OK`, a gdy wynik wymaga "
            "poprawy — linią `WERDYKT: ODRZUCONE` i w kolejnych liniach konkretne uwagi."
        )
    if scoped:
        rules.append(
            "W tym kroku masz celowo zawężony zestaw narzędzi. Jeśli bez narzędzia spoza niego nie da się wykonać "
            "kroku, niczego nie zmyślaj i zakończ odpowiedź linią `BRAK_NARZEDZI: <czego brakuje>`."
        )
    for columns in table_columns or []:
        names = ", ".join(f"`{key}` ({label})" for key, label in columns)
        rules.append(
            "Wynik dla człowieka ma być tabelą. Zwróć ją w bloku kodu ```abpm-table zawierającym tablicę "
            f"obiektów JSON, jeden obiekt na wiersz, z kluczami: {names}. Gdy nie ma wierszy, zwróć pustą tablicę []."
        )
    if direct:
        rules.append(
            "Twój wynik trafia wprost do aplikacji osoby, która uruchomiła proces (pokazany albo wklejony "
            "w miejsce zaznaczenia). Oddaj sam wynik, bez wstępu, komentarza i podsumowania tego, co zrobiłeś."
        )
    if rules:
        parts.append("Zasady współpracy:\n" + "\n".join(f"- {r}" for r in rules))
    return "\n\n".join(parts)


def gate_prompt(
    *,
    process: str,
    question: str,
    results: list[dict[str, Any]],
    options: list[str],
    default: bool,
    reader: Excerpts | None = None,
) -> str:
    lines = [
        f"Proces „{process}”. Rozstrzygasz, którą drogą pójdzie proces.",
        f"Pytanie: {question}",
    ]
    body = "\n\n".join(_result(r, reader) for r in results if r.get("text"))
    if body:
        lines.append(f"Wyniki dotychczasowych kroków:\n{body}")
    if reader is not None and reader.parts:
        lines.append(READ_RULE)
    opts = [f"{i}. {o}" for i, o in enumerate(options, 1)]
    if default:
        opts.append("0. w pozostałych przypadkach")
    lines.append("Możliwe drogi:\n" + "\n".join(opts))
    lines.append("Odpowiedz wyłącznie numerem wybranej drogi.")
    return "\n\n".join(lines)


def fork_prompt(
    *,
    process: str,
    question: str,
    results: list[dict[str, Any]],
    options: list[str],
    reader: Excerpts | None = None,
) -> str:
    """Które gałęzie bramki „wszystkimi naraz” mają ruszyć: każdy warunek oceniany osobno."""
    lines = [f"Proces „{process}”. Rozstrzygasz, które gałęzie procesu mają ruszyć."]
    if question.strip():
        lines.append(f"Pytanie: {question}")
    body = "\n\n".join(_result(r, reader) for r in results if r.get("text"))
    if body:
        lines.append(f"Wyniki dotychczasowych kroków:\n{body}")
    if reader is not None and reader.parts:
        lines.append(READ_RULE)
    opts = [f"{i}. {o}" for i, o in enumerate(options, 1)]
    lines.append("Warunki gałęzi (każdy oceń osobno):\n" + "\n".join(opts))
    lines.append(
        "Odpowiedz wyłącznie numerami wszystkich spełnionych warunków, po przecinku. "
        "Gdy żaden nie jest spełniony, odpowiedz 0."
    )
    return "\n\n".join(lines)


def pick_numbers(text: str, count: int) -> set[int] | None:
    """Spełnione warunki z odpowiedzi agenta: podzbiór 1..count (``0`` = żaden). ``None``: nie da się odczytać."""
    if not re.fullmatch(r"[\s`*]*\d+(?:\s*(?:,|;|i|oraz)\s*\d+)*[\s`*.]*", text or ""):
        return None
    found = {int(n) for n in re.findall(r"\d+", text)}
    if found == {0}:
        return set()
    return found if all(1 <= n <= count for n in found) else None


def pick_number(text: str, count: int, has_default: bool) -> int | None:
    """Numer drogi z odpowiedzi agenta: 1..count albo 0 (gdy jest droga domyślna)."""
    for m in re.finditer(r"\d+", text):
        n = int(m.group())
        if 1 <= n <= count or (n == 0 and has_default):
            return n
        return None
    return None


_TABLE = re.compile(r"```abpm-table[ \t]*\r?\n(.*?)```", re.DOTALL)
MAX_TABLE_ROWS = 500


def strip_table(text: str) -> str:
    """Tekst bez bloków ```abpm-table (tabela pokazuje się osobno jako pole „tabela”)."""
    return _TABLE.sub("", text or "").strip()


MAX_TABLE_COLUMNS = 20


def table_over_limit(text: str) -> str | None:
    """Dlaczego poprawnie zapisana tabela nie mieści się w limitach (``None``: mieści się albo jej nie ma).
    Taka tabela nie może zniknąć po cichu w polu, które nie jest wymagane."""
    m = _TABLE.search(text or "")
    if m is None:
        return None
    try:
        data = json.loads(m.group(1))
    except ValueError:
        return None
    if not isinstance(data, list):
        return None
    if len(data) > MAX_TABLE_ROWS:
        return f"Tabela ma {len(data)} wierszy, a limit to {MAX_TABLE_ROWS}."
    widest = max((len(item) for item in data if isinstance(item, dict)), default=0)
    if widest > MAX_TABLE_COLUMNS:
        return f"Tabela ma {widest} kolumn, a limit to {MAX_TABLE_COLUMNS}."
    return None


def parse_table(text: str) -> list[dict[str, str]] | None:
    """Tabela z odpowiedzi agenta: blok ```abpm-table z tablicą obiektów JSON (pierwszy blok).
    ``None`` — brak bloku albo błędne dane; ``[]`` — poprawna pusta tabela."""
    m = _TABLE.search(text or "")
    if m is None:
        return None
    try:
        data = json.loads(m.group(1))
    except ValueError:
        return None
    if not isinstance(data, list) or len(data) > MAX_TABLE_ROWS:
        return None
    rows: list[dict[str, str]] = []
    for item in data:
        if not isinstance(item, dict) or len(item) > MAX_TABLE_COLUMNS:
            return None
        rows.append(
            {
                str(k): (
                    ""
                    if v is None
                    else str(v)
                    if not isinstance(v, bool)
                    else "tak"
                    if v
                    else "nie"
                )
                for k, v in item.items()
            }
        )
    return rows


FORM_HINT = (
    "Zwróć wyłącznie obiekt JSON bez komentarza, w formacie: "
    '{"read_only": true, "sections": [{"title": "", "columns": 2, "fields": [FIELD, ...]}]}. '
    "FIELD to jeden z wzorów (etykiety po polsku, krótkie):\n"
    '- tekst z wyniku kroku: {"label": "Podsumowanie", "type": "textarea", "source": "step", '
    '"step": "<id kroku>", "part": "summary", "editable": false}\n'
    '- tabela z wyniku kroku agenta: {"label": "Kursy", "type": "table", "source": "step", '
    '"step": "<id kroku>", "part": "table", "select": "none", "editable": false, '
    '"columns": [{"label": "Waluta"}, {"label": "Kurs"}]}\n'
    '- tekst informacyjny: {"label": "Uwaga", "type": "info", "value": "krótki opis w Markdown"}\n'
    "Używaj tylko identyfikatorów kroków z listy. Tabelę dawaj, gdy wynik kroku to lista rekordów, "
    "a w pozostałych przypadkach pole tekstowe. Nie dodawaj pól, których nie da się wypełnić "
    "z wyników kroków."
)


def suggest_form_prompt(*, process: str, steps: list[dict[str, str]], target: str) -> str:
    """Polecenie dla AI: zaproponuj formularz podglądu dla kroku ``target`` na podstawie kroków procesu."""
    lines = [
        f"Projektujesz widok wyniku dla człowieka w procesie „{process}”.",
        "Kroki procesu (id, rodzaj, tytuł, polecenie):",
    ]
    lines += [
        f"- {s['id']} ({s['kind']}) „{s['title']}”: "
        f"{_clip(s.get('instructions', ''), 400) or 'bez polecenia'}"
        for s in steps
    ]
    lines.append(
        f"Widok dotyczy kroku „podgląd” o id {target}; człowiek zobaczy w nim wyniki wcześniejszych kroków."
    )
    lines.append(FORM_HINT)
    return "\n\n".join(lines)


FIELD_KINDS = {
    "text": "pole tekstowe",
    "textarea": "pole tekstu wielolinijkowego",
    "number": "pole liczbowe",
    "date": "pole daty",
    "boolean": "przełącznik tak/nie",
    "choice": "wybór jednej opcji",
    "multi": "wybór wielu opcji",
    "info": "tekst informacyjny (Markdown w polu value)",
    "table": "tabela",
}
FIELD_HINT = (
    "Zwróć wyłącznie jeden obiekt JSON bez komentarza: pole formularza FIELD. Wzory:\n"
    '- tabela o stałej zawartości: {"label": "Nagłówek", "type": "table", "source": "const", "select": "none", '
    '"columns": [{"key": "waluta", "label": "Waluta", "align": "left", "format": "text", "width": "narrow"}, '
    '{"key": "kurs", "label": "Kurs", "align": "right", "format": "number"}], '
    '"rows": [{"waluta": "EUR", "kurs": "4.30"}], "show_header": true, "striped": true, "compact": false}\n'
    "  (format kolumny: text, number, date, link, badge; align: left, center, right; width: narrow, auto, wide; "
    "klucze kolumn małymi literami bez ogonków, wiersze mają te same klucze)\n"
    '- tekst informacyjny: {"label": "Uwaga", "type": "info", "value": "treść w Markdown"}\n'
    '- wybór: {"label": "Priorytet", "type": "choice", "required": true, '
    '"options": [{"label": "Niski"}, {"label": "Wysoki"}]}\n'
    '- liczba: {"label": "Kwota", "type": "number", "min": 0, "unit": "zł"}\n'
    '- tekst: {"label": "Nazwa", "type": "text", "required": true, "help": "krótka podpowiedź"}\n'
    "Etykiety po polsku i krótkie. Pole ma mieć dokładnie żądany rodzaj. Nie wymyślaj danych, "
    "których użytkownik nie podał ani nie sugerował, ale przy tabeli o stałej zawartości możesz "
    "wpisać przykładowe wiersze zgodne z opisem."
)


def suggest_field_prompt(*, kind: str, description: str, label: str = "") -> str:
    """Polecenie dla AI: przygotuj jedno pole formularza żądanego rodzaju według opisu człowieka."""
    parts = [
        f'Przygotowujesz pole formularza: {FIELD_KINDS.get(kind, kind)} (type = "{kind}").',
        f"Opis użytkownika: {_clip(description, 1000)}",
    ]
    if label:
        parts.append(f"Dotychczasowa etykieta pola: {_clip(label, 160)}")
    parts.append(FIELD_HINT)
    return "\n\n".join(parts)


_FENCE = re.compile(r"```(?:json)?\s*(.*?)```", re.DOTALL)


def parse_form_json(text: str) -> dict[str, Any] | None:
    """Obiekt JSON z odpowiedzi AI (także w bloku ```json); ``None`` gdy nie da się go odczytać."""
    body = text.strip()
    m = _FENCE.search(body)
    if m:
        body = m.group(1).strip()
    start, end = body.find("{"), body.rfind("}")
    if start < 0 or end <= start:
        return None
    try:
        data = json.loads(body[start : end + 1])
    except ValueError:
        return None
    return data if isinstance(data, dict) else None
