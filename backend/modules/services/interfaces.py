# SPDX-License-Identifier: LicenseRef-ABPM
"""Interfejs obiektu zewnętrznego: operacje zwykłej usługi (REST, SOAP) przypisane do metod, których potrzebuje obiekt
zewnętrzny (lista ze stronami, wyszukiwanie po polach, dodanie, odczyt, zmiana, usunięcie). Usługa z kompletnym interfejsem jest źródłem obiektów jak baza danych.

Metody i tłumaczenie ich na rekordy dostarcza dodatek (``router.object_interface``). To obiekt z metodami:

- ``methods() -> [{"key", "label", "hint", "required", "reads", "skippable", "paged", "filters"}]`` (``label`` i ``hint`` to
  ``{"pl", "en"}``, ``skippable``: wolno powiedzieć, że system tego nie ma, ``paged``: ma strony, ``filters``: ma pola),
- ``problems(interface, operations) -> {metoda albo "key": komunikat}``: czego brakuje w przypisaniu,
- ``suggest(operations) -> [{"name", "methods"}]``: przypisania odgadnięte z adresów operacji,
- ``guess(operation) -> {"paging", "page_arg", "size_arg", "filters"}``: strony i pola odczytane z nazw argumentów,
- ``open(interfaces, operations, call) -> łącznik`` (część dla obiektów zewnętrznych z ``connectors.py``), w którym
  „tabelą” jest interfejs. ``await call(operacja, argumenty) -> (kod HTTP, treść)`` oddaje też odpowiedź 404 i 410,
  a inna nieudana kończy się błędem.

Przypisania leżą w ``Service.settings["interfaces"]``, więc jadą z usługą w paczce.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.core.errors import DomainError
from modules.services import connectors
from modules.services.spec import OperationDef

MAX_INTERFACES = 30
Call = Callable[[str, dict[str, Any]], Awaitable[tuple[int, Any]]]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Filter(_Strict):
    """Warunek, który operacja wyszukiwania umie sprawdzić sama."""

    field: str = Field(
        default="", max_length=200, description="Pole rekordu (puste tylko dla text)."
    )
    op: str = Field(
        default="eq",
        pattern=r"^(eq|ne|contains|gt|gte|lt|lte|text)$",
        description="eq, ne, contains, gt, gte, lt, lte, text (szuka tekstu we wszystkich polach).",
    )
    arg: str = Field(default="", max_length=120, description="Argument operacji z wartością.")


class Binding(_Strict):
    """Operacja w roli metody. Puste pola dodatek ustala sam z opisu operacji i z odpowiedzi."""

    operation: str = Field(default="", max_length=64, description="Nazwa operacji usługi.")
    unsupported: bool = Field(
        default=False,
        description="true: ten system nie ma takiej operacji. Listy nie da się pominąć.",
    )
    key_arg: str = Field(
        default="", max_length=120, description="Argument, który niesie identyfikator rekordu."
    )
    path: str = Field(
        default="",
        max_length=200,
        description="Gdzie w odpowiedzi leżą rekordy, np. data.items. Puste = XBPM znajdzie.",
    )
    body: str = Field(
        default="",
        max_length=200,
        description="Pole treści żądania, w którym leżą wartości rekordu, np. customer. Puste = XBPM ustali.",
    )
    args: dict[str, str | int | float | bool] = Field(
        default_factory=dict, max_length=50, description="Stałe wartości pozostałych argumentów."
    )
    paging: str = Field(
        default="",
        pattern=r"^(none|page|offset|cursor)?$",
        description="Stronicowanie: page, offset, cursor albo none (oddaje wszystko naraz). Puste = z nazw argumentów.",
    )
    page_arg: str = Field(
        default="", max_length=120, description="Argument strony, przesunięcia albo kursora."
    )
    size_arg: str = Field(
        default="", max_length=120, description="Argument liczby rekordów strony."
    )
    filters: list[Filter] = Field(
        default_factory=list, max_length=50, description="Pola, po których operacja wyszukuje."
    )


class ObjectInterface(_Strict):
    name: str = Field(min_length=1, max_length=120, description="Czego to rekordy, np. Klienci.")
    key: str = Field(
        default="", max_length=200, description="Pole rekordu z identyfikatorem, np. id."
    )
    methods: dict[str, Binding] = Field(default_factory=dict, max_length=10)


def port() -> Any | None:
    """Interfejs z włączonego dodatku albo ``None``."""
    for provider in connectors.PROVIDERS:
        found = getattr(provider, "object_interface", lambda: None)()
        if found is not None:
            return found
    return None


def require_port() -> Any:
    found = port()
    if found is None:
        raise DomainError(
            "services.interface_off",
            "Interfejs obiektu zewnętrznego wymaga dodatku Analyst. Włącz go w Ustawieniach, w zakładce Dodatki.",
            status_code=409,
        )
    return found


def possible(fmt: str) -> bool:
    """System z dodatku ma tabele sam z siebie, a broker tylko wysyła."""
    return fmt not in (connectors.FORMAT, "kafka", "rabbitmq")


def _operation_problem(op: OperationDef | None, name: str, reads: bool) -> str | None:
    if op is None:
        return f"Operacji „{name}” już nie ma w usłudze."
    title = op.title or name
    if not op.enabled:
        return f"Operacja „{title}” jest wyłączona."
    if reads and not op.read_only:
        return f"Operacja „{title}” nie jest oznaczona jako „Tylko odczyt”."
    if not reads and op.read_only:
        return f"Operacja „{title}” tylko czyta."
    if op.holds():
        return f"Operacja „{title}” czeka w poczekalni, a obiekt zapisuje od razu."
    return None


def problems(
    found: Any, interface: dict[str, Any], operations: dict[str, OperationDef]
) -> dict[str, str]:
    """Czego brakuje, żeby usługa była źródłem obiektów. Pusty wynik = komplet."""
    out: dict[str, str] = {}
    methods = interface.get("methods") or {}
    for m in found.methods():
        bound = methods.get(m["key"]) or {}
        name = bound.get("operation") or ""
        if name:
            problem = _operation_problem(operations.get(name), name, m["reads"])
            if problem:
                out[m["key"]] = problem
        elif m["required"] and not (bound.get("unsupported") and m["skippable"]):
            out[m["key"]] = "Przypisz operację albo zaznacz, że ten system jej nie ma."
            if not m["skippable"]:
                out[m["key"]] = "Przypisz operację."
    raw = {k: v.model_dump(by_alias=True) for k, v in operations.items()}
    return {**found.problems(interface, raw), **out}


def ready(interfaces: list[dict[str, Any]], operations: dict[str, OperationDef]) -> list[Any]:
    """Interfejsy z kompletem metod. Bez dodatku żaden."""
    found = port()
    return [i for i in interfaces if not problems(found, i, operations)] if found else []
