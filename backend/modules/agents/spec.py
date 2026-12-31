# SPDX-License-Identifier: LicenseRef-ABPM
"""Konfiguracja agenta = bloczki (PLAN-REALIZACJI, model pojęciowy). Walidowana przy każdym zapisie."""

from __future__ import annotations

import re
from typing import Annotated, Any, ClassVar, Literal, Self

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    SerializerFunctionWrapHandler,
    field_validator,
    model_serializer,
    model_validator,
)

COLORS = ("blue", "teal", "green", "amber", "orange", "red", "pink", "violet")
VARIANTS = 6
MODEL_ALIASES = ("sonnet", "opus", "haiku")
EFFORTS = ("low", "medium", "high", "xhigh", "max")

#: grupy wbudowanych narzędzi Claude CLI (nazwy dla ludzi → ``--allowedTools``)
BUILTIN_TOOLS: dict[str, tuple[str, ...]] = {
    "files_read": ("Read", "Glob", "Grep"),
    "files_write": ("Write", "Edit"),
    "shell": ("Bash",),
    "web": ("WebFetch", "WebSearch"),
    #: bez narzędzi CLI, daje wbudowane narzędzie XBPM ``send_email`` (konfiguracja SMTP systemu)
    "mail": (),
    #: rysowanie obrazków i wykresów: agent zapisuje plik SVG w katalogu rozmowy (styl z ustawień systemu)
    "graphics": ("Write",),
    #: bez narzędzi CLI, daje wbudowane narzędzia XBPM ``library_save``, ``library_search``, ``library_read``
    "library": (),
    #: „Obsługa ekranu”: czat z agentem na ekranie dostaje narzędzia ``view_*`` (moduł view_assistant)
    "view": (),
    #: „Zarządzanie systemem”: czat na ekranie woła całe API z prawami człowieka (``sys_find``, ``sys_call``)
    "system": (),
}
BuiltinGroup = Literal[
    "files_read", "files_write", "shell", "web", "mail", "graphics", "library", "view", "system"
]
#: wpis ``cmd:<id>`` w narzędziach wbudowanych skilla: komenda lokalna z listy administratora (moduł local_commands)
COMMAND_REF = re.compile(r"^cmd:[a-z][a-z0-9_]{0,39}$")
BuiltinEntry = Annotated[
    str,
    AfterValidator(lambda v: v if v in BUILTIN_TOOLS or COMMAND_REF.match(v) else _bad_builtin(v)),
]


#: zdolności dające wykonanie kodu na serwerze: nadaje je tylko człowiek z uprawnieniem (domyślnie administrator),
#: nigdy agent (Budowanie w XBPM). Sprawdzane przy zapisie skilla i agenta oraz ponownie przy starcie przebiegu.
SHELL_PERMISSION = "agent.shell"
COMMAND_PERMISSION = "command.manage"
SYSTEM_PERMISSION = "settings.manage"


def capability_permission(entry: str) -> str | None:
    """Uprawnienie potrzebne do nadania wpisu narzędzi wbudowanych (``None`` = wpis bez ograniczeń)."""
    if entry == "shell":
        return SHELL_PERMISSION
    if entry.startswith("cmd:"):
        return COMMAND_PERMISSION
    if entry == "system":
        return SYSTEM_PERMISSION
    return None


def privileged(entries: list[str] | None) -> set[str]:
    """Wpisy narzędzi wbudowanych, które nadaje tylko uprawniony człowiek (``shell``, ``system``, ``cmd:<id>``)."""
    return {e for e in entries or [] if capability_permission(e)}


def _bad_builtin(value: str) -> str:
    raise ValueError(
        f"Nieznane narzędzie wbudowane „{value}”. Dozwolone: {', '.join(BUILTIN_TOOLS)} albo cmd:<id komendy>."
    )


BuilderScope = Literal[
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
]
#: uprawnienie człowieka potrzebne do nadania zakresu (agent nie dostaje więcej, niż ma jego twórca)
BUILDER_PERMISSIONS: dict[str, str] = {
    "services": "service.manage",
    "mcp": "mcp.manage",
    "skills": "skill.manage",
    "knowledge": "skill.manage",
    "agents": "agent.manage",
    "processes": "process.manage",
    "triggers": "service.manage",
    "objects": "object.manage",
    "pages": "object.manage",
    "guides": "guide.manage",
    "packages": "agent.manage",
}
BUILTIN_DESCRIPTION = (
    "Grupy narzędzi wbudowanych: files_read, files_write, shell, web, mail, graphics, library, view, system oraz komendy lokalne w postaci cmd:<id> (lista komend jest w Ustawienia → System, definiuje ją administrator). Agent z tym skillem dostaje je automatycznie. Grupę shell i komendy cmd:<id> nadaje skillowi tylko administrator. "
    "Przy agencie openai-compatible działają tylko files_read, files_write i shell (bez web). Grupa mail daje narzędzie send_email, które wysyła wiadomość przez konto SMTP systemu (odbiorcy, DW, UDW, temat, treść). Grupa graphics pozwala rysować obrazki i wykresy jako pliki SVG w jednym, wspólnym stylu firmy. "
    "Grupa view (Obsługa ekranu) pozwala agentowi w czacie na ekranie XBPM czytać i filtrować listy (rekordy obiektów, agenci, procesy, przebiegi, zadania i pozostałe), wypełniać formularze i ekrany szczegółów, czytać przebieg, strony i ustawienia oraz dodawać, zmieniać i usuwać rekordy z prawami rozmawiającej osoby. Poza czatem na ekranie nic nie daje. "
    "Grupa system (Zarządzanie systemem, razem z view) daje w czacie na ekranie dostęp do całego API XBPM z prawami rozmawiającej osoby: komendy lokalne, agenci i sub-agenci, skille, użytkownicy, ustawienia i reszta. Zmiany wrażliwe i usunięcia człowiek zatwierdza w panelu. Nadaje ją tylko osoba z uprawnieniem settings.manage."
)
BUILDER_DESCRIPTION = (
    "Zakresy Budowania w XBPM: services, mcp, skills, knowledge, agents, processes, triggers, objects, pages, guides, packages. Agent z tym skillem tworzy "
    "i zmienia wskazane zasoby z uprawnieniami człowieka, który go uruchomił. Zakres packages składa paczki współdzielenia, "
    "guides tworzy przewodniki. Komplet pierwszych dziewięciu zakresów włącza tryb przewodnika."
)
MODEL_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:/@+-]{0,99}$")
TOOL_NAME = re.compile(r"^[A-Za-z0-9_.-]{1,64}$")


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Avatar(_Strict):
    color: Literal["blue", "teal", "green", "amber", "orange", "red", "pink", "violet"] = "blue"
    variant: int = Field(default=0, ge=0, lt=VARIANTS)


class ToolRefIn(_Strict):
    service_id: str = Field(min_length=1, max_length=36)
    operation: str = Field(min_length=1, max_length=64)
    #: puste = środowisko domyślne usługi
    environment: Literal["", "test", "integration", "preproduction", "production"] = ""

    @property
    def key(self) -> tuple[str, str, str]:
        return (self.service_id, self.operation, self.environment)

    @model_serializer(mode="wrap")
    def _without_default(self, handler: SerializerFunctionWrapHandler) -> dict[str, Any]:
        data: dict[str, Any] = handler(self)
        if not data.get("environment"):
            data.pop("environment", None)
        return data


class McpServerRef(_Strict):
    server_id: str = Field(min_length=1, max_length=36)
    #: ``None`` = wszystkie narzędzia serwera
    tools: list[str] | None = Field(default=None, max_length=200)

    @field_validator("tools")
    @classmethod
    def _names(cls, v: list[str] | None) -> list[str] | None:
        if v is not None and any(not TOOL_NAME.match(n) for n in v):
            raise ValueError("Niepoprawna nazwa narzędzia serwera MCP")
        return v


class ScopeServer(_Strict):
    server_id: str = Field(min_length=1, max_length=36)
    #: ``None`` = wszystkie narzędzia, które agent ma na tym serwerze
    tools: list[str] | None = Field(default=None, max_length=2000)


class ToolScope(_Strict):
    """Zawężenie narzędzi agenta na czas jednego zadania (krok procesu). Tylko odejmuje: czego agent
    nie ma w skillach, tego zakres nie dodaje. Narzędzi wbudowanych i narzędzi XBPM nie dotyczy."""

    tools: list[ToolRefIn] = Field(default_factory=list, max_length=2000)
    servers: list[ScopeServer] = Field(default_factory=list, max_length=200)

    def narrow(
        self, tools: list[ToolRefIn], servers: list[McpServerRef]
    ) -> tuple[list[ToolRefIn], list[McpServerRef]]:
        wanted = {t.key for t in self.tools}
        by_id = {x.server_id: x for x in self.servers}
        out: list[McpServerRef] = []
        for ref in servers:
            pick = by_id.get(ref.server_id)
            if pick is None:
                continue
            if pick.tools is None:
                out.append(ref)
                continue
            names = (
                list(pick.tools)
                if ref.tools is None
                else [n for n in ref.tools if n in set(pick.tools)]
            )
            if names:
                # bez walidacji modelu: serwer może mieć więcej narzędzi niż limit zawężenia w skillu
                out.append(McpServerRef.model_construct(server_id=ref.server_id, tools=names))
        return [t for t in tools if t.key in wanted], out


class AbpmData(_Strict):
    """„Dane z XBPM”: agent szuka w rekordach obiektów (narzędzia ``objects_search`` i ``objects_get``)."""

    enabled: bool = False
    #: id obiektów, do których agent ma dostęp; puste = wszystkie opublikowane
    objects: list[str] = Field(default_factory=list, max_length=50)


class SkillIn(_Strict):
    """Skill z biblioteki (wspólny dla agentów): instrukcje, narzędzia MCP i forma wyniku."""

    name: str = Field(min_length=1, max_length=120)
    instructions: str = Field(default="", max_length=20_000)
    #: narzędzia skilla — agent z tym skillem dostaje je automatycznie
    tools: list[ToolRefIn] = Field(default_factory=list, max_length=50)
    #: identyfikatory serwerów MCP — agent z tym skillem dostaje całe serwery automatycznie
    mcp_servers: list[str] = Field(default_factory=list, max_length=20)
    #: zawężenie serwera MCP do wybranych narzędzi (brak wpisu = cały serwer); klucze muszą być w ``mcp_servers``
    mcp_tool_filter: dict[str, list[str]] = Field(default_factory=dict, max_length=20)
    #: źródła wiedzy z biblioteki wymagane przez skill
    knowledge: list[str] = Field(default_factory=list, max_length=50)
    #: narzędzia wbudowane wykonawcy (pliki, polecenia, Internet), agent z tym skillem dostaje je automatycznie
    builtin_tools: list[BuiltinEntry] = Field(
        default_factory=list, max_length=60, description=BUILTIN_DESCRIPTION
    )
    #: zakresy „Budowania w XBPM” (A21): co agent z tym skillem może tworzyć narzędziami Budowniczego
    builder: list[BuilderScope] = Field(
        default_factory=list, max_length=11, description=BUILDER_DESCRIPTION
    )
    #: „Dane z XBPM”: agent z tym skillem szuka w rekordach obiektów (``objects_search``, ``objects_get``)
    abpm_data: AbpmData = Field(
        default_factory=AbpmData,
        description=(
            "Dane z XBPM: enabled=true daje agentowi z tym skillem narzędzia objects_search (wyszukiwanie znaczeniowe "
            "w rekordach obiektów) i objects_get, a do promptu opis dostępnych obiektów. objects: id obiektów "
            "(puste = wszystkie). Pola poufne agent widzi jako [POUFNE]."
        ),
    )
    output_template: str = Field(default="", max_length=20_000)

    @model_validator(mode="after")
    def _unique_references(self) -> Self:
        if len(set(self.builtin_tools)) != len(self.builtin_tools):
            raise ValueError("Grupa narzędzi wbudowanych powtórzona")
        if len(set(self.builder)) != len(self.builder):
            raise ValueError("Zakres budowania powtórzony")
        if len(set(self.knowledge)) != len(self.knowledge):
            raise ValueError("Źródło wiedzy dodano do skilla dwa razy")
        keys = [t.key for t in self.tools]
        if len(keys) != len(set(keys)):
            raise ValueError("Narzędzie dodano do skilla dwa razy")
        if len(set(self.mcp_servers)) != len(self.mcp_servers):
            raise ValueError("Serwer MCP dodano do skilla dwa razy")
        for server_id, names in self.mcp_tool_filter.items():
            if server_id not in self.mcp_servers:
                raise ValueError("Zawężenie dotyczy serwera, którego skill nie wybiera")
            if any(not TOOL_NAME.match(n) for n in names):
                raise ValueError("Niepoprawna nazwa narzędzia serwera MCP")
        return self


class Audience(_Strict):
    """Odbiorcy treści źródła. Puste listy = wszyscy użytkownicy."""

    users: list[str] = Field(default_factory=list, max_length=200)
    roles: list[str] = Field(default_factory=list, max_length=20)
    groups: list[str] = Field(default_factory=list, max_length=200)


class CategoryValue(_Strict):
    value: str = Field(min_length=1, max_length=80)
    #: wskazówka dla modelu, co należy do tej kategorii
    description: str = Field(default="", max_length=300)
    #: reguły: fragment nagłówka, tytułu, etykiety albo treści (bez wielkości liter)
    heading: list[str] = Field(default_factory=list, max_length=20)
    title: list[str] = Field(default_factory=list, max_length=20)
    labels: list[str] = Field(default_factory=list, max_length=20)
    text: list[str] = Field(default_factory=list, max_length=20)
    #: szum (np. historia zmian): pomijany w wyszukiwaniu
    hidden: bool = False


class CategoryDimension(_Strict):
    key: str = Field(pattern=r"^[a-z][a-z0-9_]{0,31}$")
    label: str = Field(min_length=1, max_length=80)
    level: Literal["document", "section"] = "section"
    #: treść może należeć do wielu wartości naraz
    multi: bool = False
    #: puste = dowolna krótka nazwa nadana przez model
    values: list[CategoryValue] = Field(default_factory=list, max_length=30)


FileGroup = Literal["pdf", "docx", "doc", "image", "text"]
FILE_GROUPS: tuple[FileGroup, ...] = ("pdf", "docx", "doc", "image", "text")


class KnowledgeConfig(_Strict):
    #: co ile minut sprawdzać, czy treść się zmieniła
    check_minutes: int = Field(default=60, ge=5, le=10_080)
    audience: Audience = Field(default_factory=Audience)
    #: dostęp przez serwer MCP zamiast poświadczenia
    mcp_server_id: str = Field(
        default="",
        max_length=36,
        description="Identyfikator serwera MCP albo usługi zewnętrznej (wtedy mcp_tools to nazwy jej operacji).",
    )
    #: narzędzia serwera MCP służące do odczytu (puste = oznaczone przez serwer jako tylko do odczytu)
    mcp_tools: list[str] = Field(default_factory=list, max_length=50)
    #: wskazówki człowieka dla agenta układającego przepis
    agent_hint: str = Field(
        default="",
        max_length=4000,
        description="Wskazówki dla agenta systemowego: którymi narzędziami serwera MCP albo usługi "
        "pobierać i listować treść.",
    )
    #: przepis na pobieranie przez MCP (układa go agent systemowy)
    recipe: dict[str, Any] | None = None
    #: wymiary kategoryzacji dokumentów i sekcji
    categories: list[CategoryDimension] = Field(default_factory=list, max_length=8)
    #: katalog: agent może w nim zmieniać pliki (np. projekt z kodem), domyślnie tylko odczyt
    writable: bool = False
    #: pliki: największy przyjmowany plik w MB
    max_file_mb: int = Field(default=20, ge=1, le=100)
    #: pliki: przyjmowane rodzaje (po zawartości)
    file_types: list[FileGroup] = Field(default_factory=lambda: list(FILE_GROUPS), max_length=5)

    @model_validator(mode="before")
    @classmethod
    def _drop_retired(cls, data: Any) -> Any:
        """Zapisane wcześniej ustawienia wariantu Confluence są pomijane."""
        if isinstance(data, dict):
            return {k: v for k, v in data.items() if k not in ("flavor", "include_restricted")}
        return data

    @model_validator(mode="after")
    def _dimension_keys(self) -> Self:
        keys = [d.key for d in self.categories]
        if len(set(keys)) != len(keys):
            raise ValueError("Klucze wymiarów kategorii muszą być różne")
        return self


#: rodzaje źródeł, które trafiają do indeksu (A27)
INDEXED_KINDS = ("text", "dir", "url", "files")


class KnowledgeIn(_Strict):
    """Źródło wiedzy z biblioteki (katalog, adres, repozytorium, tekst albo wgrane pliki)."""

    kind: Literal["dir", "url", "repo", "text", "files"]
    title: str = Field(min_length=1, max_length=200)
    #: pliki: wartość nie jest potrzebna (treścią są wgrane pliki)
    value: str = Field(default="", max_length=20_000)
    credential_id: str | None = Field(default=None, max_length=36)
    #: ``None`` przy zmianie = bez zmian
    config: KnowledgeConfig | None = None

    @field_validator("value")
    @classmethod
    def _value_needed(cls, value: str, info: Any) -> str:
        if info.data.get("kind") != "files" and not value:
            raise ValueError("Pole jest wymagane")
        return value

    @model_validator(mode="after")
    def _credential_kind(self) -> Self:
        if self.credential_id and self.kind not in ("url", "repo"):
            raise ValueError("Poświadczenie można przypisać tylko do adresu lub repozytorium")
        if self.config and self.config.writable and self.kind != "dir":
            raise ValueError("Zmiany plików można włączyć tylko dla katalogu")
        if self.config and self.config.mcp_server_id:
            if self.kind != "url":
                raise ValueError("Dostęp przez serwer MCP dotyczy tylko adresu")
            if self.credential_id:
                raise ValueError("Wybierz poświadczenie albo serwer MCP, nie oba")
        if (
            self.config
            and self.config.mcp_server_id
            and not self.value.strip().startswith(("http://", "https://"))
        ):
            raise ValueError("Adres musi zaczynać się od http:// lub https://")
        return self


class Rule(_Strict):
    #: na co zwracać uwagę / czym się kierować / jak rozwiązywać błędy
    kind: Literal["focus", "principle", "on_error"]
    text: str = Field(min_length=1, max_length=2000)


#: pola, które agent miał przed przejściem na same skille (tylko do czytelnego błędu i migracji)
LEGACY_FIELDS: dict[str, str] = {
    "tools": "Narzędzia, serwery MCP i wiedzę dodaj do skilla, a skill do agenta (agent ma tylko skille).",
    "mcp_servers": "Narzędzia, serwery MCP i wiedzę dodaj do skilla, a skill do agenta (agent ma tylko skille).",
    "knowledge": "Narzędzia, serwery MCP i wiedzę dodaj do skilla, a skill do agenta (agent ma tylko skille).",
    "builtin_tools": "Narzędzia wbudowane ustaw w skillu, a skill dodaj do agenta (agent ma tylko skille).",
    "builder": "Budowanie w XBPM ustaw w skillu, a skill dodaj do agenta (agent ma tylko skille).",
    "abpm_data": "Dane z XBPM ustaw w skillu, a skill dodaj do agenta (agent ma tylko skille).",
}


#: najwięcej sub-agentów podpiętych do jednego agenta
MAX_SUB_AGENTS = 10


class SubAgentRef(_Strict):
    """Sub-agent, któremu agent może zlecać zadania (narzędzie ``delegate_to_agent``)."""

    agent_id: str = Field(min_length=1, max_length=36)
    #: kiedy delegować (trafia do promptu agenta nadrzędnego)
    hint: str = Field(default="", max_length=2000)


class AgentSpec(_Strict):
    name: str = Field(min_length=2, max_length=120)
    role: str = Field(default="", max_length=200)
    description: str = Field(default="", max_length=2000)
    #: główne zadanie agenta — co robi zawsze, w każdym procesie (proces dodaje najwyżej focus kroku)
    goal: str = Field(default="", max_length=20_000)
    avatar: Avatar = Field(default_factory=Avatar)
    #: ``claude-cli`` (aliasy modeli Claude), ``copilot-cli`` (modele GitHub Copilot) albo
    #: ``openai-compatible`` (dowolny model z API zgodnego z OpenAI)
    runtime: Literal["claude-cli", "copilot-cli", "cursor-cli", "openai-compatible"] = Field(
        default="claude-cli",
        description=(
            "Wykonawca agenta. claude-cli: modele Claude, najsilniejsza izolacja. "
            "copilot-cli: modele GitHub Copilot. cursor-cli: modele Cursor. openai-compatible: dowolny model z serwera API zgodnego "
            "z OpenAI (np. Ollama, vLLM, OpenAI), działania wykonuje OpenHands: pliki, polecenia "
            "systemowe, wiedza i MCP działają, Internet nie, a polecenia systemowe nie są ograniczone "
            "do katalogu roboczego. Wybierz go, gdy model ma działać lokalnie albo u innego dostawcy."
        ),
    )
    #: ``None`` = domyślny model z Ustawień (A05); dla ``claude-cli`` alias, dla OpenAI nazwa modelu
    model: str | None = Field(default=None, max_length=100)
    #: poziom wysiłku (rozumowania) modelu: ``claude --effort``, ``copilot --reasoning-effort``
    #: i ``reasoning_effort`` API; ``None`` = domyślny poziom wykonawcy
    effort: Literal["low", "medium", "high", "xhigh", "max"] | None = Field(
        default=None,
        description=(
            "Poziom wysiłku modelu: low, medium, high, xhigh albo max. Puste = domyślny poziom "
            "wykonawcy. Które poziomy działają, zależy od modelu."
        ),
    )
    #: identyfikatory skilli z biblioteki
    skills: list[str] = Field(default_factory=list, max_length=50)
    rules: list[Rule] = Field(default_factory=list, max_length=100)
    #: agenci, którym ten agent może delegować zadania (każda delegacja to osobny przebieg)
    sub_agents: list[SubAgentRef] = Field(default_factory=list, max_length=MAX_SUB_AGENTS)
    memory_mode: Literal["remember", "forget"] = "remember"
    anonymize: bool = False
    output_template: str = Field(default="", max_length=20_000)
    #: rozmowa z agentem w aplikacji XBPM na pulpicie (działa, gdy administrator włączy też funkcję w Ustawieniach)
    desktop: bool = Field(
        default=False,
        description=(
            "Dostępny w aplikacji desktop: osoba z dostępem do agenta może z nim rozmawiać w aplikacji XBPM na "
            "pulpicie. Działa, gdy administrator włączy też „Rozmowy z agentami” w Ustawieniach (Aplikacje zewnętrzne, Pulpit)."
        ),
    )
    #: rozmowa z agentem w aplikacji XBPM na telefon (iPhone, Android)
    mobile: bool = Field(
        default=False,
        description=(
            "Dostępny w aplikacji mobilnej: osoba z dostępem do agenta może z nim rozmawiać w aplikacji XBPM na "
            "telefonie. Działa, gdy administrator włączy też „Rozmowy z agentami” w Ustawieniach (Aplikacje zewnętrzne, Telefon)."
        ),
    )

    #: pola, które ta klasa odrzuca (``ResolvedAgentSpec`` przyjmuje uprawnienia zebrane ze skilli)
    legacy_fields: ClassVar[tuple[str, ...]] = tuple(LEGACY_FIELDS)

    @model_validator(mode="before")
    @classmethod
    def _skills_only(cls, data: Any) -> Any:
        """Narzędzia, serwery MCP, wiedza, narzędzia wbudowane i Budowanie w XBPM należą do skilli.
        Puste pola ze starych zapisów są pomijane, niepuste to błąd."""
        if not isinstance(data, dict):
            return data
        out = dict(data)
        for key in cls.legacy_fields:
            value = out.pop(key, None)
            if key == "abpm_data" and isinstance(value, dict):
                value = value.get("enabled")  # wyłączone dane ze starych zapisów są pomijane
            if value:
                raise ValueError(LEGACY_FIELDS[key])
        return out

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if self.model is not None:
            if self.runtime == "claude-cli" and self.model not in MODEL_ALIASES:
                raise ValueError("Model Claude: sonnet, opus albo haiku")
            if self.runtime != "claude-cli" and not MODEL_NAME.match(self.model):
                raise ValueError("Niepoprawna nazwa modelu")
        if len(set(self.skills)) != len(self.skills):
            raise ValueError("Skill wybrano dwa razy")
        ids = [r.agent_id for r in self.sub_agents]
        if len(set(ids)) != len(ids):
            raise ValueError("Sub-agent dodano dwa razy")
        return self


class ResolvedAgentSpec(AgentSpec):
    """Konfiguracja agenta z uprawnieniami zebranymi z jego skilli (``agents.resolve``).

    Tylko do przebiegu i narzędzi, nigdy nie jest zapisywana: agent wybiera skille, a narzędzia wbudowane
    i zakresy Budowania w XBPM daje mu suma wybranych skilli."""

    legacy_fields: ClassVar[tuple[str, ...]] = ("tools", "mcp_servers", "knowledge")

    builtin_tools: list[BuiltinEntry] = Field(default_factory=list)
    builder: list[BuilderScope] = Field(default_factory=list)
    abpm_data: AbpmData = Field(default_factory=AbpmData)
    #: źródła wiedzy ze skilli, które mają indeks (narzędzia ``knowledge_*``)
    knowledge_ids: list[str] = Field(default_factory=list)

    def allowed_builtin_tools(self) -> list[str]:
        """Nazwy narzędzi Claude CLI z grup skilli (dla ``--allowedTools`` w A09)."""
        return [
            name
            for group in self.builtin_tools
            if group in BUILTIN_TOOLS
            for name in BUILTIN_TOOLS[group]
        ]
