# SPDX-License-Identifier: LicenseRef-ABPM
"""Przewodnik po aplikacji (PL i EN): jedna pozycja menu na krok, ośmiornica tłumaczy, do czego służy ekran."""

from __future__ import annotations

from typing import Any

from modules.transfer.tests.market.common import entry, present

SLUG_PL = "przewodnik-po-xbpm"
SLUG_EN = "xbpm-tour"
CATEGORY = "guides"
KIND = "guide"

#: (adres ekranu, tytuł PL, tekst PL, tytuł EN, tekst EN)
SCREENS: list[tuple[str, str, str, str, str]] = [
    (
        "/processes",
        "Procesy",
        "Tu układasz pracę z bloczków: kroki agentów, zadania dla ludzi, bramki, wywołania usług i zapisy do obiektów. "
        "Opublikowany proces uruchomisz ręcznie, z rozmowy, wyzwalaczem albo formularzem.",
        "Processes",
        "Here you lay out work from blocks: agent steps, tasks for people, gates, service calls and writes to objects. "
        "A published process can be started by hand, from a chat, by a trigger or by a form.",
    ),
    (
        "/agents",
        "Agenci",
        "Agent to karta z robotem: rola, cel, zasady i skille. Możesz z nim rozmawiać i dawać mu pracę w procesach. "
        "Każda zmiana zapisuje się jako wersja.",
        "Agents",
        "An agent is a card with a robot: role, goal, rules and skills. You can chat with it and give it work in processes. "
        "Every change is saved as a version.",
    ),
    (
        "/tasks",
        "Zadania",
        "Tu czeka praca człowieka z procesów: formularze do wypełnienia, akceptacje i podglądy. "
        "Widzisz tylko zadania przypisane do Ciebie albo Twoich grup.",
        "Tasks",
        "People’s work from processes waits here: forms to fill in, approvals and previews. "
        "You only see tasks assigned to you or your groups.",
    ),
    (
        "/forms",
        "Szablony",
        "Gotowe formularze do wielokrotnego użycia: raz je układasz i wstawiasz w krokach procesów albo na stronach.",
        "Templates",
        "Ready forms for reuse: you lay one out once and place it in process steps or on pages.",
    ),
    (
        "/pages",
        "Strony",
        "Strony robocze dla użytkowników: dane z obiektów, listy, formularze i przyciski w jednym miejscu, bez wchodzenia w konfigurację.",
        "Pages",
        "Workspaces for users: object data, lists, forms and buttons in one place, without opening the configuration.",
    ),
    (
        "/guides",
        "Przewodniki",
        "Przewodnik prowadzi krok po kroku przez konfigurację albo pracę. W trzeciej kolumnie widzisz kroki, a część z nich zaznacza się sama, "
        "gdy zrobisz to, o co prosi krok.",
        "Guides",
        "A guide leads you step by step through setup or work. You see the steps in the third column, and some of them tick themselves "
        "once you do what the step asks.",
    ),
    (
        "/runs",
        "Przebiegi",
        "Historia uruchomień procesów: status, kroki, wyniki i błędy każdego przebiegu. Stąd sprawdzisz, co się stało i dlaczego.",
        "Runs",
        "The history of process runs: status, steps, results and errors of every run. This is where you check what happened and why.",
    ),
    (
        "/log",
        "Dziennik na żywo",
        "Strumień zdarzeń z systemu na bieżąco: uruchomienia, kroki i błędy w chwili, gdy się dzieją.",
        "Live log",
        "A live stream of system events: runs, steps and errors as they happen.",
    ),
    (
        "/config/skills",
        "Skille",
        "Skill to umiejętność agenta: instrukcje plus narzędzia, serwery MCP i wiedza. Raz opisany skill dodajesz wielu agentom.",
        "Skills",
        "A skill is an agent’s ability: instructions plus tools, MCP servers and knowledge. You describe a skill once and add it to many agents.",
    ),
    (
        "/config/knowledge",
        "Wiedza",
        "Źródła, z których agent czerpie: katalogi na dysku, adresy, repozytoria i teksty. Aplikacja sprawdza zmiany i trzyma indeks do szukania.",
        "Knowledge",
        "Sources an agent draws on: directories on disk, addresses, repositories and texts. The application checks for changes and keeps a search index.",
    ),
    (
        "/config/services",
        "Usługi zewnętrzne",
        "Systemy, z którymi rozmawia XBPM przez REST, SOAP albo brokery. Każda operacja usługi jest od razu narzędziem MCP dla agentów. "
        "Można je zaimportować z OpenAPI lub WSDL i przetestować.",
        "External services",
        "Systems XBPM talks to over REST, SOAP or brokers. Every service operation is at once an MCP tool for agents. "
        "You can import them from OpenAPI or WSDL and test them.",
    ),
    (
        "/config/credentials",
        "Poświadczenia",
        "Sejf na hasła, tokeny i klucze. Sekrety są szyfrowane i nigdy nie wracają do przeglądarki. Usługi i serwery MCP wskazują poświadczenie, "
        "a XBPM dokłada je do zapytania.",
        "Credentials",
        "A vault for passwords, tokens and keys. Secrets are encrypted and never go back to the browser. Services and MCP servers point at a credential, "
        "and XBPM adds it to the request.",
    ),
    (
        "/config/mcp",
        "MCP",
        "Zewnętrzne serwery MCP, których narzędzia dostają agenci. Dodajesz je adresem albo poleceniem, a XBPM wykrywa dostępne narzędzia.",
        "MCP",
        "External MCP servers whose tools agents receive. You add them by address or command, and XBPM discovers the available tools.",
    ),
    (
        "/config/triggers",
        "Usługi wyzwalające",
        "To, co uruchamia procesy bez człowieka: webhook, SOAP, Kafka, RabbitMQ, harmonogram cron i formularze. Widzisz też dziennik zdarzeń i możesz je ponowić.",
        "Trigger services",
        "What starts processes without a person: webhooks, SOAP, Kafka, RabbitMQ, a cron schedule and forms. You also see the event log and can replay events.",
    ),
    (
        "/config/pages",
        "Edycja stron",
        "Edytor stron z komponentów: listy i formularze obiektów, teksty, przyciski. Tu powstają widoki z menu „Strony”.",
        "Page editing",
        "The page editor built from components: object lists and forms, texts and buttons. This is where the views from the “Pages” menu are made.",
    ),
    (
        "/config/objects",
        "Obiekty",
        "Własne tabele danych: pola, widoki, powiązane listy i rekordy. Procesy zapisują i czytają z nich dane, a agenci mogą w nich szukać.",
        "Objects",
        "Your own data tables: fields, views, related lists and records. Processes write and read data there, and agents can search it.",
    ),
    (
        "/config/sharing",
        "Współdzielenie",
        "Paczki do przenoszenia konfiguracji między instalacjami: wybierasz elementy, a XBPM dołącza zależności. "
        "Tu też importujesz paczki, na przykład z Free MarketPlace.",
        "Sharing",
        "Packages for moving configuration between installations: you pick items and XBPM adds their dependencies. "
        "This is also where you import packages, for example from the Free MarketPlace.",
    ),
    (
        "/settings",
        "Ustawienia",
        "Ustawienia systemu: wykonawcy agentów, domyślne modele, poczta, wygląd, limity i kopie. Każde ustawienie leży w zakładce tego, czego dotyczy.",
        "Settings",
        "System settings: agent runners, default models, mail, appearance, limits and backups. Each setting sits on the tab of what it concerns.",
    ),
    (
        "/config/users",
        "Użytkownicy i grupy",
        "Konta, grupy i uprawnienia. Dostęp do elementów nadajesz osobom i grupom, a każdy widzi w menu tylko to, do czego ma prawo.",
        "Users and groups",
        "Accounts, groups and permissions. You grant access to items to people and groups, and everyone sees in the menu only what they may use.",
    ),
]


def build(lang: str) -> dict[str, Any]:
    pl = lang == "pl"
    name = "Przewodnik po XBPM" if pl else "XBPM tour"
    steps = [
        present(
            "Witaj w XBPM" if pl else "Welcome to XBPM",
            "<p>Przejdziemy po wszystkich zakładkach menu. Przy każdej ośmiornica powie, do czego służy. "
            "Kliknij krok w kolumnie po prawej, a przeniosę Cię na ekran. Dymek zamkniesz „x” albo „Rozumiem”.</p>"
            if pl
            else "<p>We will visit every tab of the menu. At each one the octopus will tell you what it is for. "
            "Click a step in the column on the right and I will take you to the screen. Close the bubble with “x” or “Got it”.</p>",
        )
    ]
    for route, title_pl, text_pl, title_en, text_en in SCREENS:
        steps.append(
            present(
                title_pl if pl else title_en, f"<p>{text_pl if pl else text_en}</p>", route=route
            )
        )
    description = (
        "Po kolei przez każdą zakładkę aplikacji: po co jest i co tam zrobisz."
        if pl
        else "Through every tab of the application in turn: what it is for and what you can do there."
    )
    return entry("guide", name, {"name": name, "description": description, "steps": steps})["file"]
