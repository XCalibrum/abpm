# SPDX-License-Identifier: LicenseRef-ABPM
"""Notowania NBP: kursy walut w tabeli, w wyniku zadania i w e-mailu, codziennie o stałej porze."""

from __future__ import annotations

from typing import Any

from modules.transfer.tests.market.common import (
    entry,
    guide,
    package,
    present,
    ref,
    step,
)

SLUG = "notowania-nbp"
CATEGORY = "finance"
KIND = "package"
EVENT = "nbp-kursy-dzienne"

SERVICE = "NBP: tabela kursów A"
SKILL = "Tabela kursów walut i e-mail"
AGENT = "Analityk kursów NBP"
PROCESS = "Kursy NBP"
TRIGGER = "NBP w dni robocze o 12:35"
GUIDE = "Uruchom kursy NBP"

SKILL_TEXT = """Dostajesz odpowiedź API NBP z tabelą kursów średnich A (w wynikach wcześniejszych kroków: lista z polami \
table, no, effectiveDate i rates, a w rates pola currency, code i mid). Zamień ją na czytelną tabelę i wyślij e-mailem.

1. Zbuduj tabelę w Markdownie z kolumnami: Kod, Waluta, Kurs średni (PLN). Posortuj po kodzie waluty. Kurs podaj z dokładnością \
z odpowiedzi NBP, z przecinkiem dziesiętnym. Nad tabelą napisz jedno zdanie: „Tabela A NBP nr <no> z dnia <effectiveDate>”.
2. Wyślij e-mail narzędziem send_email na adres z parametru wejściowego „Adres e-mail odbiorcy”. Temat: „Kursy NBP z <effectiveDate>”. \
Treść jako HTML (html=true): ta sama tabela jako <table> z nagłówkiem, obramowaniem komórek i wyrównaniem kursów do prawej, \
a pod nią zdanie o źródle: tabela A Narodowego Banku Polskiego.
3. Jako odpowiedź zwróć tabelę w Markdownie i jedną linię na końcu: „Wysłano na <adres>” albo, gdy wysyłka się nie udała, \
„Nie wysłano: <powód>”.

Zasady: nie zmyślaj kursów, używaj tylko danych z odpowiedzi NBP. Jeśli odpowiedzi nie ma albo jest pusta, napisz o tym \
i nie wysyłaj e-maila. Pisz po polsku."""

TASK_TEXT = (
    "Zbuduj tabelę kursów z odpowiedzi NBP z poprzedniego kroku i wyślij ją e-mailem na adres z parametru "
    "„Adres e-mail odbiorcy”, zgodnie ze skillem. Wynikiem zadania ma być czytelna tabela."
)

MOCK = {
    "name": "Przykładowa tabela",
    "status": 200,
    "body": [
        {
            "table": "A",
            "no": "245/A/NBP/2026",
            "effectiveDate": "2026-12-17",
            "rates": [
                {"currency": "dolar amerykański", "code": "USD", "mid": 3.6123},
                {"currency": "euro", "code": "EUR", "mid": 4.2711},
                {"currency": "frank szwajcarski", "code": "CHF", "mid": 4.5902},
                {"currency": "funt szterling", "code": "GBP", "mid": 4.9034},
                {"currency": "korona czeska", "code": "CZK", "mid": 0.1759},
            ],
        }
    ],
}


def build() -> dict[str, Any]:
    service = ref("service", SERVICE)
    skill = ref("skill", SKILL)
    agent = ref("agent", AGENT)
    items: list[dict[str, Any]] = [
        entry(
            "service",
            SERVICE,
            {
                "name": SERVICE,
                "base_url": "https://api.nbp.pl",
                "source_format": "manual",
                "credential_id": None,
                "operations": {
                    "table_a": {
                        "title": "Aktualna tabela A (kursy średnie)",
                        "description": "Publiczne API NBP, bez klucza. Zwraca ostatnio opublikowaną tabelę kursów średnich.",
                        "method": "GET",
                        "path": "/api/exchangerates/tables/A/",
                        "params": [{"name": "format", "location": "query", "required": False}],
                        "mock_examples": [MOCK],
                    }
                },
            },
        ),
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
                "builtin_tools": ["mail"],
                "builder": [],
                "output_template": "",
            },
        ),
        entry(
            "agent",
            AGENT,
            {
                "name": AGENT,
                "role": "Analityk kursów walut",
                "description": "Zamienia dane NBP w czytelną tabelę i wysyła ją e-mailem.",
                "goal": "Dostarczyć kursy walut z NBP w tabeli, bez błędów i bez dopisywania własnych liczb.",
                "skills": [skill["id"]],
                "rules": [
                    {"kind": "principle", "text": "Używaj wyłącznie liczb z odpowiedzi NBP."},
                    {
                        "kind": "on_error",
                        "text": "Gdy wysyłka e-maila się nie uda, napisz dokładny powód zamiast udawać, że wysłano.",
                    },
                ],
            },
            [skill],
        ),
        entry(
            "process",
            PROCESS,
            {
                "name": PROCESS,
                "description": "Pobiera tabelę kursów A z NBP, pokazuje ją w wyniku zadania i wysyła e-mailem.",
                "pools": [
                    {"id": "analityk", "name": AGENT, "agent_id": agent["id"]},
                    {"id": "system", "name": "System", "system": True},
                ],
                "inputs": {
                    "sections": [
                        {
                            "fields": [
                                {
                                    "key": "adres_email",
                                    "label": "Adres e-mail odbiorcy",
                                    "type": "text",
                                    "required": True,
                                }
                            ]
                        }
                    ]
                },
                "steps": [
                    {
                        "id": "pobierz",
                        "pool": "system",
                        "kind": "service_call",
                        "title": "Pobierz kursy z NBP",
                        "service_id": service["id"],
                        "service_operation": "table_a",
                        "call_params": {"format": "const:json"},
                    },
                    {
                        "id": "raport",
                        "pool": "analityk",
                        "kind": "task",
                        "title": "Tabela kursów i e-mail",
                        "instructions": TASK_TEXT,
                    },
                    {"id": "koniec", "pool": "analityk", "kind": "end", "title": "Koniec"},
                ],
                "edges": [
                    {"id": "e1", "source": "pobierz", "target": "raport"},
                    {"id": "e2", "source": "raport", "target": "koniec"},
                ],
                "start": "pobierz",
                "trigger": {
                    "kind": "event",
                    "event": EVENT,
                    "params": {"adres_email": "ty@twojafirma.pl"},
                },
            },
            [agent, service],
        ),
        entry(
            "trigger",
            TRIGGER,
            {
                "name": TRIGGER,
                "kind": "schedule",
                "event_name": EVENT,
                "config": {"cron": "35 12 * * 1-5"},
            },
        ),
        guide(
            GUIDE,
            "Skonfiguruj wysyłkę e-mail, wybierz odbiorcę i włącz codzienne kursy NBP.",
            [
                present(
                    "Wysyłka e-mail",
                    "<p>Agent wysyła tabelę przez konto pocztowe XBPM, więc zacznij od niego. "
                    "Wejdź w <b>Ustawienia, zakładka Poczta</b> i uzupełnij serwer SMTP, "
                    "dane logowania oraz adres nadawcy. Zapisz i wyślij wiadomość próbną.</p>",
                    route="/settings",
                ),
                step(
                    "verify",
                    "Wybierz odbiorcę w procesie",
                    "Otwórz proces i w bloczku startowym „Zdarzenie” zamień ty@twojafirma.pl na adres, "
                    "na który mają przychodzić kursy. Zapisz i opublikuj proces.",
                    menu="processes",
                    item_name=PROCESS,
                ),
                step(
                    "talk",
                    "Próba na żywo",
                    "Sprawdź agenta, zanim włączysz harmonogram. Powinien pokazać tabelę i wysłać ją na wskazany adres.",
                    agent_name=AGENT,
                    prompt="Pobierz aktualną tabelę kursów A z NBP, pokaż ją w tabeli i wyślij na adres [twój adres e-mail].",
                ),
                step(
                    "verify",
                    "Włącz wyzwalacz",
                    "Wyzwalacz uruchamia proces w dni robocze o 12:35, gdy NBP ma już opublikowaną tabelę. "
                    "Zmień godzinę, jeśli wolisz inną, i włącz go.",
                    menu="triggers",
                    item_name=TRIGGER,
                ),
            ],
        ),
    ]
    return package(
        "Notowania NBP",
        "Kursy walut z NBP w czytelnej tabeli, w wyniku zadania i w e-mailu, codziennie o stałej porze.",
        items,
    )
