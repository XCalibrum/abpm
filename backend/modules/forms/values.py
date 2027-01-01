# SPDX-License-Identifier: LicenseRef-ABPM
"""Walidacja odpowiedzi na formularz i jej tekstowe podsumowanie (dla kolejnych kroków procesu)."""

from __future__ import annotations

import json
import re
from typing import Any

from app.core import safe_regex
from app.core.errors import Issue
from modules.forms.spec import MAX_TABLE_ROWS, Form, FormField, parse_date_value

MAX_TEXT = 2000
MAX_TEXTAREA = 20_000
MAX_CELL = 100_000
_DATE_HINT = {"date": "RRRR-MM-DD", "datetime": "RRRR-MM-DDTGG:MM", "time": "GG:MM"}


def _clean(f: FormField, raw: Any, path: str) -> tuple[Any, Issue | None]:
    def bad(msg: str) -> tuple[Any, Issue | None]:
        return None, Issue("forms.invalid", f"{f.label}: {msg}", path, {"field": f.key})

    empty = raw is None or raw == "" or raw == []
    if f.type == "boolean":
        if raw is not None and not isinstance(raw, bool):
            return bad("zaznacz albo odznacz")
        return bool(raw), None
    if empty:
        return None, (
            Issue("forms.required", f"{f.label}: wypełnij to pole.", path, {"field": f.key})
            if f.required
            else None
        )
    if f.type in ("text", "textarea"):
        if not isinstance(raw, str):
            return bad("wpisz tekst")
        text = raw.strip()
        limit = f.max_length or (MAX_TEXT if f.type == "text" else MAX_TEXTAREA)
        if len(text) > limit:
            # długość przed wzorcem: dopasowanie długiego tekstu kosztuje, a formularz bywa publiczny
            return bad(f"najwyżej {limit} znaków")
        # wzorzec zapisany przed kontrolą przy zapisie mógłby zawiesić serwer: wtedy go pomijamy
        if f.pattern and safe_regex.is_safe(f.pattern) and not re.search(f.pattern, text):
            return bad("wartość ma niewłaściwy format")
        if not text:
            return None, (
                Issue("forms.required", f"{f.label}: wypełnij to pole.", path, {"field": f.key})
                if f.required
                else None
            )
        return text, None
    if f.type == "file":
        # opis pliku albo samo id; pełny opis i prawo do pliku sprawdza ten, kto go przyjmuje
        fid = raw.get("id") if isinstance(raw, dict) else raw
        if not isinstance(fid, str) or not fid or len(fid) > 36:
            return bad("wybierz plik")
        return {**raw, "id": fid} if isinstance(raw, dict) else {"id": fid}, None
    if f.type == "record":
        if (
            not isinstance(raw, str) or len(raw) > 200
        ):  # id rekordu obiektu zewnętrznego jest dłuższe
            return bad("wskaż rekord")
        return raw, None
    if f.type in ("user", "group"):
        if not isinstance(raw, str) or not raw.strip() or len(raw.strip()) > 36:
            return bad("wskaż osobę" if f.type == "user" else "wskaż grupę")
        return raw.strip(), None
    if f.type == "table":
        if not isinstance(raw, list) or len(raw) > MAX_TABLE_ROWS:
            return bad("wybierz wiersze z tabeli")
        keys = {c.key for c in f.columns}
        rows: list[dict[str, str]] = []
        for item in raw:
            if not isinstance(item, dict):
                return bad("wybierz wiersze z tabeli")
            row = {str(k): _cell(v) for k, v in item.items() if not keys or k in keys}
            if any(len(v) > MAX_CELL for v in row.values()):
                return bad(f"najwyżej {MAX_CELL} znaków w komórce")
            rows.append(row)
        if f.select == "one" and len(rows) > 1:
            return bad("wybierz jeden wiersz")
        return rows, None
    if f.type == "status":
        return (
            (str(raw).strip()[:200], None)
            if isinstance(raw, str | int | float)
            else bad("wpisz tekst")
        )
    if f.type == "data":
        if isinstance(raw, str):
            try:
                raw = json.loads(raw)
            except ValueError:
                return bad("podaj obiekt")
        return (raw, None) if isinstance(raw, dict) else bad("podaj obiekt")
    if f.type == "json":
        return raw, None
    if f.type in ("number", "amount"):
        if isinstance(raw, bool) or not isinstance(raw, int | float | str):
            return bad("podaj liczbę")
        try:
            num = float(str(raw).replace(",", "."))
        except ValueError:
            return bad("podaj liczbę")
        if num != num or num in (float("inf"), float("-inf")):
            return bad("podaj liczbę")
        if (f.min is not None and num < f.min) or (f.max is not None and num > f.max):
            low = "" if f.min is None else f"od {f.min:g} "
            high = "" if f.max is None else f"do {f.max:g}"
            return bad(f"podaj liczbę {low}{high}".strip())
        return (int(num) if num == int(num) else num), None
    if f.type == "date":
        if not isinstance(raw, str) or parse_date_value(f.date_format, raw) is None:
            return bad(f"podaj datę ({_DATE_HINT[f.date_format]})")
        if (f.min_date and raw < f.min_date) or (f.max_date and raw > f.max_date):
            low = f"od {f.min_date} " if f.min_date else ""
            high = f"do {f.max_date}" if f.max_date else ""
            return bad(f"podaj datę {low}{high}".strip())
        return raw, None
    if f.type == "choice":
        key = f.option_key(raw)
        return (key, None) if key is not None else bad("wybierz jedną z opcji")
    if f.type == "multi":
        picked = [f.option_key(v) for v in raw] if isinstance(raw, list) else []
        if not isinstance(raw, list) or any(k is None for k in picked):
            return bad("wybierz spośród opcji")
        return list(dict.fromkeys(k for k in picked if k is not None)), None
    return bad("nieobsługiwany rodzaj pola")


def validate_values(form: Form, values: dict[str, Any]) -> tuple[dict[str, Any], list[Issue]]:
    """Odpowiedź według formularza: wartości o właściwych typach + lista błędów.
    Nieznane klucze są odrzucane (nie trafiają do wyniku)."""
    clean: dict[str, Any] = {}
    issues: list[Issue] = []
    for f in form.input_fields():
        value, issue = _clean(f, values.get(f.key), f"values.{f.key}")
        if issue:
            issues.append(issue)
        elif value is not None:
            clean[f.key] = value
    return clean, issues


def _cell(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "tak" if value else "nie"
    return str(value)


def table_text(rows: list[dict[str, str]]) -> str:
    """Wiersze tabeli jako tekst „kolumna: wartość” + blok JSON, który kolejne kroki mogą wiązać."""
    if not rows:
        return "brak"
    lines = ["; ".join(f"{k}: {v}" for k, v in row.items()) for row in rows]
    block = json.dumps(rows, ensure_ascii=False)
    numbered = "\n".join(f"  {i}. {ln}" for i, ln in enumerate(lines, 1))
    return f"\n{numbered}\n```abpm-table\n{block}\n```"


def _show(f: FormField, value: Any) -> str:
    if value is None:
        return "—"
    if f.type == "table" and isinstance(value, list):
        return table_text(value)
    if isinstance(value, bool):
        return "tak" if value else "nie"
    if f.type in ("choice", "status"):
        return f.option_label(value)
    if f.type == "file" and isinstance(value, dict):
        return str(value.get("name") or value.get("id"))
    if f.type == "amount":
        return f"{value} {f.unit}".strip()
    if f.type in ("data", "json") or isinstance(value, dict):
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, list):
        return ", ".join(f.option_label(v) if f.type == "multi" else str(v) for v in value)
    return str(value)


def summarize(form: Form, values: dict[str, Any]) -> str:
    """Tekst „Etykieta: wartość” — tak następne kroki (agenci) widzą wynik zadania manualnego."""
    return "\n".join(f"- {f.label}: {_show(f, values.get(f.key))}" for f in form.input_fields())
