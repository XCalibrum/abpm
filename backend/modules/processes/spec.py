# SPDX-License-Identifier: LicenseRef-ABPM
"""Definicja procesu = poole agentów + kroki + przejścia (PLAN-REALIZACJI, „Proces”).

Człowiek nie ma własnego poola: wchodzi do procesu przez zadanie agenta — gdy agent może go dopytać
(``ask_human``) albo gdy wynik zadania wymaga jego akceptacji (``approval``) — albo przez zadanie manualne
(``manual``, pool systemowy), które człowiek wykonuje sam, wypełniając formularz.

Struktura (typy, długości, unikalne identyfikatory) jest walidowana przy zapisie — błąd = 422.
Poprawność grafu (start, koniec, ścieżki, przejścia zależne od rodzaju kroku) sprawdza
``validation.py``; jej uwagi nie blokują zapisu (proces buduje się krok po kroku), blokują
dopiero uruchomienie (A15).
"""

from __future__ import annotations

from typing import Any, Literal, Self

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    SerializerFunctionWrapHandler,
    field_validator,
    model_serializer,
    model_validator,
)

from app.core.filter_expr import FilterGroup, Op
from modules.agents import ToolScope
from modules.forms import Form, FormField

IDENT = r"^[a-z][a-z0-9_]{0,39}$"

StepKind = Literal[
    "task",
    "manual",
    "review",
    "gate",
    "wait",
    "subprocess",
    "object_save",
    "object_read",
    "service_call",
    "script",
    "publish",
    "loop",
    "loop_end",
    "fork",
    "join",
    "end",
]
EdgeKind = Literal["next", "rework", "error"]
#: ``process``: proces pomocniczy, uruchamia go tylko inny proces (krok „Uruchom proces”),
#: ``form``: proces wypełniany z formularza (usługa wyzwalająca „Formularz”), poza tym jak ``manual``,
#: ``object``: proces dla rekordu obiektu (parametr „Rekord obiektu”). Harmonogram to zwykłe zdarzenie.
TriggerKind = Literal["manual", "form", "event", "object", "process"]
#: przedrostek wartości parametru podprocesu, którą buduje AI według opisu (``ask:opis``)
ASK_PREFIX = "ask:"
#: obsługa błędu przebiegu: ustawienie systemowe, własny proces albo nic
ErrorHandling = Literal["default", "process", "none"]

#: kroki z przejściem ``rework``: zadanie — „gdy odrzucone / do poprawki” (dowolny krok; bez przejścia odrzucony
#: wynik wraca do tego samego zadania z uwagami), oczekiwanie — ponowienie wcześniejszego kroku
REWORK_SOURCES = frozenset({"task", "wait", "review"})
#: identyfikator poola systemowego — tworzy go i usuwa edytor, mieści kroki bez agenta (oczekiwanie, zadanie manualne)
SYSTEM_POOL = "system"
#: rodzaje kroków, które stoją wyłącznie w poolu systemowym
SYSTEM_KINDS = frozenset(
    {
        "wait",
        "manual",
        "review",
        "subprocess",
        "object_save",
        "object_read",
        "service_call",
        "script",
        "publish",
        "loop",
        "loop_end",
        "fork",
        "join",
    }
)
#: kroki pracujące na obiektach (A22): zapis i odczyt rekordów
OBJECT_KINDS = frozenset({"object_save", "object_read"})
#: pętla: krok „loop” otwiera ją, „loop_end” (``loop_of`` = id otwierającego) zamyka. Kroki między nimi
#: powtarzają się dla każdego elementu listy albo zadaną liczbę razy (najwyżej ``loop_max``)
LOOP_KINDS = frozenset({"loop", "loop_end"})
#: twardy limit przejść jednej pętli, żeby proces nie zajął serwera
LOOP_HARD_MAX = 1000


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Pool(_Strict):
    """Tor procesu: praca jednego agenta albo pool systemowy (``system`` — tylko oczekiwania, bez agenta).
    ``error`` = ścieżka błędu: tu trafia proces, gdy krok się nie uda (A15); kroki nie muszą być osiągalne
    ze startu, wejściem jest krok bez przejść do niego."""

    id: str = Field(pattern=IDENT)
    name: str = Field(default="", max_length=80)
    agent_id: str | None = Field(default=None, min_length=1, max_length=36)
    system: bool = False
    error: bool = False

    @model_validator(mode="after")
    def _owner(self) -> Self:
        if self.system and (self.agent_id or self.error):
            raise ValueError("Ścieżka systemowa nie ma agenta i nie jest ścieżką błędu")
        if not self.system and not self.agent_id:
            raise ValueError("Tor wymaga wybranego agenta")
        return self


def _object_field(step: dict[str, Any]) -> dict[str, Any]:
    """Dawny ``object_form`` kroku (osobna sekcja) jako element „Obiekt” na początku formularza."""
    old = step.pop("object_form")
    if not isinstance(old, dict):
        return step
    field: dict[str, Any] = {
        "key": "obiekt",
        "label": "Obiekt",
        "type": "object",
        "object_id": old.get("object_id") or "",
        "records_from": old.get("records_from") or "",
        "save": old.get("save", True),
    }
    if old.get("key_field") and not field["records_from"]:
        condition = {"field": old["key_field"], "op": "eq", "value": old.get("key_source") or ""}
        field["filters"] = {"op": "and", "items": [condition]}
    form = step.get("form")
    sections = list(form.get("sections") or []) if isinstance(form, dict) else []
    step["form"] = {
        **(form if isinstance(form, dict) else {}),
        "sections": [{"title": "", "columns": 1, "fields": [field]}, *sections],
    }
    return step


MAX_MATCH_RULES = 8


class MatchRule(_Strict):
    """Reguła zaawansowanego odszukania rekordu (krok zapisu ``upsert``): warunek wyszukania (drzewo filtrów, wartości
    jak w ``record_map``) i co zrobić z wynikiem. Brak trafień zawsze przechodzi do następnej reguły."""

    filters: FilterGroup = Field(default_factory=FilterGroup)
    #: znaleziono jeden rekord: zaktualizuj go, pomiń zapis albo zatrzymaj krok z błędem
    on_one: Literal["update", "skip", "fail"] = "update"
    #: znaleziono kilka: zaktualizuj pierwszy, zatrzymaj z błędem albo przejdź do następnej reguły
    on_many: Literal["update_first", "fail", "next"] = "update_first"


def _status_source(expr: str) -> dict[str, str] | None:
    """Wyrażenie dawnego statusu publikacji jako źródło pola formularza (``None``: nie da się przenieść)."""
    kind, _, rest = expr.partition(":")
    head, _, tail = rest.partition(".")
    if not expr or not rest:
        return None
    if kind == "const":
        return {"source": "const", "value": rest}
    if kind == "input":
        return {"source": "input", "path": rest}
    if kind == "step":
        return {"source": "step", "step": rest, "part": "summary"}
    if kind == "field" and tail:
        return {"source": "step", "step": head, "part": "field", "field": tail}
    if kind == "data":
        return {"source": "step", "step": head, "part": "data", "path": tail}
    if kind == "tool" and tail:
        operation, _, path = tail.partition(".")
        return {
            "source": "step",
            "step": head,
            "part": "tool_response",
            "operation": operation,
            "path": path,
        }
    return None


class Assignees(_Strict):
    """Kto poza osobami z dostępem do procesu widzi zadanie człowieka z tego kroku (osoby i grupy)."""

    user_ids: list[str] = Field(default_factory=list, max_length=50)
    group_ids: list[str] = Field(default_factory=list, max_length=20)
    #: True = zadanie widzą tylko wskazane osoby i grupy (oraz administrator), nie wszyscy z dostępem do procesu
    only: bool = False
    #: osoby i grupy z danych przebiegu: ``input:<parametr>`` (parametr typu „Użytkownik” albo „Grupa”),
    #: ``field:<krok>.<pole>`` albo ``data:<krok>.<ścieżka>``; wartość to id osoby albo grupy (albo ich lista)
    sources: list[str] = Field(default_factory=list, max_length=10)
    #: True = każda wskazana osoba (także każdy członek grupy) dostaje własne zadanie, krok czeka na wszystkie;
    #: False = jedno wspólne zadanie, rozstrzyga je pierwsza osoba
    split: bool = False

    @field_validator("sources")
    @classmethod
    def _sources(cls, raw: list[str]) -> list[str]:
        kept = list(dict.fromkeys(x.strip() for x in raw if x.strip()))
        for x in kept:
            if x.split(":", 1)[0] not in ("input", "field", "data") or len(x) > 300:
                raise ValueError(
                    "Źródło osób: input:<parametr>, field:<krok>.<pole> albo data:<krok>.<ścieżka>"
                )
        return kept

    @property
    def given(self) -> bool:
        return bool(self.user_ids or self.group_ids or self.sources)


class Rule(_Strict):
    """Warunek gałęzi bramki liczony z danych przebiegu, bez agenta. Wygrywa pierwsza pasująca gałąź w kolejności
    przejść. Brak wartości nie spełnia żadnego warunku, wtedy proces idzie drogą „w pozostałych przypadkach”.
    """

    source: str = Field(
        min_length=1,
        max_length=300,
        description="Źródło wartości z kroku przed bramką: data:<krok>.<ścieżka>, tool:<krok>.<operacja>.<ścieżka>, "
        "field:<krok>.<pole>, step:<krok>, input:<parametr> albo system:<nazwa>",
    )
    op: Op = "eq"
    value: str = Field(
        default="",
        max_length=200,
        description="Oczekiwana wartość. Tekst porównywany bez rozróżniania wielkości liter, liczby i daty po wartości.",
    )
    #: oczekiwana wartość z danych przebiegu zamiast stałej (źródło jak ``source``), np. słowo z bieżącego elementu pętli
    value_from: str = Field(default="", max_length=300)


class ElementRef(_Strict):
    """Wskazany w zadaniu element XBPM: agent dostaje go do czytania (z prawami osoby uruchamiającej proces)."""

    kind: Literal["object", "page", "form", "process"]
    id: str = Field(min_length=1, max_length=36)
    #: nazwa z chwili wskazania (do pokazania, gdy elementu już nie ma)
    name: str = Field(default="", max_length=200)


class Step(_Strict):
    """Krok w poolu. Położenie na kanwie wynika z grafu (autolayout F06) — nie jest zapisywane."""

    id: str = Field(pattern=IDENT)
    pool: str = Field(pattern=IDENT)
    kind: StepKind
    title: str = Field(min_length=1, max_length=160)
    #: zadanie: dodatkowy focus w tym procesie (cel pracy agenta jest w jego definicji) · przegląd: kryteria
    #: · bramka: pytanie, które rozstrzyga gałąź · oczekiwanie, koniec: puste
    instructions: str = Field(default="", max_length=20_000)
    #: zadanie: wskazane elementy XBPM (dane obiektu, strona, formularz, proces)
    refs: list[ElementRef] = Field(default_factory=list, max_length=10)
    #: zadanie: agent może dopytać człowieka o doprecyzowanie (A16)
    ask_human: bool = False
    #: zadanie: człowiek akceptuje wynik przed dalszym krokiem; odrzucenie = poprawka w tym kroku (A16)
    approval: bool = False
    #: zadanie: ile razy najwyżej wraca do poprawki (potem decyduje człowiek — A16);
    #: oczekiwanie z ponowieniem: ile razy najwyżej ponawia, potem idzie dalej
    max_rounds: int = Field(default=3, ge=1, le=10)
    #: zadanie: agent dostaje w tym kroku tylko wskazane narzędzia MCP i usług (None = wszystkie swoje)
    scope: ToolScope | None = None
    #: zadanie z zakresem: gdy agent zgłosi brak narzędzi, krok idzie dalej z pełnym zakresem agenta
    scope_fallback: bool = True
    #: oczekiwanie: ile minut proces stoi (najwyżej 30 dni)
    wait_minutes: int = Field(default=5, ge=1, le=43_200)
    #: zadanie manualne: formularz, który wypełnia człowiek (``instructions`` = polecenie dla niego)
    form: Form = Field(default_factory=Form)
    #: podgląd i akceptacja: czy człowiek może odrzucić dane (False = jeden przycisk „Dalej”)
    allow_reject: bool = True
    #: zadanie manualne i podgląd: komu przydzielić zadanie (poza osobami z dostępem do procesu)
    assignees: Assignees = Field(default_factory=Assignees)
    #: zadanie manualne „do odhaczenia”: człowiek widzi tytuł i treść (``instructions``) i potwierdza przyciskiem
    #: „Zrobione”, bez formularza
    ack: bool = False
    #: zadanie manualne i podgląd: aplikacje (ośmiornica na pulpicie) pokazują nowe zadanie jako powiadomienie
    #: systemowe
    notify: bool = False
    #: podproces: proces uruchamiany z tego kroku (``instructions`` = opis wejścia dla niego)
    process_id: str | None = Field(default=None, min_length=1, max_length=36)
    #: podproces: nazwa pola wejścia → krok, którego wynik je zasila (np. ``{"klient": "krok_1"}``)
    input_map: dict[str, str] = Field(default_factory=dict, max_length=20)
    #: podproces, tryb prosty: polecenie, według którego AI buduje wartości parametrów podprocesu
    #: (schemat ``inputs`` podprocesu i opisy pól), np. „Przekaż dane klienta z poprzedniego kroku”
    param_prompt: str = Field(default="", max_length=4000)
    #: podproces, tryb zaawansowany: klucz parametru → źródło (``input:``, ``step:``, ``field:``, ``data:``,
    #: ``const:``) albo ``ask:<opis dla AI>``
    param_map: dict[str, str] = Field(default_factory=dict, max_length=50)
    #: podproces: ile minut najwyżej czekać na jego wynik (potem krok kończy się błędem)
    timeout_minutes: int | None = Field(default=None, ge=1, le=43_200)  # None = bez limitu
    #: zapis/odczyt obiektu: obiekt (A22), na którym pracuje krok
    object_id: str | None = Field(default=None, min_length=1, max_length=36)
    #: zapis: ``create`` zawsze dodaje rekord, ``upsert`` aktualizuje rekord o tej samej wartości pola ``record_key``
    record_mode: Literal["create", "upsert"] = "create"
    record_key: str = Field(default="", max_length=40)
    #: zapis ``upsert``: dalsze pola dopasowania w kolejności (np. telefon, potem e-mail), pierwszy trafiony aktualizuje,
    #: brak trafień tworzy rekord. Puste = tylko ``record_key``. Pola muszą być unikalne albo filtrowalne
    #: zapis wieloma wierszami: pomija wiersz, gdy to pole z ``record_map`` ma pustą wartość (np. opcjonalna rola)
    record_skip_empty: str = Field(default="", max_length=40)
    record_keys: list[str] = Field(default_factory=list, max_length=5)
    #: zapis ``upsert``, tryb zaawansowany: reguły dopasowania po kolei (zastępują ``record_key`` + ``record_keys``),
    #: a gdy żadna nie trafi, ``record_match_fallback``: dodaj nowy rekord, pomiń zapis albo zatrzymaj z błędem.
    #: Pusta lista = tryb prosty (stare procesy wczytują się bez zmian)
    record_match: list[MatchRule] = Field(default_factory=list, max_length=MAX_MATCH_RULES)
    record_match_fallback: Literal["create", "skip", "fail"] = "create"
    #: zapis: klucz pola obiektu → skąd wziąć wartość (``input:klucz``, ``step:id``, ``field:id.klucz``,
    #: ``row:kolumna``, ``const:tekst``); odczyt: nieużywane
    record_map: dict[str, str] = Field(default_factory=dict, max_length=50)
    #: zapis: skąd wziąć wiele wierszy (``step:id`` = tabela z wyniku agenta, ``field:id.klucz`` = tabela z formularza);
    #: pusty = jeden rekord. Kolumny wiersza są dostępne jako ``row:kolumna``
    record_rows: str = Field(default="", max_length=120)
    #: odczyt: wyrażenie filtra (grupy I/LUB z warunkami ``{"field", "op", "value"}``, wartość jak w ``record_map``;
    #: dawna lista z ``group`` wczytuje się jako drzewo) i największa liczba wierszy
    record_filters: FilterGroup = Field(default_factory=FilterGroup)
    record_limit: int = Field(default=50, ge=1, le=200)
    #: odczyt: kolejność rekordów, ``random`` = losowe rekordy spośród pasujących (np. pytania quizu)
    record_order: Literal["default", "random"] = "default"
    #: pętla (``loop``): ``list`` = raz dla każdego elementu listy ``loop_items``, ``count`` = ``loop_count`` razy
    #: (albo liczba ze źródła ``loop_count_from``). Zawsze najwyżej ``loop_max`` przejść
    loop_mode: Literal["list", "count"] = "list"
    loop_items: str = Field(default="", max_length=300)
    loop_count: int = Field(default=3, ge=1, le=LOOP_HARD_MAX)
    loop_count_from: str = Field(default="", max_length=300)
    loop_max: int = Field(default=100, ge=1, le=LOOP_HARD_MAX)
    #: koniec pętli (``loop_end``): id kroku, który otwiera pętlę
    loop_of: str = Field(default="", max_length=40)
    #: rozgałęzienie (``fork``): wszystkie przejścia „dalej” idą równolegle, nazwy gałęzi w kolejności przejść
    branch_names: list[str] = Field(default_factory=list, max_length=10)
    #: rozgałęzienie: blokuj zapisywane rekordy do „Połącz” i cofnij zapisy przy błędzie
    transaction: bool = False
    #: transakcja: ile sekund najwyżej czekać na zablokowany rekord
    lock_timeout_seconds: int = Field(default=300, ge=1, le=86_400)
    #: połączenie (``join``): ``all`` czeka na wszystkie gałęzie, ``first`` idzie dalej po pierwszej udanej
    join_mode: Literal["all", "first"] = "all"
    #: dawne definicje końca pętli: zachowane wyłącznie do wykonania istniejących procesów
    loop_check: Rule | None = None
    #: wywołanie usługi (A07) bez agenta: usługa, nazwa jej operacji i skąd brać wartości argumentów. Klucz to nazwa
    #: parametru operacji, ``body`` (całe ciało, źródło zwraca obiekt) albo ``body.pole.podpole`` (jedno pole ciała);
    #: wartość to źródło jak w ``record_map`` (``input:``, ``step:``, ``field:``, ``data:``, ``tool:``, ``const:``, ``tpl:``)
    service_id: str | None = Field(default=None, min_length=1, max_length=36)
    service_operation: str = Field(default="", max_length=64)
    #: środowisko wywołania: puste = domyślne usługi, ``const:production`` albo źródło (``input:``, ``step:``…),
    #: którego wartość to nazwa środowiska (``test``, ``Testowe``…)
    service_environment: str = Field(default="", max_length=200)
    call_params: dict[str, str] = Field(default_factory=dict, max_length=100)
    #: wyjątek od poczekalni (A41): wywołania z tego kroku, także agenta, wychodzą od razu
    skip_hold: bool = False
    #: skrypt (bez agenta i tokenów): kod Starlark z funkcją ``main(data)`` i skąd brać wartości ``data`` (nazwa →
    #: źródło jak w ``record_map``). Słownik zwrócony przez ``main`` to dane kroku (``data:<krok>.<pole>``)
    script: str = Field(default="", max_length=20_000)
    script_inputs: dict[str, str] = Field(default_factory=dict, max_length=30)
    #: publikacja wyniku: rekord, do którego należy wynik (``object_id`` + pole ``record_key``, wartość z tego źródła),
    #: status wyniku (``const:tekst`` albo źródło) i dodatkowe teksty do wyszukiwania (np. numer firmy, CreditRequestNo)
    result_subject: str = Field(default="", max_length=200)
    #: dawny status wyniku. Nowy zapis to pole formularza typu ``status``, tu zostaje tylko wyrażenie, którego nie da
    #: się przenieść (np. ``tpl:``)
    result_status: str = Field(default="", max_length=200)
    result_search: list[str] = Field(default_factory=list, max_length=6)
    #: publikacja: ``False`` = każde wejście w krok tworzy nowy wynik, ``True`` = aktualizuje wcześniejszy wynik tego
    #: kroku powiązany z tym samym rekordem (``object_id`` + ``record_key`` = ``result_subject``)
    result_update: bool = False
    #: aktualizacja bez znalezionego wyniku: ``create`` tworzy nowy, ``error`` zatrzymuje krok z błędem
    result_missing: Literal["create", "error"] = "create"

    @model_validator(mode="before")
    @classmethod
    def _drop_proof(cls, data: Any) -> Any:
        """Definicje zapisane w wersji 0.4.9 mają pole usuniętej funkcji „Wynik z dowodem”."""
        # kopia: wejściem bywa ``Process.spec``, a z niego liczy się wersja zapisu (``app.core.revision``)
        if isinstance(data, dict) and "proof" in data:
            return {k: v for k, v in data.items() if k != "proof"}
        return data

    @model_validator(mode="before")
    @classmethod
    def _legacy_object_form(cls, data: Any) -> Any:
        if not isinstance(data, dict) or "object_form" not in data:
            return data
        return _object_field(dict(data))

    @model_validator(mode="before")
    @classmethod
    def _legacy_publish(cls, data: Any) -> Any:
        """Stara publikacja: ustawiony klucz rekordu = aktualizacja włączona, status przeniesiony do pola formularza."""
        if not isinstance(data, dict) or data.get("kind") != "publish":
            return data
        out = dict(data)
        if "result_update" not in out and out.get("result_subject"):
            out["result_update"] = True
        status = out.get("result_status") or ""
        form = out.get("form")
        source = _status_source(status) if isinstance(status, str) else None
        if source is not None and (form is None or isinstance(form, dict)):
            form = dict(form or {})
            sections = [dict(sec) for sec in form.get("sections") or []] or [
                {"title": "", "fields": []}
            ]
            keys = {
                f.get("key")
                for sec in sections
                for f in sec.get("fields") or []
                if isinstance(f, dict)
            }
            key, n = "status", 2
            while key in keys:
                key, n = f"status_{n}", n + 1
            field = {"key": key, "label": "Status", "type": "status", "required": False, **source}
            sections[0] = {**sections[0], "fields": [field, *(sections[0].get("fields") or [])]}
            out["form"] = {**form, "sections": sections}
            out["result_status"] = ""
        return out


class Edge(_Strict):
    """Przejście. ``rework``: z zadania — droga, gdy wynik odrzucono (człowiek albo agent-recenzent),
    z oczekiwania — ponowienie wcześniejszego kroku. ``error``: z dowolnego kroku poza końcem — dokąd idzie
    proces, gdy ten krok zawiedzie (najwyżej jedna). ``condition`` — tylko
    z bramki: warunek słowami (rozstrzyga go silnik, A15); pusty = „w pozostałych przypadkach”. W bramce „wszystkimi
    naraz” (``fork``) warunek należy do gałęzi: bez ``condition`` i ``when`` gałąź rusza zawsze."""

    id: str = Field(pattern=IDENT)
    source: str = Field(pattern=IDENT)
    target: str = Field(pattern=IDENT)
    kind: EdgeKind = "next"
    condition: str = Field(default="", max_length=500)
    #: tylko z bramki: warunek z danych zamiast słownego; bramka jedną drogą ma albo jedne, albo drugie,
    #: a w ``fork`` rodzaj wybiera się osobno dla każdej gałęzi
    when: Rule | None = None


class Trigger(_Strict):
    """Bloczek startowy: co uruchamia proces. ``manual`` człowiek z czatu (po rozmowie), ``event`` zdarzenie
    o nazwie ``event`` (też z harmonogramu), ``form`` formularz z usługi wyzwalającej, ``object`` rekord obiektu ``object_id``, ``process`` tylko inny
    proces. Kompletność (nazwa zdarzenia, obiekt) sprawdza ``validation.py``."""

    kind: TriggerKind = "manual"
    event: str = Field(default="", max_length=120)
    #: rodzaj ``object``: obiekt, którego rekord dostaje proces
    object_id: str = Field(default="", max_length=36)
    #: wartości parametrów wejściowych procesu (``inputs``) przekazywane przy uruchomieniu ze zdarzenia
    params: dict[str, Any] = Field(default_factory=dict, max_length=50)

    @model_validator(mode="before")
    @classmethod
    def _drop_schedule(cls, data: Any) -> Any:
        """Dawny start „Harmonogram” czyta się jako start ręczny (przeniosły go migracje 0054 i 0064), a klucze
        ``schedule`` i ``service_id`` z zapisanych definicji i przebiegów są pomijane."""
        if not isinstance(data, dict):
            return data
        if data.get("kind") == "schedule":
            data = {**data, "kind": "manual", "params": {}}
        return {k: v for k, v in data.items() if k not in ("schedule", "service_id")}


#: aplikacje zewnętrzne, z których można uruchomić proces (``external_api``): ośmiornica na pulpicie, poczta,
#: Salesforce, aplikacja na telefon
ChannelKind = Literal["desktop", "mail", "salesforce", "mobile"]
CHANNEL_KINDS: tuple[ChannelKind, ...] = ("desktop", "mail", "salesforce", "mobile")


class MailMap(_Strict):
    """Do których parametrów wejściowych trafiają części otwartej wiadomości (pusty klucz = nigdzie)."""

    subject: str = Field(default="", max_length=40)
    body: str = Field(default="", max_length=40)
    sender: str = Field(default="", max_length=40)
    attachments: str = Field(default="", max_length=40)

    def keys(self) -> dict[str, str]:
        return {k: v for k, v in self.model_dump().items() if v}


class Channel(_Strict):
    """Proces dostępny w aplikacji zewnętrznej. Widzi go tylko ten, kto widzi proces w XBPM."""

    kind: ChannelKind
    #: parametr wejściowy, do którego trafia tekst (zaznaczenie na pulpicie, opis z Salesforce); pusty = dane wejściowe
    input_key: str = Field(default="", max_length=40)
    #: mapowanie poczty (tylko ``mail``)
    mail: MailMap = Field(default_factory=MailMap)
    #: wynik wraca od razu do aplikacji (dymek z wynikiem), bez przechodzenia do XBPM
    show_result: bool = False


#: najwięcej punktów kontrolnych jednego procesu
MAX_CHECKPOINTS = 20


class Checkpoint(_Strict):
    """Punkt kontrolny: linia pozioma na procesie. W tym miejscu agent sprawdza dotychczasowe przejście, a
    poprawki danych zatwierdza człowiek. Które przejścia przecina linia, liczy ``checkpoints.cut``."""

    id: str = Field(pattern=IDENT)
    title: str = Field(default="Punkt kontrolny", min_length=1, max_length=160)
    #: kroki tuż nad linią (razem z poprzednikami tworzą to, co sprawdza punkt)
    after: list[str] = Field(default_factory=list, max_length=200)
    #: co sprawdzić (liczby, dane, przebytą drogę)
    instructions: str = Field(default="", max_length=20_000)
    #: agent sprawdzający, pusty = agent pierwszego toru procesu
    agent_id: str | None = Field(default=None, min_length=1, max_length=36)
    #: model tylko dla tego punktu (np. mocniejszy niż w krokach), pusty = model agenta
    model: str = Field(default="", max_length=120)
    #: kto rozstrzyga poprawki (jak w zadaniu manualnym), puste = osoby z dostępem do procesu
    assignees: Assignees = Field(default_factory=Assignees)
    #: aplikacje pokazują nowe zadanie jako powiadomienie systemowe
    notify: bool = False


class ProcessSpec(_Strict):
    name: str = Field(min_length=1, max_length=120)
    description: str = Field(default="", max_length=2000)
    pools: list[Pool] = Field(default_factory=list, max_length=20)
    steps: list[Step] = Field(default_factory=list, max_length=200)
    edges: list[Edge] = Field(default_factory=list, max_length=500)
    #: pierwszy krok procesu (po bloczku startowym)
    start: str | None = Field(default=None, pattern=IDENT)
    trigger: Trigger = Field(default_factory=Trigger)
    #: parametry wejściowe procesu: proste pola, których wartości podaje się przy uruchomieniu
    #: (trafiają do agentów jako informacja o zadaniu)
    inputs: Form = Field(default_factory=Form)
    #: co uruchomić po błędzie przebiegu: ``default`` proces z Ustawień, ``process`` proces
    #: ``error_process_id``, ``none`` nic
    error_handling: ErrorHandling = "default"
    error_process_id: str | None = Field(default=None, max_length=36)
    #: „Dostępny w”: aplikacje zewnętrzne, z których można uruchomić proces (każdy rodzaj najwyżej raz)
    channels: list[Channel] = Field(default_factory=list, max_length=len(CHANNEL_KINDS))
    #: punkty kontrolne (linie poziome między krokami)
    checkpoints: list[Checkpoint] = Field(default_factory=list, max_length=MAX_CHECKPOINTS)
    #: A46: agenci tego procesu mogą używać powłoki i komend lokalnych także po przeczytaniu danych spoza firmy.
    #: Domyślnie nie. Włącza tylko człowiek (``service.create`` i ``service.update`` z ``allow_shell``)
    foreign_shell: bool = Field(
        default=False,
        description="Powłoka i komendy lokalne także po przeczytaniu danych spoza firmy. Włącza tylko człowiek w "
        "edytorze procesu, narzędzia Budowniczego tego nie zrobią.",
    )

    @model_serializer(mode="wrap")
    def _omit_off(self, handler: SerializerFunctionWrapHandler) -> dict[str, Any]:
        """Wyłączone ustawienie nie trafia do zapisu, więc dotychczasowe definicje zostają bez zmian."""
        data: dict[str, Any] = handler(self)
        if not self.foreign_shell:
            data.pop("foreign_shell", None)
        return data

    def channel(self, kind: str) -> Channel | None:
        return next((c for c in self.channels if c.kind == kind), None)

    @model_validator(mode="before")
    @classmethod
    def _drop_public(cls, data: Any) -> Any:
        """Dawny formularz zewnętrzny (``public``) usunięto, a w zapisanych procesach klucz może jeszcze być."""
        if isinstance(data, dict) and "public" in data:
            return {k: v for k, v in data.items() if k != "public"}
        return data

    @model_validator(mode="after")
    def _object_input(self) -> Self:
        """Start „Z obiektu” zawsze ma parametr z rekordem tego obiektu (dodawany na początek, gdy go brak)."""
        oid = self.trigger.object_id
        if self.trigger.kind != "object" or not oid:
            return self
        if any(f.type == "record" and f.object_id == oid for f in self.inputs.all_fields()):
            return self
        record = FormField(label="Rekord", type="record", object_id=oid)
        rest = [s.model_dump() for s in self.inputs.sections if s.fields]
        self.inputs = Form.model_validate({"sections": [{"fields": [record.model_dump()]}, *rest]})
        return self

    @model_validator(mode="after")
    def _unique_ids(self) -> Self:
        kinds = [c.kind for c in self.channels]
        if len(kinds) != len(set(kinds)):
            raise ValueError("Kanał aplikacji występuje dwa razy")
        for what, ids in (
            ("poola", [p.id for p in self.pools]),
            ("kroku", [s.id for s in self.steps]),
            ("przejścia", [e.id for e in self.edges]),
            ("punktu kontrolnego", [c.id for c in self.checkpoints]),
        ):
            if len(ids) != len(set(ids)):
                raise ValueError(f"Identyfikator {what} występuje dwa razy")
        return self

    def step(self, step_id: str) -> Step | None:
        return next((s for s in self.steps if s.id == step_id), None)

    def pool(self, pool_id: str) -> Pool | None:
        return next((p for p in self.pools if p.id == pool_id), None)

    def outgoing(self, step_id: str, kind: EdgeKind | None = None) -> list[Edge]:
        return [e for e in self.edges if e.source == step_id and kind in (None, e.kind)]

    def incoming(self, step_id: str) -> list[Edge]:
        return [e for e in self.edges if e.target == step_id]

    def checkpoint(self, checkpoint_id: str) -> Checkpoint | None:
        return next((c for c in self.checkpoints if c.id == checkpoint_id), None)

    def agent_ids(self) -> list[str]:
        """Agenci torów i punktów kontrolnych (tory pierwsze)."""
        found = [p.agent_id for p in self.pools if p.agent_id]
        found += [c.agent_id for c in self.checkpoints if c.agent_id and c.agent_id not in found]
        return found
