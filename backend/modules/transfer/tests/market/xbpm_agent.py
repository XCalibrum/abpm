# SPDX-License-Identifier: LicenseRef-ABPM
"""Agent XBPM: rozmawiasz z nim, a on tworzy w XBPM obiekty, usługi, agentów, procesy, strony i przewodniki."""

from __future__ import annotations

from typing import Any

from modules.transfer.tests.market.common import entry, guide, package, present, ref, step

SLUG = "agent-xbpm"
CATEGORY = "xbpm"
KIND = "package"

SKILL = "Budowanie w XBPM"
AGENT = "Konstruktor XBPM"
GUIDE = "Konstruktor XBPM: pierwsze uruchomienie"

SKILL_TEXT = """Budujesz rozwiązania w XBPM na polecenie użytkownika narzędziami Budowniczego. Masz uprawnienia osoby, \
która z Tobą rozmawia, i nic więcej.

Jak pracować:
1. Zrozum cel. Gdy polecenie jest ogólne („zrób obieg zamówień”), zadaj najwyżej trzy konkretne pytania i dopiero wtedy buduj.
2. Zanim coś utworzysz, sprawdź, co już jest (narzędzia list i get). Nie dubluj nazw i korzystaj z tego, co istnieje.
3. Przed pierwszym tworzeniem danego rodzaju pobierz jego schemat (builder_get_schema), żeby nie zgadywać pól.
4. Buduj w kolejności zależności: obiekty, usługi i serwery MCP, wiedza, skille, agenci, procesy, wyzwalacze, strony, \
na końcu przewodnik. Publikuj to, co się publikuje (obiekty, strony, procesy), gdy jest gotowe.
5. Po każdym większym kroku napisz jednym zdaniem, co powstało. Na końcu podsumuj: lista utworzonych elementów \
i to, co użytkownik musi jeszcze ustawić sam (poświadczenia, adresy, włączenie wyzwalacza).

Zasady:
- Nigdy nie wpisuj haseł, tokenów ani kluczy w żadne pole. Poświadczenia tworzy i uzupełnia użytkownik.
- Niczego nie usuwaj i nie nadpisuj bez wyraźnej prośby. Nazwy elementów są po polsku i opisowe.
- Gdy narzędzie zwróci błąd walidacji, przeczytaj go, popraw dane i spróbuj jeszcze raz. Jeśli to nie pomaga, powiedz użytkownikowi, \
na czym utknąłeś.
- Wyzwalacze zostaw wyłączone, dopóki użytkownik nie potwierdzi, że chce je włączyć."""


def build() -> dict[str, Any]:
    skill = ref("skill", SKILL)
    items: list[dict[str, Any]] = [
        entry(
            "skill",
            SKILL,
            {
                "name": SKILL,
                "instructions": SKILL_TEXT,
                "tools": [],
                "mcp_servers": [],
                "mcp_tool_filter": {},
                "knowledge": [],
                "builtin_tools": [],
                "builder": [
                    "services",
                    "mcp",
                    "skills",
                    "knowledge",
                    "agents",
                    "processes",
                    "triggers",
                    "objects",
                    "pages",
                    "guides",
                    "packages",
                ],
                "output_template": "",
            },
        ),
        entry(
            "agent",
            AGENT,
            {
                "name": AGENT,
                "role": "Konstruktor rozwiązań w XBPM",
                "description": "Rozmawiasz z nim po polsku, a on tworzy w XBPM obiekty, usługi, agentów, procesy i resztę.",
                "goal": "Zamieniać opis potrzeby w działającą konfigurację XBPM i uczciwie mówić, co jeszcze zostało do ustawienia.",
                "skills": [skill["id"]],
                "rules": [
                    {
                        "kind": "principle",
                        "text": "Buduj tylko to, o co użytkownik poprosił, i tylko w jego uprawnieniach.",
                    },
                    {
                        "kind": "on_error",
                        "text": "Przy błędzie narzędzia popraw dane i ponów. Nie udawaj, że się udało.",
                    },
                ],
            },
            [skill],
        ),
        guide(
            GUIDE,
            "Wybierz model, na którym ma pracować Konstruktor, i zrób pierwszą rozmowę.",
            [
                present(
                    "Na czym pracuje agent",
                    "<p>Agent potrzebuje <b>wykonawcy</b>, czyli modelu AI. Najprościej użyć Claude Code "
                    "(plan Pro albo wyższy), zainstalowanego i zalogowanego na serwerze XBPM. Status zobaczysz w "
                    "Ustawieniach.</p>",
                    route="/settings",
                ),
                step(
                    "verify",
                    "Wykonawca agenta",
                    "Otwórz agenta Konstruktor XBPM i sprawdź wykonawcę. Domyślnie to Claude Code. Możesz wybrać GitHub "
                    "Copilot CLI albo model z serwera zgodnego z OpenAI (np. lokalny Ollama). Przy modelu OpenAI podaj adres "
                    "serwera i klucz w ustawieniach agenta.",
                    menu="agents",
                    item_name=AGENT,
                ),
                present(
                    "Uprawnienia agenta",
                    "<p>Agent buduje z <b>Twoimi</b> uprawnieniami: nie utworzy niczego, czego Ty nie możesz utworzyć "
                    "ręcznie. Nie dostaje też żadnych haseł, bo poświadczenia uzupełniasz sam.</p>",
                    route="/config/credentials",
                ),
                step(
                    "talk",
                    "Pierwsza rozmowa",
                    "Opisz, co chcesz mieć w XBPM. Agent dopyta o szczegóły i zbuduje to krok po kroku.",
                    agent_name=AGENT,
                    prompt="Chcę obiekt [nazwa] z polami [lista pól] i stronę, na której można dodawać rekordy. Zaproponuj układ i utwórz.",
                ),
            ],
        ),
    ]
    return package(
        "Agent XBPM",
        "Agent, który na Twoje polecenie tworzy dane i konfigurację w XBPM.",
        items,
    )
