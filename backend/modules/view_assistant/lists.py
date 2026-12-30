# SPDX-License-Identifier: LicenseRef-ABPM
"""Listy na ekranie (etap 2): jak przeglądarka opisuje listę i jakie zmiany agent może na niej zlecić.

Ustawienia zmieniają wyłącznie widok. Przeglądarka sprawdza je jeszcze raz i tylko ona je wykonuje, z prawami
człowieka. Nazwy elementów listy to dane, a nie polecenia.
"""

from __future__ import annotations

import re
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.core import listing
from app.core.errors import DomainError


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Option(_Strict):
    value: str = Field(max_length=300)
    label: str = Field(max_length=200)


class Param(_Strict):
    key: str = Field(pattern=r"^[a-zA-Z0-9_]{1,40}$")
    label: str = Field(max_length=200)
    type: Literal["text", "choice", "flag", "number", "date"]
    value: str | int | float | bool
    #: kilka wartości naraz, rozdzielone „|”
    multi: bool = False
    options: list[Option] | None = Field(default=None, max_length=200)
    #: lista opcji ucięta: pozostałe wartości sprawdza przeglądarka
    more: bool = False
    hint: str = Field(default="", max_length=2000)


class Item(_Strict):
    id: str = Field(max_length=200)
    name: str = Field(max_length=200)


class ListState(_Strict):
    params: list[Param] = Field(default_factory=list, max_length=40)
    total: int | None = None
    items: list[Item] = Field(default_factory=list, max_length=50)
    open: str = Field(default="", max_length=200)
    #: treść widocznych sekcji ekranu (ustawienia, strona dla oglądającego): to, co widzi człowiek, bez haseł
    outline: str = Field(default="", max_length=20_000)


def _value(param: dict[str, Any], raw: Any) -> str | int | bool | None:
    multi = bool(param.get("multi"))
    if isinstance(raw, list) and multi:
        raw = listing.VALUE_SEP.join(str(x) for x in raw)
    text = "" if raw is None else str(raw)
    options = param.get("options")
    if options and multi and text:
        single = {**param, "multi": False}
        if (whole := _value(single, text)) is not None and not param.get("more"):
            return whole
        sep = listing.VALUE_SEP if listing.VALUE_SEP in text else ","
        parts = [_value(single, x.strip()) for x in text.split(sep) if x.strip()]
        if not parts or any(x is None for x in parts):
            return None
        return listing.VALUE_SEP.join(str(x) for x in parts)
    if options:
        needle = text.casefold()
        found = next((o for o in options if o["value"] == text), None) or next(
            (o for o in options if o["label"].casefold() == needle), None
        )
        if found is not None:
            return str(found["value"])
        return text[:200] if param.get("more") else None
    match param["type"]:
        case "flag":
            if isinstance(raw, bool):
                return raw
            return {"true": True, "false": False}.get(text.lower())
        case "number":
            return int(text) if re.fullmatch(r"[1-9]\d{0,6}", text) else None
        case "date":
            return text if text == "" or re.fullmatch(r"\d{4}-\d{2}-\d{2}", text) else None
        case _:
            return text[: 2000 if multi else 200]


def changes(state: dict[str, Any], args: dict[str, Any]) -> dict[str, Any]:
    """Zmiany z wywołania ``view_set`` sprawdzone z tym, co lista zgłosiła. Ustawienia można podać w ``params``
    albo wprost (``search``, ``page``…)."""
    known = {p["key"]: p for p in state.get("params") or []}
    nested = args.get("params")
    wanted = {k: v for k, v in args.items() if k != "params"}
    wanted.update(nested if isinstance(nested, dict) else {})
    if not wanted:
        raise DomainError("view_assistant.nothing", "Nie podano żadnej zmiany widoku.")
    out: dict[str, Any] = {}
    for key, raw in wanted.items():
        if key not in known:
            available = ", ".join(known) or "brak"
            raise DomainError(
                "view_assistant.unknown_param",
                f"Ta lista nie ma ustawienia „{key}”. Dostępne: {available}.",
            )
        value = _value(known[key], raw)
        if value is None:
            raise DomainError(
                "view_assistant.bad_value",
                f"Niepoprawna wartość ustawienia „{key}”. Sprawdź opcje przez view_get.",
            )
        out[key] = value
    return out


def brief(state: dict[str, Any]) -> dict[str, Any]:
    """Stan listy do opisu ekranu w wiadomości: same ustawione wartości i nazwy ustawień. Opcje i pozycje agent
    czyta narzędziem ``view_get``, żeby treść danych nie trafiała do poleceń systemowych."""
    params = state.get("params") or []
    return {
        "params": {p["key"]: p["value"] for p in params if p["value"] not in ("", False)},
        "settings": [p["key"] for p in params],
        "total": state.get("total"),
    }
