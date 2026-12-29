# SPDX-License-Identifier: LicenseRef-ABPM
"""Agent od stylów: opis wyglądu słowami zamienia w CSS. Systemowy (bez narzędzi), wykonawcę, model i wysiłek
ustawia się w Ustawieniach (Modele AI). Odpowiedź to niezaufane wejście: przechodzi przez ``pages.style``."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, Any

from pydantic import BaseModel, Field

from app.core.errors import DomainError
from modules.pages import style

if TYPE_CHECKING:
    from modules.runtime import RunManager

CALL_KIND = "page_style"
TIMEOUT = 180.0
_FENCE = re.compile(r"```(?:css)?[ \t]*\n(.*?)```", re.DOTALL | re.IGNORECASE)

SYSTEM = """Jesteś agentem od stylów stron w XBPM. Dostajesz opis wyglądu od osoby, która nie zna CSS, oraz obecne
style. Odpowiadasz WYŁĄCZNIE jednym blokiem ```css z CAŁYM arkuszem po zmianie (obecne style z poprawkami), bez
żadnych wyjaśnień.

Za co można chwycić (tylko to, co jest w kontenerze strony):
- body albo .xpage: cała strona (tło, czcionka, kolor tekstu)
- .xp-menu, .xp-menu-link, .xp-menu-link[aria-current="page"]: menu podstron
- .xp-section, .xp-section-title, .xp-column: sekcje i kolumny
- .xp-block: każdy element strony, z atrybutami data-type (np. .xp-block[data-type="kpi"]) i data-id
- .xp-card, .xp-card header, .xp-card h2: karta elementu i jej nagłówek
- .xp-button: przycisk strony; button, input, textarea: pozostałe kontrolki
- .xp-kpi-value: liczba na karcie wartości
- .xp-table, .xp-table th, .xp-table td: tabela
- .xp-tile: kafelek galerii i karta tablicy kanban, .xp-kanban-column: kolumna tablicy
- .xp-slot: wolny termin kalendarza, .xp-form: formularz
- wizytówka: .xp-nav (menu), .xp-hero i .xp-hero-title (baner), .xp-eyebrow (nadtytuł), .xp-feature (kafel),
  .xp-faq (pytania), .xp-footer (stopka), .xp-bg-soft, .xp-bg-accent, .xp-bg-dark, .xp-bg-gradient (tła sekcji)

Zasady:
1. Strona musi być czytelna w jasnym i ciemnym motywie. Używaj kolorów motywu: rgb(var(--bg)), rgb(var(--surface)),
   rgb(var(--raised)), rgb(var(--border)), rgb(var(--text)), rgb(var(--muted)), rgb(var(--accent)) (z przezroczystością:
   rgb(var(--accent) / 0.2)). Gdy dajesz własne kolory, ustaw razem tło i tekst i dodaj wariant ciemny regułą
   zaczynającą się od .dark (np. .dark .xp-card { ... }).
2. Zachowaj kontrast co najmniej 4.5 do 1 i widoczny fokus. Na telefonie nic nie może wychodzić w bok.
3. Niedozwolone (zostanie usunięte): @import, @font-face, url(), position fixed i sticky, z-index powyżej 100.
   Czcionki tylko systemowe. Gradienty, cienie, zaokrąglenia, przejścia, @keyframes i @media są dozwolone.
"""


class StyleElement(BaseModel):
    id: str = Field(max_length=40)
    type: str = Field(max_length=20)
    title: str = Field(default="", max_length=160)


class GenerateIn(BaseModel):
    prompt: str = Field(min_length=1, max_length=2000)
    css: str = Field(default="", max_length=style.MAX_CSS)
    elements: list[StyleElement] = Field(default_factory=list, max_length=30)


def build_prompt(body: GenerateIn) -> str:
    elements = "\n".join(
        f'- data-id="{e.id}" data-type="{e.type}" {e.title}'.rstrip()
        for e in body.elements
        if e.type != "style"
    )
    return (
        f"Elementy strony:\n{elements or '(brak)'}\n\n"
        f"Obecne style:\n```css\n{body.css}\n```\n\n"
        f"Czego chce użytkownik:\n{body.prompt}"
    )


def read_answer(answer: str) -> style.Cleaned:
    """CSS z odpowiedzi modelu, oczyszczony. Błąd dla człowieka, gdy nie ma w niej stylów."""
    found = _FENCE.search(answer)
    try:
        out = style.clean(found.group(1) if found else answer)
    except ValueError:
        raise DomainError(
            "pages.style_too_big", "Agent przygotował za duże style. Poproś o coś prostszego."
        ) from None
    if not out.css:
        raise DomainError(
            "pages.style_empty",
            "Agent nie przygotował stylów. Opisz wygląd inaczej i spróbuj znów.",
        )
    return out


async def generate(runs: RunManager, owner_id: str, body: GenerateIn) -> dict[str, Any]:
    answer = await runs.complete(
        build_prompt(body),
        system=SYSTEM,
        timeout=TIMEOUT,
        purpose="style",
        kind=CALL_KIND,
        owner_id=owner_id,
    )
    if not answer:
        raise DomainError(
            "pages.style_failed",
            "Agent od stylów nie odpowiedział. Sprawdź jego model w Ustawieniach (Modele AI).",
        )
    out = read_answer(answer)
    return {"css": out.css, "dropped": out.dropped}
