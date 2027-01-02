# SPDX-License-Identifier: LicenseRef-ABPM
"""Rejestr znanych ustawień systemowych: typ, dopuszczalne wartości, wartość domyślna.

Źródło: xbpm ``modules/settings/registry.py``; dodany rodzaj ``path`` (plik wykonywalny CLI).
Nowe ustawienie = jeden wpis w ``REGISTRY`` + obsługa w UI. Nieznany klucz nigdy nie trafia do bazy.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import PurePath
from typing import Any, Literal
from urllib.parse import urlsplit

Kind = Literal["choice", "bool", "int", "path", "url", "text", "longtext", "urls", "texts"]

#: nazwy pliku wykonywalnego Claude CLI, które wolno wskazać ścieżką (ochrona przed uruchomieniem
#: dowolnego programu przez ustawienie)
CLI_NAMES = ("claude", "claude.exe", "claude.cmd")
COPILOT_NAMES = ("copilot", "copilot.exe", "copilot.cmd")
CURSOR_NAMES = (
    "cursor-agent",
    "cursor-agent.exe",
    "cursor-agent.cmd",
    "agent",
    "agent.exe",
    "agent.cmd",
)
PYTHON_NAMES = ("python", "python.exe", "python3")
MAX_PATH = 400
MAX_LONGTEXT = 4000
#: najwięcej adresów w ustawieniu rodzaju ``urls`` (po jednym w wierszu)
MAX_URLS = 20
#: najwięcej wpisów w ustawieniu rodzaju ``texts`` (nazwa -> tekst)
MAX_TEXTS = 100


def url_lines(value: Any) -> list[str]:
    """Niepuste wiersze ustawienia rodzaju ``urls``."""
    return [line.strip() for line in str(value or "").splitlines() if line.strip()]


def _urls_problem(value: Any) -> str | None:
    if not isinstance(value, str) or len(value) > MAX_LONGTEXT:
        return f"Podaj adresy (do {MAX_LONGTEXT} znaków)."
    lines = url_lines(value)
    if len(lines) > MAX_URLS:
        return f"Podaj najwyżej {MAX_URLS} adresów."
    for line in lines:
        parts = urlsplit(line)
        if parts.scheme not in ("http", "https") or not parts.netloc or parts.fragment:
            return f"„{line[:80]}” nie jest pełnym adresem http:// albo https:// (bez #)."
        if any(ch.isspace() for ch in line):
            return f"„{line[:80]}” zawiera spację."
    return None


def _texts_problem(value: Any) -> str | None:
    if not isinstance(value, dict) or len(value) > MAX_TEXTS:
        return f"Podaj najwyżej {MAX_TEXTS} tekstów z nazwami."
    for name, text in value.items():
        if not isinstance(name, str) or not name or len(name) > MAX_PATH:
            return "Nazwa tekstu jest niepoprawna."
        if not isinstance(text, str) or len(text) > MAX_LONGTEXT:
            return f"Podaj tekst (do {MAX_LONGTEXT} znaków)."
    return None


@dataclass(frozen=True)
class SettingDef:
    key: str
    kind: Kind
    default: Any
    choices: tuple[str, ...] = ()
    minimum: int = 0
    maximum: int = 0
    #: ustawienie dla widoku zaawansowanego (UI ukrywa je domyślnie)
    advanced: bool = False
    #: dozwolone nazwy pliku dla rodzaju ``path`` (ochrona przed uruchomieniem dowolnego programu)
    exe_names: tuple[str, ...] = CLI_NAMES

    def check(self, value: Any) -> str | None:
        """Czytelny powód odrzucenia wartości albo ``None``, gdy wartość jest poprawna."""
        if self.kind == "choice":
            if isinstance(value, str) and value in self.choices:
                return None
            return "Dozwolone wartości: " + ", ".join(self.choices) + "."
        if self.kind == "bool":
            return None if isinstance(value, bool) else "Podaj wartość tak/nie."
        if self.kind == "path":
            if not isinstance(value, str) or len(value) > MAX_PATH:
                return "Podaj ścieżkę do pliku."
            if value == "":
                return None  # puste = wykrywanie automatyczne
            if PurePath(value.replace("\\", "/")).name.lower() not in self.exe_names:
                return f"Wskaż plik {self.exe_names[0]} ({self.exe_names[1]} na Windows)."
            return None
        if self.kind == "longtext":
            if not isinstance(value, str) or len(value) > MAX_LONGTEXT:
                return f"Podaj tekst (do {MAX_LONGTEXT} znaków)."
            return None
        if self.kind == "texts":
            return _texts_problem(value)
        if self.kind == "urls":
            return _urls_problem(value)
        if self.kind in ("url", "text"):
            if not isinstance(value, str) or len(value) > MAX_PATH:
                return "Podaj tekst (do 400 znaków)."
            if self.kind == "url" and value and not value.startswith(("http://", "https://")):
                return "Adres musi zaczynać się od http:// lub https://."
            return None
        if isinstance(value, bool) or not isinstance(value, int):
            return "Podaj liczbę całkowitą."
        if not self.minimum <= value <= self.maximum:
            return f"Liczba musi być z zakresu {self.minimum}–{self.maximum}."
        return None

    def describe(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "kind": self.kind,
            "default": self.default,
            "advanced": self.advanced,
        }
        if self.kind == "choice":
            out["choices"] = list(self.choices)
        if self.kind == "int":
            out["minimum"], out["maximum"] = self.minimum, self.maximum
        return out


DEFAULT_MODEL = "agents.default_model"
MAX_PARALLEL_RUNS = "runtime.max_parallel_runs"
#: wyłącznik limitów tokenów (globalny): wyłączony = limity nie działają, ale zostają zapisane
LIMITS_ENABLED = "runtime.limits_enabled"
RUN_TIMEOUT_MINUTES = "runtime.run_timeout_minutes"
MAX_DELEGATION_DEPTH = "runtime.max_delegation_depth"
MAX_DELEGATIONS = "runtime.max_delegations_per_run"
#: narzędzie ``fork_self``: agent Claude CLI dzieli pracę na równoległe kopie siebie (ADR-004)
FORK_ENABLED = "runtime.fork_enabled"
CLAUDE_CLI_PATH = "runtime.claude_cli_path"
LIVE_AGENT_LOG = "ui.live_agent_log"
#: styl graficzny całej aplikacji (logowanie, Zatoka, scena w czacie): morski, neuronowy albo drony; widoczny też przed zalogowaniem
LOOK = "ui.look"
LOOKS = (
    "sea",
    "neuro",
    "drones",
    "penguins",
    "egypt",
    "volcano",
    "space",
    "dungeon",
    "elves",
    "cats",
    "dogs",
    "christmas",
)
#: fotorealistyczne grafiki zamiast rysunków: w motywie, na stronach i w tle schematu, widoczne też przed zalogowaniem
LOOK_PHOTO = "ui.look_photo"
PAGE_PHOTO = "ui.page_photo"
CANVAS_PHOTO = "ui.canvas_photo"
#: styl graficzny generowanych stron (kreski, wykresy, karty; kolory zostają z definicji), dla wszystkich stron,
#: chyba że element „Style” strony wyłącza styl systemowy
PAGE_LOOK = "ui.page_style"
PAGE_LOOKS = ("plain", "aurora", "sketch", "neon", "gazette", "blocks")
#: styl schematu procesu (kanwy) dla wszystkich użytkowników
CANVAS_STYLE = "ui.canvas_style"
CANVAS_STYLES = ("standard", "neutral", "neurolink", "volcano", "water", "earth")
#: kierunek schematu procesu: kroki w dół albo w prawo
CANVAS_DIRECTION = "ui.canvas_direction"
CANVAS_DIRECTIONS = ("vertical", "horizontal")
#: motyw sezonowy (dodatki do ośmiornicy i delikatna warstwa na ekranie), widoczny też przed zalogowaniem
SEASON = "ui.season"
SEASONS = ("none", "easter", "christmas", "spring", "summer", "autumn", "winter")
#: domyślny wygląd (jasny, ciemny, systemowy) dla wszystkich; każdy użytkownik może go nadpisać u siebie w Moich ustawieniach
THEME = "ui.theme"
THEMES = ("light", "dark", "system")
#: logo firmy (id obrazu z biblioteki, już przycięte do PNG); pokazywane też przed zalogowaniem
LOGO = "ui.logo"
OPENAI_BASE_URL = "runtime.openai_base_url"
OPENAI_CREDENTIAL = "runtime.openai_credential_id"
OPENAI_DEFAULT_MODEL = "runtime.openai_default_model"
#: rozmiar kontekstu modeli (``num_ctx``, tylko serwer Ollama); 0 = domyślny serwera
OPENAI_CONTEXT_SIZE = "runtime.openai_context_size"
COPILOT_CLI_PATH = "runtime.copilot_cli_path"
COPILOT_DEFAULT_MODEL = "runtime.copilot_default_model"
CURSOR_CLI_PATH = "runtime.cursor_cli_path"
CURSOR_DEFAULT_MODEL = "runtime.cursor_default_model"
OPENHANDS_PYTHON = "runtime.openhands_python"
OPENHANDS_MAX_ITERATIONS = "runtime.openhands_max_iterations"
DEFAULT_RUNTIME = "agents.default_runtime"
#: domyślny wysiłek modelu: agentów bez własnego, Asystenta AI i AI poola systemowego (pusty = domyślny CLI)
DEFAULT_EFFORT = "agents.default_effort"
#: opis stylu wykresów i grafik, który dostają agenci z grupą narzędzi ``graphics`` (jeden styl w całej firmie)
GRAPHICS_STYLE = "agents.graphics_style"
DEFAULT_GRAPHICS_STYLE = (
    "Paleta: granat #1f3a5f, turkus #2a9d8f, bursztyn #e9a23b, koral #e76f51, szarość #6b7280 na tle białym. "
    "Czcionka bezszeryfowa (Arial). Proste, płaskie kształty bez cieni i gradientów, cienkie linie siatki "
    "#e5e7eb, tytuł wykresu po lewej nad wykresem, podpisy osi i legenda czytelne, wartości opisane liczbami "
    "tam, gdzie to ma sens."
)
ASSIST_EFFORT = "runtime.assist_effort"
PROCESS_EFFORT = "processes.system_effort"
EFFORTS = ("", "low", "medium", "high", "xhigh", "max")
DEFAULT_ERROR_PROCESS = "processes.default_error_process_id"
#: ile gałęzi rozgałęzienia równoległego jednego przebiegu najwyżej pracuje z agentem naraz
MAX_PARALLEL_BRANCHES = "processes.max_parallel_branches"
#: biblioteka plików agentów: największy plik (MB) i czas przechowywania (dni, 0 = bez limitu)
LIBRARY_MAX_FILE_MB = "library.max_file_mb"
LIBRARY_RETENTION_DAYS = "library.retention_days"
#: Asystent napraw: AI analizuje błąd procesu i proponuje dane do wznowienia oraz poprawkę procesu
REPAIR_ENABLED = "repair.enabled"
#: bariera na obcych danych w argumentach sterujących (moduł ``immunity``): off, warn albo block
IMMUNITY_BARRIER = "immunity.barrier"
BARRIER_MODES = ("off", "warn", "block")
#: Doktor procesów: po ilu udanych przebiegach wersji proponuje analizę (0 = wyłączony)
DOCTOR_AFTER_RUNS = "processes.doctor_after_runs"
#: Bliźniak: próba procesu w zamkniętym świecie (moduł ``twin``), bez ruchu na zewnątrz i bez zmian w danych
TWIN_ENABLED = "twin.enabled"
#: Kompilator (moduł ``compiler``): programy liczące w cieniu obok agenta, i po ilu śladach powstaje program
COMPILER_ENABLED = "compiler.enabled"
COMPILER_MIN_TRACES = "compiler.min_traces"
#: Wyniki zadań: AI nadaje tytuł, pisze krótki opis i wyciąga najważniejsze informacje na listę
RESULTS_AI_DIGEST = "results.ai_digest"
#: agent (z zakresem budowania procesów), któremu asystent napraw zleca trudniejsze poprawki w szkicu procesu
REPAIR_AGENT = "repair.agent_id"
#: Asystent AI (krótkie zapytania: asystent pól, podpowiedzi): wykonawca i model; pusty model = domyślny wykonawcy
ASSIST_RUNTIME = "runtime.assist_runtime"
ASSIST_MODEL = "runtime.assist_model"
#: instrukcje pomocy AI przy zapytaniach zmienione przez administratora: łącznik -> tekst (brak = domyślna)
QUERY_GUIDES = "services.query_guides"
#: polecenia listy tabel i kolumn zmienione przez administratora: ``<łącznik>/<polecenie>`` -> treść (brak = domyślne)
CATALOG_COMMANDS = "services.catalog_commands"
#: AI poola systemowego (pola AI podglądu i zadania manualnego, streszczenie startu, parametry podprocesu):
#: pusty wykonawca = jak Asystent AI, pusty model = domyślny wykonawcy
PROCESS_RUNTIME = "processes.system_runtime"
PROCESS_MODEL = "processes.system_model"
#: agent od stylów stron (systemowy): pusty wykonawca = jak „Asystent AI”, pusty model = domyślny wykonawcy
STYLE_RUNTIME = "pages.style_runtime"
STYLE_MODEL = "pages.style_model"
STYLE_EFFORT = "pages.style_effort"
#: agent pomocnik w edytorze strony (systemowy): te same zasady co agent od stylów
PAGE_HELPER_RUNTIME = "pages.helper_runtime"
PAGE_HELPER_MODEL = "pages.helper_model"
PAGE_HELPER_EFFORT = "pages.helper_effort"
#: agent w tle dopisujący powiązania wiedzy (A50): domyślnie wyłączony, pusty wykonawca = jak „Asystent AI”
RELATIONS_AGENT_ENABLED = "relations.agent_enabled"
RELATIONS_AGENT_RUNTIME = "relations.agent_runtime"
RELATIONS_AGENT_MODEL = "relations.agent_model"
#: ile rozmów i przebiegów czyta jedno przejście i ile zapytań do AI wolno w ciągu doby
RELATIONS_AGENT_PER_ROUND = "relations.agent_per_round"
RELATIONS_AGENT_DAILY = "relations.agent_daily_limit"
#: „Dane z XBPM”: model osadzeń z serwera API zgodnego z OpenAI (puste = wyszukiwanie po słowach)
EMBEDDING_MODEL = "objects.embedding_model"

#: gotowe paczki i integracje: czy XBPM może pobierać katalog z portalu Calibrum (domyślnie nie, tylko na żądanie)
PACKS_ONLINE = "packs.online"

#: most (aplikacja ``bridge``) dla wyzwalaczy z internetu: czy jest uruchomiony i pod jakim adresem publicznym
#: (pusty = ``ABPM_BRIDGE_PUBLIC_URL``)
BRIDGE_ENABLED = "triggers.bridge_enabled"
BRIDGE_URL = "triggers.bridge_url"

#: API zewnętrzne dla aplikacji (ośmiornica na pulpicie, poczta, Salesforce, moduł ``external_api``): włączenie,
#: przepuszczanie przez most, adres XBPM w przeglądarce użytkownika (strona zgody, pusty = adres żądania),
#: dozwolone źródła CORS i adresy zwrotne klientów (po jednym w wierszu)
EXT_ENABLED = "external_api.enabled"
EXT_BRIDGE = "external_api.bridge"
EXT_WEB_URL = "external_api.web_url"
EXT_CORS = "external_api.cors_origins"
EXT_REDIRECTS_OUTLOOK = "external_api.redirects.xbpm-outlook"
EXT_REDIRECTS_GMAIL = "external_api.redirects.xbpm-gmail"
EXT_REDIRECTS_SALESFORCE = "external_api.redirects.xbpm-salesforce"
#: globalne przełączniki integracji aplikacji: wyłączona integracja chowa kanał w edytorze procesu
#: („Dostępny w aplikacjach”) i wycina procesy tego kanału z API aplikacji
EXT_CHANNELS_DESKTOP = "external_api.channels.desktop"
EXT_CHANNELS_MAIL = "external_api.channels.mail"
EXT_CHANNELS_SALESFORCE = "external_api.channels.salesforce"
EXT_CHANNELS_MOBILE = "external_api.channels.mobile"
#: funkcje ośmiornicy na pulpicie włącza administrator (domyślnie wyłączone): zadania z procesów do zatwierdzania
#: w aplikacji oraz pliki i obrazy dołączane do promptu
EXT_DESKTOP_WEB_BRIDGE = "external_api.desktop.web_bridge"
EXT_DESKTOP_TASKS = "external_api.desktop.tasks"
EXT_DESKTOP_FILES = "external_api.desktop.files"
#: rozmowy z agentami w aplikacji na pulpicie (agent musi mieć też włączone „Dostępny w aplikacji desktop”)
EXT_DESKTOP_AGENTS = "external_api.desktop.agents"
#: te same funkcje w aplikacji na telefon oraz powiadomienia push (przez Expo, Apple i Google, domyślnie wyłączone)
EXT_MOBILE_TASKS = "external_api.mobile.tasks"
EXT_MOBILE_FILES = "external_api.mobile.files"
EXT_MOBILE_AGENTS = "external_api.mobile.agents"
EXT_MOBILE_PUSH = "external_api.mobile.push"

#: wykonawcy agentów: Claude CLI, GitHub Copilot CLI, Cursor CLI, API zgodne z OpenAI
RUNTIMES = ("claude-cli", "copilot-cli", "cursor-cli", "openai-compatible")

#: aliasy modeli przyjmowane przez ``claude --model``
MODELS = ("sonnet", "opus", "haiku")

#: wygląd ośmiornicy agentów danego wykonawcy (strona agenta, Zatoka, czat): dodatek i oczy
OCTOPUS_ACCESSORIES = ("none", "glasses", "hat", "headphones", "bowtie")
OCTOPUS_EYES = ("normal", "sleepy", "star")


def octopus_key(runtime: str, part: str) -> str:
    return f"ui.octopus.{runtime}.{part}"


_OCTOPUS_LOOKS = tuple(
    d
    for rt in RUNTIMES
    for d in (
        SettingDef(octopus_key(rt, "accessory"), "choice", "none", choices=OCTOPUS_ACCESSORIES),
        SettingDef(octopus_key(rt, "eyes"), "choice", "normal", choices=OCTOPUS_EYES),
    )
)

REGISTRY: dict[str, SettingDef] = {
    d.key: d
    for d in (
        *_OCTOPUS_LOOKS,
        SettingDef(DEFAULT_MODEL, "choice", "sonnet", choices=MODELS),
        # limit dla całego klastra (ADR-005): przy kilku węzłach więcej niż na jednym serwerze
        SettingDef(MAX_PARALLEL_RUNS, "int", 2, minimum=1, maximum=100, advanced=True),
        SettingDef(LIMITS_ENABLED, "bool", True),
        SettingDef(RUN_TIMEOUT_MINUTES, "int", 30, minimum=1, maximum=240, advanced=True),
        SettingDef(MAX_DELEGATION_DEPTH, "int", 3, minimum=1, maximum=5, advanced=True),
        SettingDef(MAX_DELEGATIONS, "int", 20, minimum=1, maximum=100, advanced=True),
        SettingDef(FORK_ENABLED, "bool", False),
        SettingDef(CLAUDE_CLI_PATH, "path", "", advanced=True),
        SettingDef(LIVE_AGENT_LOG, "bool", True),
        SettingDef(LOOK, "choice", "sea", choices=LOOKS),
        SettingDef(LOOK_PHOTO, "bool", False),
        SettingDef(PAGE_PHOTO, "bool", False),
        SettingDef(CANVAS_PHOTO, "bool", False),
        SettingDef(CANVAS_STYLE, "choice", "standard", choices=CANVAS_STYLES),
        SettingDef(CANVAS_DIRECTION, "choice", "vertical", choices=CANVAS_DIRECTIONS),
        SettingDef(SEASON, "choice", "none", choices=SEASONS),
        SettingDef(THEME, "choice", "light", choices=THEMES),
        SettingDef(LOGO, "text", ""),
        SettingDef(OPENAI_BASE_URL, "url", ""),
        SettingDef(OPENAI_CREDENTIAL, "text", ""),
        SettingDef(OPENAI_DEFAULT_MODEL, "text", ""),
        SettingDef(OPENAI_CONTEXT_SIZE, "int", 0, minimum=0, maximum=2_000_000),
        SettingDef(COPILOT_CLI_PATH, "path", "", advanced=True, exe_names=COPILOT_NAMES),
        SettingDef(COPILOT_DEFAULT_MODEL, "text", ""),
        SettingDef(CURSOR_CLI_PATH, "path", "", advanced=True, exe_names=CURSOR_NAMES),
        SettingDef(CURSOR_DEFAULT_MODEL, "text", ""),
        SettingDef(OPENHANDS_PYTHON, "path", "", advanced=True, exe_names=PYTHON_NAMES),
        SettingDef(OPENHANDS_MAX_ITERATIONS, "int", 50, minimum=1, maximum=500, advanced=True),
        SettingDef(DEFAULT_RUNTIME, "choice", "claude-cli", choices=RUNTIMES),
        SettingDef(DEFAULT_EFFORT, "choice", "", choices=EFFORTS),
        SettingDef(GRAPHICS_STYLE, "longtext", DEFAULT_GRAPHICS_STYLE),
        SettingDef(ASSIST_EFFORT, "choice", "", choices=EFFORTS),
        SettingDef(PROCESS_EFFORT, "choice", "", choices=EFFORTS),
        SettingDef(DEFAULT_ERROR_PROCESS, "text", ""),
        SettingDef(MAX_PARALLEL_BRANCHES, "int", 5, minimum=1, maximum=50),
        SettingDef(LIBRARY_MAX_FILE_MB, "int", 25, minimum=1, maximum=1024),
        SettingDef(LIBRARY_RETENTION_DAYS, "int", 365, minimum=0, maximum=3650),
        SettingDef(REPAIR_ENABLED, "bool", True),
        SettingDef(IMMUNITY_BARRIER, "choice", "warn", choices=BARRIER_MODES),
        SettingDef(DOCTOR_AFTER_RUNS, "int", 10, minimum=0, maximum=1000),
        SettingDef(TWIN_ENABLED, "bool", False, advanced=True),
        SettingDef(COMPILER_ENABLED, "bool", False),
        SettingDef(COMPILER_MIN_TRACES, "int", 20, minimum=5, maximum=200),
        SettingDef(RESULTS_AI_DIGEST, "bool", True),
        SettingDef(REPAIR_AGENT, "text", ""),
        SettingDef(PAGE_LOOK, "choice", "plain", choices=PAGE_LOOKS),
        SettingDef(ASSIST_RUNTIME, "choice", "claude-cli", choices=RUNTIMES),
        SettingDef(ASSIST_MODEL, "text", "haiku"),
        SettingDef(QUERY_GUIDES, "texts", {}),
        SettingDef(CATALOG_COMMANDS, "texts", {}),
        SettingDef(PROCESS_RUNTIME, "choice", "", choices=("", *RUNTIMES)),
        SettingDef(PROCESS_MODEL, "text", ""),
        SettingDef(STYLE_RUNTIME, "choice", "", choices=("", *RUNTIMES)),
        SettingDef(STYLE_MODEL, "text", ""),
        SettingDef(STYLE_EFFORT, "choice", "", choices=EFFORTS),
        SettingDef(PAGE_HELPER_RUNTIME, "choice", "", choices=("", *RUNTIMES)),
        SettingDef(PAGE_HELPER_MODEL, "text", ""),
        SettingDef(PAGE_HELPER_EFFORT, "choice", "", choices=EFFORTS),
        SettingDef(EMBEDDING_MODEL, "text", ""),
        SettingDef(RELATIONS_AGENT_ENABLED, "bool", False),
        SettingDef(RELATIONS_AGENT_RUNTIME, "choice", "", choices=("", *RUNTIMES)),
        SettingDef(RELATIONS_AGENT_MODEL, "text", ""),
        SettingDef(RELATIONS_AGENT_PER_ROUND, "int", 5, minimum=1, maximum=50),
        SettingDef(RELATIONS_AGENT_DAILY, "int", 50, minimum=1, maximum=1000),
        SettingDef(PACKS_ONLINE, "bool", False),
        SettingDef(BRIDGE_ENABLED, "bool", False),
        SettingDef(BRIDGE_URL, "url", ""),
        SettingDef(EXT_ENABLED, "bool", False),
        SettingDef(EXT_BRIDGE, "bool", False),
        SettingDef(EXT_CHANNELS_DESKTOP, "bool", True),
        SettingDef(EXT_CHANNELS_MAIL, "bool", True),
        SettingDef(EXT_CHANNELS_SALESFORCE, "bool", True),
        SettingDef(EXT_CHANNELS_MOBILE, "bool", True),
        SettingDef(EXT_DESKTOP_WEB_BRIDGE, "bool", False),
        SettingDef(EXT_DESKTOP_TASKS, "bool", False),
        SettingDef(EXT_DESKTOP_FILES, "bool", False),
        SettingDef(EXT_DESKTOP_AGENTS, "bool", False),
        SettingDef(EXT_MOBILE_TASKS, "bool", False),
        SettingDef(EXT_MOBILE_FILES, "bool", False),
        SettingDef(EXT_MOBILE_AGENTS, "bool", False),
        SettingDef(EXT_MOBILE_PUSH, "bool", False),
        SettingDef(EXT_WEB_URL, "url", ""),
        SettingDef(EXT_CORS, "urls", ""),
        SettingDef(EXT_REDIRECTS_OUTLOOK, "urls", ""),
        SettingDef(EXT_REDIRECTS_GMAIL, "urls", ""),
        SettingDef(EXT_REDIRECTS_SALESFORCE, "urls", ""),
    )
}


def get_def(key: str) -> SettingDef | None:
    return REGISTRY.get(key)
