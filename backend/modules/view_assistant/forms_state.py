# SPDX-License-Identifier: LicenseRef-ABPM
"""Formularz na ekranie (etap 3): pola, które zgłasza przeglądarka, i wartości, które agent może w nich wpisać.

Wpisanie wykonuje przeglądarka zwykłymi kontrolkami ekranu. Serwer sprawdza wartości z tym, co ekran zgłosił, nigdy
nie przyjmuje pól tajnych i nie dostaje ich wartości.
"""

from __future__ import annotations

import re
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.core.errors import DomainError
from app.core.redaction import redact_text
from modules.view_assistant.lists import Option

#: dłuższa wartość przychodzi ucięta (``cut``) i agent jej nie nadpisuje, bo zgubiłby resztę
MAX_VALUE = 8_000
#: formularze poświadczeń, haseł i kluczy: same nazwy pól
SECRET_PATHS = re.compile(
    r"^/(config/credentials/|account/password|config/users/[^/]+/password|public/password)", re.I
)


def is_secret_path(path: str) -> bool:
    route = path.split("#")[0]
    return bool(SECRET_PATHS.match(route)) or "api_client=" in route or "command=" in route


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class FormField(_Strict):
    key: str = Field(pattern=r"^[a-zA-Z0-9_.:-]{1,80}$")
    label: str = Field(max_length=200)
    type: Literal["text", "choice", "flag", "number", "date", "multi"] = "text"
    value: str | int | float | bool | list[str] | None = None
    options: list[Option] | None = Field(default=None, max_length=200)
    #: lista opcji ucięta: pozostałe wartości sprawdza przeglądarka
    more: bool = False
    secret: bool = False
    required: bool = False
    cut: bool = False
    hint: str = Field(default="", max_length=2000)


class FormState(_Strict):
    fields: list[FormField] = Field(default_factory=list, max_length=100)
    #: ekran zapisuje zmianę od razu (nie ma przycisku „Zapisz” ani szkicu)
    saves: bool = False

    def hidden(self) -> FormState:
        return self.model_copy(
            update={
                "fields": [
                    f.model_copy(update={"secret": True, "value": None}) for f in self.fields
                ]
            }
        )

    def cleaned(self) -> dict[str, Any]:
        """Bez wartości tajnych, sekrety wpisane w zwykłe pole zamaskowane, długie teksty ucięte."""
        out: list[dict[str, Any]] = []
        for field in self.fields:
            data = field.model_dump()
            value = data["value"]
            if field.secret:
                data["value"] = None
            elif isinstance(value, str):
                safe = redact_text(value)
                data["cut"] = field.cut or len(safe) > MAX_VALUE or safe != value
                data["value"] = safe[:MAX_VALUE]
            out.append(data)
        return {"fields": out, "saves": self.saves}


def _option(options: list[dict[str, Any]], text: str) -> str | None:
    found = next((o for o in options if o["value"] == text), None) or next(
        (o for o in options if o["label"].casefold() == text.casefold()), None
    )
    return None if found is None else str(found["value"])


def _value(field: dict[str, Any], raw: Any) -> Any:
    text = "" if raw is None else str(raw)
    options = field.get("options")
    if field["type"] == "multi":
        items = raw if isinstance(raw, list) else [x for x in [text] if x]
        if not options:
            return [str(x)[:200] for x in items][:50]
        found = [_option(options, str(x)) for x in items]
        return None if None in found and not field.get("more") else [x for x in found if x]
    if options:
        match = _option(options, text)
        if match is not None:
            return match
        return text[:200] if field.get("more") else None
    match field["type"]:
        case "flag":
            if isinstance(raw, bool):
                return raw
            return {"true": True, "false": False}.get(text.lower())
        case "number":
            return text if text == "" or re.fullmatch(r"-?\d{1,12}([.,]\d{1,6})?", text) else None
        case "date":
            return text if text == "" or re.fullmatch(r"\d{4}-\d{2}-\d{2}", text) else None
        case _:
            return text if len(text) <= MAX_VALUE else None


def shown(field: dict[str, Any], value: Any) -> Any:
    """Wartość do pokazania człowiekowi: zamiast klucza opcji jej etykieta."""
    labels = {o["value"]: o["label"] for o in field.get("options") or []}
    if isinstance(value, list):
        return [labels.get(str(x), str(x)) for x in value]
    if isinstance(value, bool) or value is None:
        return value
    return labels.get(str(value), str(value))


def changes(state: dict[str, Any], wanted: dict[str, Any]) -> dict[str, Any]:
    """Wartości z ``view_fill`` sprawdzone z polami formularza. Błąd w jednej nie wpisuje żadnej."""
    known = {f["key"]: f for f in state.get("fields") or []}
    out: dict[str, Any] = {}
    for key, raw in wanted.items():
        field = known.get(key)
        if field is None:
            available = ", ".join(k for k, f in known.items() if not f["secret"]) or "brak"
            raise DomainError(
                "view_assistant.unknown_field",
                f"Ten formularz nie ma pola „{key}”. Dostępne: {available}.",
            )
        if field["secret"]:
            raise DomainError(
                "view_assistant.confidential", f"Pole „{field['label']}” wypełnia tylko człowiek."
            )
        if field.get("cut"):
            raise DomainError(
                "view_assistant.cut_field",
                f"Pole „{field['label']}” nie pokazuje Ci całej treści, więc zmienia je tylko człowiek.",
            )
        value = _value(field, raw)
        if value is None:
            raise DomainError(
                "view_assistant.bad_value",
                f"Niepoprawna wartość pola „{field['label']}”. Sprawdź opcje przez view_get.",
            )
        out[key] = value
    return out
