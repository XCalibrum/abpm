# SPDX-License-Identifier: LicenseRef-ABPM
"""Paczka developerska: zadania z Jiry same trafiają do kodu i kończą się merge requestem na GitHubie."""

from __future__ import annotations

from typing import Any

from modules.transfer.tests.market.common import (
    credential,
    entry,
    guide,
    package,
    present,
    ref,
    step,
    uid,
)

SLUG = "paczka-developerska"
CATEGORY = "dev"
KIND = "package"
EVENT = "jira-nowe-zadania"
JQL = 'project = TWOJ_KLUCZ AND statusCategory = "To Do" ORDER BY created ASC'

JIRA_MCP_CRED = "Jira MCP (token)"
GITHUB_MCP_CRED = "GitHub MCP (token)"
JIRA_REST_CRED = "Jira REST (e-mail i token API)"
JIRA_MCP = "Jira (Atlassian MCP)"
GITHUB_MCP = "GitHub (Copilot MCP)"
REPO = "Repozytorium projektu"
SERVICE = "Jira REST: następne zadanie"
SKILL = "Zadanie z Jiry do merge requesta"
AGENT = "Senior developer"
OBJECT = "Zadanie developerskie"
PROCESS = "Zadania z Jiry"
TRIGGER = "Jira co 5 minut"
GUIDE = "Uruchom pracę developera"

SKILL_TEXT = """Pracujesz na lokalnym repozytorium Git ze źródła wiedzy „Repozytorium projektu” (katalog na dysku) \
i masz dostęp do Jiry i GitHuba przez serwery MCP. Twoim zadaniem jest zrobić jedno zgłoszenie z Jiry od początku \
do merge requesta.

Kolejność pracy:
1. Ustal zgłoszenie. Klucz (np. ABC-123) jest w poleceniu albo w wynikach wcześniejszych kroków (odpowiedź Jiry). \
Przez MCP Jiry pobierz pełny opis, kryteria akceptacji i komentarze.
2. Przenieś zgłoszenie do statusu „In Progress” albo jego odpowiednika, żeby nikt inny go nie podjął.
3. W katalogu repozytorium sprawdź, czy drzewo robocze jest czyste (git status). Jeśli nie jest, przerwij i opisz problem.
4. Odbij się od aktualnego main: git checkout main, git pull, git checkout -b feature/<KLUCZ>, na przykład feature/ABC-123.
5. Zaimplementuj zadanie. Najpierw przeczytaj kod, który zmieniasz, i trzymaj się konwencji projektu. Zmieniaj tylko to, \
co jest potrzebne do zadania.
6. Uruchom testy i linter projektu (poszukaj ich w README, package.json, pyproject.toml, Makefile). Napraw to, co zepsułeś. \
Dla nowej logiki dopisz testy.
7. Zrób commit ze wszystkimi zmianami. Wiadomość: „<KLUCZ>: krótki opis zmiany”.
8. Wypchnij gałąź: git push -u origin feature/<KLUCZ>. Właściciela i nazwę repozytorium weź z git remote get-url origin.
9. Przez MCP GitHuba wystaw merge request (pull request) z gałęzi feature/<KLUCZ> do main. Tytuł: „<KLUCZ> tytuł zgłoszenia”. \
W opisie: co i dlaczego zmieniono, jak to sprawdzić, jakie testy przeszły, link do zgłoszenia.
10. Dodaj w Jirze komentarz z linkiem do merge requesta i przenieś zgłoszenie do „In Review” albo odpowiednika.
11. Zakończ krótkim podsumowaniem: klucz, gałąź, link do merge requesta, co zrobiono i jak, wynik testów.

Zasady, od których nie ma wyjątków:
- Nigdy nie pracuj bezpośrednio na main i nigdy nie używaj force-push.
- Nie commituj haseł, tokenów ani kluczy. Jeśli zadanie wymaga sekretu, użyj zmiennej środowiskowej albo konfiguracji.
- Jeśli zadanie jest niejasne albo sprzeczne z kodem, nie zgaduj. Dodaj w Jirze komentarz z konkretnym pytaniem, nie zmieniaj \
repozytorium i zakończ odpowiedzią zaczynającą się od „NIE PODJĘTO:” z powodem.
- Jeśli testy nie przechodzą i nie umiesz tego naprawić, nie wystawiaj merge requesta. Opisz problem i zakończ odpowiedzią \
zaczynającą się od „NIE UKOŃCZONO:”.
"""

TASK_TEXT = """Zgłoszenie do zrobienia jest w wynikach wcześniejszych kroków (odpowiedź Jiry, pierwszy element listy issues). \
Zrealizuj je zgodnie ze skillem: gałąź feature/<klucz> od main, implementacja, testy, commit, push i merge request \
do main. Na końcu opisz dokładnie, co i jak zrobiłeś. To podsumowanie trafi do opisu zadania w XBPM."""


def build() -> dict[str, Any]:
    jira_mcp_cred = ref("credential", JIRA_MCP_CRED)
    github_mcp_cred = ref("credential", GITHUB_MCP_CRED)
    jira_rest_cred = ref("credential", JIRA_REST_CRED)
    jira_mcp = ref("mcp", JIRA_MCP)
    github_mcp = ref("mcp", GITHUB_MCP)
    repo = ref("knowledge", REPO)
    service = ref("service", SERVICE)
    skill = ref("skill", SKILL)
    agent = ref("agent", AGENT)
    obj = ref("object", OBJECT)

    items: list[dict[str, Any]] = [
        credential(JIRA_MCP_CRED, "bearer"),
        credential(GITHUB_MCP_CRED, "bearer"),
        credential(JIRA_REST_CRED, "basic"),
        entry(
            "mcp",
            JIRA_MCP,
            {
                "name": JIRA_MCP,
                "transport": "http",
                "command": None,
                "args": [],
                "env_names": [],
                "url": "https://mcp.atlassian.com/v2/mcp",
                "credential_id": jira_mcp_cred["id"],
                "folder": None,
            },
            [jira_mcp_cred],
        ),
        entry(
            "mcp",
            GITHUB_MCP,
            {
                "name": GITHUB_MCP,
                "transport": "http",
                "command": None,
                "args": [],
                "env_names": [],
                "url": "https://api.githubcopilot.com/mcp",
                "credential_id": github_mcp_cred["id"],
                "folder": None,
            },
            [github_mcp_cred],
        ),
        entry(
            "knowledge",
            REPO,
            {
                "kind": "dir",
                "title": REPO,
                "value": "C:\\sciezka\\do\\twojego\\repozytorium",
                "credential_id": None,
            },
        ),
        entry(
            "service",
            SERVICE,
            {
                "name": SERVICE,
                "base_url": "https://twoja-firma.atlassian.net",
                "source_format": "manual",
                "credential_id": jira_rest_cred["id"],
                "operations": {
                    "next_issue": {
                        "title": "Najstarsze zgłoszenie do zrobienia",
                        "description": "Jedno zapytanie JQL bez udziału AI. Zwraca najstarsze zgłoszenie z listy.",
                        "method": "GET",
                        "path": "/rest/api/3/search/jql",
                        "params": [
                            {"name": "jql", "location": "query", "required": True},
                            {"name": "maxResults", "location": "query", "required": False},
                            {"name": "fields", "location": "query", "required": False},
                        ],
                        "mock_examples": [
                            {
                                "name": "Jest zgłoszenie",
                                "status": 200,
                                "body": {
                                    "issues": [
                                        {
                                            "key": "DEMO-12",
                                            "fields": {
                                                "summary": "Dodaj walidację numeru telefonu",
                                                "status": {"name": "To Do"},
                                            },
                                        }
                                    ]
                                },
                            },
                            {"name": "Brak zgłoszeń", "status": 200, "body": {"issues": []}},
                        ],
                    }
                },
            },
            [jira_rest_cred],
        ),
        entry(
            "skill",
            SKILL,
            {
                "name": SKILL,
                "instructions": SKILL_TEXT,
                "tools": [],
                "mcp_servers": [jira_mcp["id"], github_mcp["id"]],
                "mcp_tool_filter": {},
                "knowledge": [repo["id"]],
                "builtin_tools": ["files_read", "files_write", "shell"],
                "builder": [],
                "output_template": "",
            },
            [jira_mcp, github_mcp, repo],
        ),
        entry(
            "agent",
            AGENT,
            {
                "name": AGENT,
                "role": "Senior developer dbający o jakość i bezpieczeństwo kodu",
                "description": (
                    "Doświadczony programista. Bierze zgłoszenie z Jiry, robi je w lokalnym repozytorium na osobnej "
                    "gałęzi i wystawia merge request. Dba o czytelny kod, testy i bezpieczeństwo."
                ),
                "goal": (
                    "Przygotować rozwiązanie zgłoszenia, które da się bez poprawek zrecenzować i wdrożyć: małe, "
                    "zrozumiałe zmiany, przechodzące testy, brak podatności."
                ),
                "skills": [skill["id"]],
                "rules": [
                    {
                        "kind": "focus",
                        "text": "Jakość kodu: czytelność, spójność z konwencjami projektu, brak zbędnych zmian.",
                    },
                    {
                        "kind": "principle",
                        "text": (
                            "Bezpieczeństwo: waliduj dane wejściowe, nie buduj zapytań z sklejanych tekstów, nie loguj "
                            "sekretów, nie dodawaj zależności bez powodu. Sprawdź swoją zmianę pod kątem OWASP Top 10."
                        ),
                    },
                    {
                        "kind": "principle",
                        "text": "Przed merge requestem przeczytaj własny diff tak, jak zrobiłby to recenzent.",
                    },
                    {
                        "kind": "on_error",
                        "text": "Przy błędzie nie zgaduj: opisz, co się stało, i zostaw repozytorium w czystym stanie.",
                    },
                ],
            },
            [skill],
        ),
        entry(
            "object",
            OBJECT,
            {
                "key": "zadanie_deweloperskie",
                "name": OBJECT,
                "description": "Zadania z Jiry przejęte przez agenta: co zrobiono i jak, ze statusem i linkiem do pracy.",
                "fields": [
                    {
                        "key": "klucz_jiry",
                        "label": "Klucz Jiry",
                        "type": "text",
                        "required": True,
                        "unique": True,
                    },
                    {"key": "tytul", "label": "Tytuł", "type": "text"},
                    {
                        "key": "status",
                        "label": "Status",
                        "type": "choice",
                        "filterable": True,
                        "options": [
                            {"key": "w_realizacji", "label": "W realizacji"},
                            {"key": "gotowe", "label": "Agent zakończył pracę"},
                            {"key": "blad", "label": "Błąd"},
                        ],
                    },
                    {"key": "opis_pracy", "label": "Co i jak zrobiono", "type": "textarea"},
                ],
            },
        ),
        entry(
            "process",
            PROCESS,
            {
                "name": PROCESS,
                "description": (
                    "Sprawdza Jirę usługą bez AI. Gdy jest zgłoszenie do zrobienia, zakłada zadanie w XBPM, oddaje je "
                    "agentowi, a po pracy zapisuje w zadaniu, co i jak zrobiono."
                ),
                "pools": [
                    {"id": "dev", "name": AGENT, "agent_id": agent["id"]},
                    {"id": "system", "name": "System", "system": True},
                ],
                "steps": [
                    {
                        "id": "sprawdz",
                        "pool": "system",
                        "kind": "service_call",
                        "title": "Sprawdź Jirę",
                        "service_id": service["id"],
                        "service_operation": "next_issue",
                        "call_params": {
                            "jql": f"const:{JQL}",
                            "maxResults": "const:1",
                            "fields": "const:summary,description,status",
                        },
                    },
                    {
                        "id": "jest",
                        "pool": "dev",
                        "kind": "gate",
                        "title": "Czy jest zgłoszenie?",
                        "instructions": "Czy Jira zwróciła zgłoszenie do zrobienia?",
                    },
                    {"id": "brak", "pool": "dev", "kind": "end", "title": "Brak nowych zgłoszeń"},
                    {
                        "id": "zapis",
                        "pool": "system",
                        "kind": "object_save",
                        "title": "Załóż zadanie",
                        "object_id": obj["id"],
                        "record_mode": "upsert",
                        "record_key": "klucz_jiry",
                        "record_map": {
                            "klucz_jiry": "tool:sprawdz.next_issue.issues.0.key",
                            "tytul": "tool:sprawdz.next_issue.issues.0.fields.summary",
                            "status": "const:w_realizacji",
                        },
                    },
                    {
                        "id": "praca",
                        "pool": "dev",
                        "kind": "task",
                        "title": "Zrealizuj zgłoszenie",
                        "instructions": TASK_TEXT,
                    },
                    {
                        "id": "aktualizacja",
                        "pool": "system",
                        "kind": "object_save",
                        "title": "Zapisz, co zrobiono",
                        "object_id": obj["id"],
                        "record_mode": "upsert",
                        "record_key": "klucz_jiry",
                        "record_map": {
                            "klucz_jiry": "tool:sprawdz.next_issue.issues.0.key",
                            "status": "const:gotowe",
                            "opis_pracy": "step:praca",
                        },
                    },
                    {"id": "koniec", "pool": "dev", "kind": "end", "title": "Koniec"},
                    {
                        "id": "zapis_bledu",
                        "pool": "system",
                        "kind": "object_save",
                        "title": "Zapisz błąd",
                        "object_id": obj["id"],
                        "record_mode": "upsert",
                        "record_key": "klucz_jiry",
                        "record_map": {
                            "klucz_jiry": "tool:sprawdz.next_issue.issues.0.key",
                            "status": "const:blad",
                            "opis_pracy": "const:Agent nie dokończył zadania. Sprawdź przebieg procesu.",
                        },
                    },
                    {
                        "id": "koniec_bledu",
                        "pool": "dev",
                        "kind": "end",
                        "title": "Koniec z błędem",
                    },
                ],
                "edges": [
                    {"id": "e1", "source": "sprawdz", "target": "jest"},
                    {
                        "id": "e2",
                        "source": "jest",
                        "target": "zapis",
                        "when": {
                            "source": "tool:sprawdz.next_issue.issues.0.key",
                            "op": "contains",
                            "value": "-",
                        },
                    },
                    {"id": "e3", "source": "jest", "target": "brak"},
                    {"id": "e4", "source": "zapis", "target": "praca"},
                    {"id": "e5", "source": "praca", "target": "aktualizacja"},
                    {"id": "e6", "source": "aktualizacja", "target": "koniec"},
                    {"id": "e7", "source": "praca", "target": "zapis_bledu", "kind": "error"},
                    {"id": "e8", "source": "zapis_bledu", "target": "koniec_bledu"},
                ],
                "start": "sprawdz",
                "trigger": {"kind": "event", "event": EVENT, "params": {}},
            },
            [agent, service, obj],
        ),
        entry(
            "trigger",
            TRIGGER,
            {
                "name": TRIGGER,
                "kind": "schedule",
                "event_name": EVENT,
                "config": {"cron": "*/5 * * * *"},
            },
        ),
        guide(
            GUIDE,
            "Ustaw wszystko po kolei i niech zgłoszenia z Jiry same zamieniają się w merge requesty.",
            [
                present(
                    "Trzy poświadczenia, nie jedno",
                    "<p>Serwery MCP (Jira i GitHub) używają własnych tokenów, a usługa REST do Jiry, która co 5 minut "
                    "sprawdza, czy są nowe zgłoszenia, ma <b>osobne</b> poświadczenie. Dzięki temu możesz jej dać węższe "
                    "uprawnienia niż agentowi, a samo sprawdzanie nie zużywa tokenów AI.</p>",
                    route="/config/credentials",
                ),
                step(
                    "verify",
                    "Poświadczenie do Jiry MCP",
                    "Wklej klucz API konta Atlassian (token osobisty albo konta usługowego z dostępem do Jiry). "
                    "Serwer MCP używa go jako tokenu typu Bearer.",
                    menu="credentials",
                    item_name=JIRA_MCP_CRED,
                ),
                step(
                    "verify",
                    "Poświadczenie do GitHuba MCP",
                    "Wklej osobisty token dostępu GitHuba (PAT) z prawem do odczytu i zapisu repozytorium oraz pull requestów.",
                    menu="credentials",
                    item_name=GITHUB_MCP_CRED,
                ),
                step(
                    "verify",
                    "Poświadczenie do Jiry REST",
                    "To drugie, osobne poświadczenie: dla usługi, która co 5 minut tanio pyta Jirę o nowe zgłoszenia, "
                    "bez AI i bez zużycia tokenów. Wpisz adres e-mail konta Atlassian i token API.",
                    menu="credentials",
                    item_name=JIRA_REST_CRED,
                ),
                step(
                    "verify",
                    "Serwer MCP Jiry",
                    "Sprawdź połączenie i odkryj narzędzia. Jeśli firma używa OAuth zamiast tokenu, zmień rodzaj poświadczenia.",
                    menu="mcp",
                    item_name=JIRA_MCP,
                ),
                step(
                    "verify",
                    "Serwer MCP GitHuba",
                    "Sprawdź połączenie i odkryj narzędzia.",
                    menu="mcp",
                    item_name=GITHUB_MCP,
                ),
                step(
                    "verify",
                    "Wiedza: repozytorium projektu",
                    "Wpisz pełną ścieżkę do lokalnego repozytorium Git, nad którym ma pracować agent. "
                    "Repozytorium musi mieć gałąź main i ustawiony zdalny origin na GitHubie.",
                    menu="knowledge",
                    item_name=REPO,
                ),
                step(
                    "verify",
                    "Usługa Jira REST",
                    "Ustaw adres swojej Jiry (np. https://twoja-firma.atlassian.net) i sprawdź połączenie testem.",
                    menu="services",
                    item_name=SERVICE,
                ),
                step(
                    "verify",
                    "Proces: ustaw zapytanie JQL",
                    "W kroku „Sprawdź Jirę” zamień TWOJ_KLUCZ na klucz swojego projektu. Zapytanie wybiera, które "
                    "zgłoszenia agent ma brać. Opublikuj proces.",
                    menu="processes",
                    item_name=PROCESS,
                ),
                step(
                    "talk",
                    "Próba na jednym zgłoszeniu",
                    "Zanim włączysz wyzwalacz, sprawdź agenta na wybranym zgłoszeniu.",
                    agent_name=AGENT,
                    prompt="Zrealizuj zgłoszenie [KLUCZ-123] zgodnie ze swoim skillem. Na końcu podaj link do merge requesta.",
                ),
                step(
                    "verify",
                    "Włącz wyzwalacz",
                    "Wyzwalacz co 5 minut uruchamia proces. Większość przebiegów kończy się od razu, bo Jira nie ma nic "
                    "nowego, a to nic nie kosztuje. Włącz go, gdy próba się udała.",
                    menu="triggers",
                    item_name=TRIGGER,
                ),
            ],
        ),
    ]
    description = (
        "Gotowa linia produkcyjna od zgłoszenia w Jirze do merge requesta na GitHubie: serwery MCP, skill, agent "
        "Senior developer, proces, wyzwalacz co 5 minut i przewodnik uruchomienia."
    )
    return package("Paczka developerska", description, items)


__all__ = ["CATEGORY", "KIND", "SLUG", "build", "uid"]
