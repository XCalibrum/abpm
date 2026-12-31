# SPDX-License-Identifier: LicenseRef-ABPM
"""Własne narzędzia do Jiry i Confluence z usług REST: bez płatnych serwerów MCP i bez chmurowej wersji MCP."""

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
)

SLUG = "jira-confluence-rest"
CATEGORY = "connectors"
KIND = "package"

JIRA_CRED = "Jira REST (e-mail i token API)"
CONF_CRED = "Confluence REST (e-mail i token API)"
JIRA = "Jira REST"
CONF = "Confluence REST"
SKILL = "Jira i Confluence przez REST"
AGENT = "Asystent Jira i Confluence"
GUIDE = "Własne narzędzia Jira i Confluence"

STRING = {"type": "string"}


def param(
    name: str, where: str, description: str, *, required: bool = False, kind: str = "string"
) -> dict[str, Any]:
    return {
        "name": name,
        "location": where,
        "required": required,
        "description": description,
        "schema": {"type": kind},
    }


def op(
    title: str,
    description: str,
    method: str,
    path: str,
    params: list[dict[str, Any]] | None = None,
    body: dict[str, Any] | None = None,
    *,
    read_only: bool = False,
) -> dict[str, Any]:
    out: dict[str, Any] = {
        "title": title,
        "description": description,
        "method": method,
        "path": path,
        "params": params or [],
        "read_only": read_only,
    }
    if body is not None:
        out.update(body_schema=body, body_required=True)
    return out


def obj(properties: dict[str, Any], required: list[str]) -> dict[str, Any]:
    return {"type": "object", "properties": properties, "required": required}


def fixed(name: str, value: str) -> dict[str, Any]:
    """Parametr zapytania wysyłany zawsze, niewidoczny dla agenta."""
    return {**param(name, "query", ""), "fixed": value}


KEY = param("issueKey", "path", "Klucz zgłoszenia, np. ABC-123", required=True)
CONTENT_ID = param("contentId", "path", "Identyfikator strony Confluence", required=True)
PROJECT_KEY = param("projectKey", "path", "Klucz projektu, np. ABC", required=True)
CURSOR = param("cursor", "query", "Znacznik kolejnej strony wyników (z pola _links.next)")

JIRA_OPERATIONS: dict[str, dict[str, Any]] = {
    "search_issues": op(
        "Szukaj zgłoszeń (JQL)",
        "Zwraca zgłoszenia pasujące do zapytania JQL, np. project = ABC AND status = 'To Do' ORDER BY updated DESC. "
        "Zapytanie musi mieć warunek (samo ORDER BY jest odrzucane). Kolejna strona: nextPageToken z poprzedniej odpowiedzi.",
        "GET",
        "/rest/api/3/search/jql",
        [
            param("jql", "query", "Zapytanie JQL", required=True),
            param("maxResults", "query", "Ile zgłoszeń najwyżej (domyślnie 50)", kind="integer"),
            param("nextPageToken", "query", "Znacznik kolejnej strony wyników"),
            fixed("fields", "summary,status,assignee,issuetype,priority,labels,duedate,updated"),
        ],
        read_only=True,
    ),
    "get_issue": op(
        "Pobierz zgłoszenie",
        "Pełne dane jednego zgłoszenia: opis, status, komentarze, pola niestandardowe.",
        "GET",
        "/rest/api/2/issue/{issueKey}",
        [KEY],
        read_only=True,
    ),
    "list_projects": op(
        "Lista projektów",
        "Zwraca projekty (klucz i nazwa).",
        "GET",
        "/rest/api/3/project/search",
        [
            param("query", "query", "Fragment nazwy albo klucza"),
            param("startAt", "query", "Od którego wyniku", kind="integer"),
        ],
        read_only=True,
    ),
    "list_issue_types": op(
        "Typy zgłoszeń w projekcie",
        "Zwraca typy zgłoszeń projektu (id i nazwa w języku konta). Sprawdź przed założeniem zgłoszenia.",
        "GET",
        "/rest/api/3/issue/createmeta/{projectKey}/issuetypes",
        [PROJECT_KEY],
        read_only=True,
    ),
    "create_issue": op(
        "Utwórz zgłoszenie",
        "Zakłada zgłoszenie w projekcie. description to zwykły tekst.",
        "POST",
        "/rest/api/2/issue",
        body=obj(
            {
                "fields": obj(
                    {
                        "project": obj(
                            {"key": {**STRING, "description": "Klucz projektu"}}, ["key"]
                        ),
                        "summary": {**STRING, "description": "Tytuł"},
                        "description": {**STRING, "description": "Opis"},
                        "issuetype": obj(
                            {
                                "name": {
                                    **STRING,
                                    "description": "Nazwa typu dokładnie jak w list_issue_types",
                                }
                            },
                            ["name"],
                        ),
                    },
                    ["project", "summary", "issuetype"],
                )
            },
            ["fields"],
        ),
    ),
    "add_comment": op(
        "Dodaj komentarz",
        "Dopisuje komentarz do zgłoszenia.",
        "POST",
        "/rest/api/2/issue/{issueKey}/comment",
        [KEY],
        obj({"body": {**STRING, "description": "Treść komentarza"}}, ["body"]),
    ),
    "list_transitions": op(
        "Dostępne przejścia statusu",
        "Zwraca przejścia (id i nazwa), które można wykonać na zgłoszeniu.",
        "GET",
        "/rest/api/2/issue/{issueKey}/transitions",
        [KEY],
        read_only=True,
    ),
    "transition_issue": op(
        "Zmień status zgłoszenia",
        "Wykonuje przejście o podanym id (id z list_transitions).",
        "POST",
        "/rest/api/2/issue/{issueKey}/transitions",
        [KEY],
        obj(
            {"transition": obj({"id": {**STRING, "description": "Id przejścia"}}, ["id"])},
            ["transition"],
        ),
    ),
}

STORAGE = obj(
    {
        "representation": {"type": "string", "enum": ["storage"]},
        "value": {**STRING, "description": "Treść w formacie storage (HTML Confluence)"},
    },
    ["representation", "value"],
)
STATUS = {"type": "string", "enum": ["current"]}

# Confluence Cloud: stare adresy /rest/api/content i /rest/api/space odpowiadają 410, działa API v2.
# Wyjątkiem jest szukanie CQL, które v2 nie ma i zostaje pod starym adresem.
CONF_OPERATIONS: dict[str, dict[str, Any]] = {
    "list_spaces": op(
        "Lista przestrzeni",
        "Zwraca przestrzenie (id, klucz i nazwa). Do założenia strony potrzebne jest id przestrzeni.",
        "GET",
        "/api/v2/spaces",
        [
            param("keys", "query", "Tylko przestrzenie o tych kluczach (po przecinku)"),
            param("limit", "query", "Ile najwyżej (domyślnie 25)", kind="integer"),
            CURSOR,
        ],
        read_only=True,
    ),
    "search_content": op(
        "Szukaj stron (CQL)",
        "Szuka stron zapytaniem CQL, np. space = DOC AND text ~ 'wdrożenie' AND type = page. "
        "Zwraca id i tytuły, treść daje get_page. Świeżo zapisana strona pojawia się w szukaniu z opóźnieniem.",
        "GET",
        "/rest/api/content/search",
        [
            param("cql", "query", "Zapytanie CQL", required=True),
            param("limit", "query", "Ile najwyżej (domyślnie 25)", kind="integer"),
            CURSOR,
        ],
        read_only=True,
    ),
    "get_page": op(
        "Pobierz stronę",
        "Tytuł, treść (body.storage.value) i numer wersji (version.number) strony.",
        "GET",
        "/api/v2/pages/{contentId}",
        [CONTENT_ID, fixed("body-format", "storage")],
        read_only=True,
    ),
    "create_page": op(
        "Utwórz stronę",
        "Zakłada stronę w przestrzeni. spaceId to liczbowe id z list_spaces. Treść w formacie storage (HTML).",
        "POST",
        "/api/v2/pages",
        body=obj(
            {
                "spaceId": {**STRING, "description": "Id przestrzeni z list_spaces"},
                "status": STATUS,
                "title": {**STRING, "description": "Tytuł strony"},
                "parentId": {
                    **STRING,
                    "description": "Id strony nadrzędnej (bez tego: pod główną)",
                },
                "body": STORAGE,
            },
            ["spaceId", "status", "title", "body"],
        ),
    ),
    "update_page": op(
        "Zmień stronę",
        "Zastępuje tytuł i całą treść strony. Pole id to ten sam identyfikator co contentId. "
        "Podaj numer wersji o jeden większy niż obecny (z get_page).",
        "PUT",
        "/api/v2/pages/{contentId}",
        [CONTENT_ID],
        obj(
            {
                "id": {**STRING, "description": "Id strony"},
                "status": STATUS,
                "title": {**STRING, "description": "Tytuł strony"},
                "body": STORAGE,
                "version": obj(
                    {"number": {"type": "integer", "description": "Nowy numer wersji"}}, ["number"]
                ),
            },
            ["id", "status", "title", "body", "version"],
        ),
    ),
    "add_comment": op(
        "Dodaj komentarz do strony",
        "Dopisuje komentarz pod stroną.",
        "POST",
        "/api/v2/footer-comments",
        body=obj(
            {"pageId": {**STRING, "description": "Id strony"}, "body": STORAGE},
            ["pageId", "body"],
        ),
    ),
}

SKILL_TEXT = """Masz narzędzia do Jiry i Confluence, które działają przez REST API firmy (tokenem użytkownika, bez płatnych \
serwerów MCP). Nazwy narzędzi zaczynają się od nazwy usługi.

Jira: szukaj zgłoszeń zapytaniem JQL, czytaj pełne dane zgłoszenia, zakładaj zgłoszenia, komentuj i zmieniaj status. \
Zmiana statusu to dwa kroki: najpierw lista przejść, potem przejście o wybranym id. Przed założeniem zgłoszenia \
sprawdź typy zgłoszeń projektu, bo ich nazwy zależą od języka i ustawień projektu.
Confluence: szukaj stron zapytaniem CQL, czytaj stronę razem z numerem wersji, zakładaj i zmieniaj strony, dopisuj komentarze. \
Nową stronę zakładasz z id przestrzeni (z listy przestrzeni), nie z kluczem. Zmiana strony zastępuje całą treść i wymaga \
numeru wersji o jeden większego niż obecny, więc zawsze najpierw pobierz stronę i zachowaj to, czego nie zmieniasz.

Zasady: nie zakładaj ani nie zmieniaj niczego, o co użytkownik nie poprosił. Przed utworzeniem zgłoszenia albo strony \
powiedz, co dokładnie założysz, jeśli polecenie było niejednoznaczne. Podawaj klucze zgłoszeń i tytuły stron w odpowiedzi, \
żeby użytkownik mógł je otworzyć. Nie ujawniaj tokenów ani adresów wewnętrznych."""


def build() -> dict[str, Any]:
    jira_cred = ref("credential", JIRA_CRED)
    conf_cred = ref("credential", CONF_CRED)
    jira = ref("service", JIRA)
    conf = ref("service", CONF)
    skill = ref("skill", SKILL)
    tools = [{"service_id": jira["id"], "operation": name} for name in JIRA_OPERATIONS] + [
        {"service_id": conf["id"], "operation": name} for name in CONF_OPERATIONS
    ]
    items: list[dict[str, Any]] = [
        credential(JIRA_CRED, "basic"),
        credential(CONF_CRED, "basic"),
        entry(
            "service",
            JIRA,
            {
                "name": JIRA,
                "base_url": "https://twoja-firma.atlassian.net",
                "source_format": "manual",
                "credential_id": jira_cred["id"],
                "operations": JIRA_OPERATIONS,
            },
            [jira_cred],
        ),
        entry(
            "service",
            CONF,
            {
                "name": CONF,
                "base_url": "https://twoja-firma.atlassian.net/wiki",
                "source_format": "manual",
                "credential_id": conf_cred["id"],
                "operations": CONF_OPERATIONS,
            },
            [conf_cred],
        ),
        entry(
            "skill",
            SKILL,
            {
                "name": SKILL,
                "instructions": SKILL_TEXT,
                "tools": tools,
                "mcp_servers": [],
                "mcp_tool_filter": {},
                "knowledge": [],
                "builtin_tools": [],
                "builder": [],
                "output_template": "",
            },
            [jira, conf],
        ),
        entry(
            "agent",
            AGENT,
            {
                "name": AGENT,
                "role": "Pomocnik do Jiry i Confluence",
                "description": "Szuka, czyta i zakłada zgłoszenia oraz strony w Jirze i Confluence.",
                "goal": "Załatwiać sprawy w Jirze i Confluence na polecenie użytkownika, dokładnie i bez niespodzianek.",
                "skills": [skill["id"]],
                "rules": [
                    {
                        "kind": "principle",
                        "text": "Nie zmieniaj ani nie zakładaj niczego bez wyraźnej prośby.",
                    },
                    {
                        "kind": "on_error",
                        "text": "Gdy API zwróci błąd, podaj jego treść i zaproponuj poprawkę zamiast zgadywać.",
                    },
                ],
            },
            [skill],
        ),
        guide(
            GUIDE,
            "Płatne serwery MCP do Confluence wymagają chmury. Tu masz własne narzędzia na zwykłym REST API.",
            [
                present(
                    "Własny MCP z usług REST",
                    "<p>W XBPM każda <b>usługa zewnętrzna</b> jest od razu zestawem narzędzi MCP dla agentów: każda operacja "
                    "to jedno narzędzie. Dlatego do Jiry i Confluence nie potrzebujesz płatnego serwera MCP, wystarczy "
                    "adres, poświadczenie i lista operacji REST.</p>",
                    route="/config/services",
                ),
                step(
                    "verify",
                    "Poświadczenie do Jiry",
                    "Wpisz adres e-mail konta Atlassian i token API.",
                    menu="credentials",
                    item_name=JIRA_CRED,
                ),
                step(
                    "verify",
                    "Poświadczenie do Confluence",
                    "To ten sam e-mail i token, ale zostaw osobne poświadczenie, żeby w razie potrzeby zawęzić uprawnienia.",
                    menu="credentials",
                    item_name=CONF_CRED,
                ),
                step(
                    "verify",
                    "Usługa Jira REST",
                    "Ustaw adres swojej Jiry i sprawdź połączenie testem. Operacje to gotowe narzędzia: zobacz ich listę.",
                    menu="services",
                    item_name=JIRA,
                ),
                step(
                    "verify",
                    "Usługa Confluence REST",
                    "Ustaw adres Confluence Cloud: adres Atlassian z końcówką /wiki.",
                    menu="services",
                    item_name=CONF,
                ),
                present(
                    "Skill i agent już je mają",
                    "<p>Skill „Jira i Confluence przez REST” zawiera wszystkie operacje obu usług, a agent "
                    "<b>Asystent Jira i Confluence</b> ma ten skill. Możesz też dodać ten skill do własnych agentów.</p>",
                    route="/config/skills",
                ),
                step(
                    "talk",
                    "Wypróbuj",
                    "Poproś agenta o coś tylko do odczytu.",
                    agent_name=AGENT,
                    prompt="Znajdź w Jirze moje otwarte zgłoszenia z projektu [KLUCZ] i znajdź w Confluence stronę o [temat].",
                ),
            ],
        ),
    ]
    return package(
        "Jira i Confluence przez REST",
        "Własne narzędzia do Jiry i Confluence zbudowane z usług REST, bez płatnych serwerów MCP.",
        items,
    )
