# A10 — agents (agenci z bloczków)

> Wspólne ustalenia: [AGENT-COMMON.md](../../../docs/AGENT-COMMON.md) · status: PROGRESS.md

**wersja kontraktu:** 0.8.0 · **Źródło:** nowy (aplikacja nie zawiera gotowych agentów — szablony A19).

## (a) Cel
Katalog agentów składanych z bloczków i biblioteka (skille, źródła wiedzy) wspólna dla agentów;
konfiguracja gotowa do uruchomienia przez A09.

## (b) Kontrakt
**provides:** zob. `manifest.json` — `AgentSpec`, `compose`/`system_prompt`, `get_version`, encje, API.
**requires:** A03, A04, A08 (katalog narzędzi i serwery MCP), core · **api_requires:** A03

## (c) Jak działa
1. Bloczki: tożsamość (nazwa, rola, opis, awatar kolor+wariant), model (`null` = domyślny z
   Ustawień), effort (`null` = domyślny CLI; low…max, `--effort` / `--reasoning-effort`), skille (identyfikatory z biblioteki), narzędzia
   (operacje usług po `service_id`+`operation`; serwery MCP — wszystkie albo wybrane narzędzia;
   grupy wbudowane: pliki odczyt/zapis, polecenia, internet), wiedza (identyfikatory z biblioteki —
   inicjalizacja w A12), opcjonalne poświadczenie dla źródeł URL/repo, zasady
   (na co zwracać uwagę / czym się kierować / gdy coś pójdzie nie tak),
   pamięć (pamiętający/zapominalski + anonimizacja — A12/A13), forma wyniku.
2. `PUT` zapisuje całą konfigurację; zmiana = nowa wersja (`agent_versions`), A09 przypina wersję.
3. Odwołania sprawdzane przy zapisie (422 z `path`); usunięta później usługa → narzędzie `missing`.
4. Biblioteka (`/api/skills`, `/api/knowledge`): skill = instrukcje + narzędzia usług + wymagane serwery MCP
   + wymagane źródła wiedzy + forma wyniku; agent dostaje narzędzia (`effective_tools`), całe wymagane
   serwery MCP (`effective_mcp_servers`) i całe wymagane źródła wiedzy (`effective_knowledge`) wraz ze skillem.
   Wybrane bezpośrednio przez agenta wiedze i wiedza z skilli tworzą deduplikowaną listę; wiedza skilla
   jest zablokowana do odznaczenia w edytorze agenta. Wymóg wiedzy skilla wygrywa nad bezpośrednim
   zawężeniem agenta.
   W edytorze agenta te MCP i ich narzędzia są zaznaczone i zablokowane.
   Zmiana w bibliotece działa od razu u wszystkich agentów (wersja agenta przypina tylko wybór).
   Usunięcie używanego elementu → 409.
   Szczegóły skillu i źródła wiedzy zwracają nazwy oraz id agentów; endpoint użycia MCP
   zwraca te same dane i uwzględnia bezpośredni wybór serwera oraz wybór skilla, który go wymaga.
   Migracja `0009` przeniosła skille/wiedzę zapisane wcześniej w agentach.
   Poświadczenia źródeł wiedzy są sprawdzane i blokują usunięcie użytego sekretu; pobieranie URL/repo
   przez runtime nie jest jeszcze obsługiwane (runtime przekazuje tylko źródła katalogowe do CLI).
5. Sub-agenci (`sub_agents`, do 10): agent może delegować zadania innym agentom z katalogu. Zapis sprawdza
   istnienie, brak samego siebie i brak cykli (także pośrednich). Agent użyty jako sub-agent ma `used_by_agents`
   (ikonka na karcie), jego usunięcie daje 409 dopóki nie zostanie odpięty. Samą delegację wykonuje runtime (A09).
6. Prompt systemowy: rola → zasady → umiejętności (z nazwami narzędzi MCP) → forma wyniku → reguły
   pracy (pytaj człowieka o brakujące dane, podsumowanie na końcu).

## (d) Granice — czego moduł NIE robi
- Nie uruchamia agenta (A09), nie inicjalizuje wiedzy (A12), nie zawiera gotowych agentów (A19).

## (e) Kryteria akceptacji i testy
- [x] wyjście Fazy 1: usługa → narzędzia MCP → agent z narzędziami (test `test_phase1_exit_…`)
- [x] wersje tylko przy zmianie; audyt; duplikat z unikalną nazwą
- [x] walidacja bloczków i odwołań (narzędzia, skille, serwery MCP i ich narzędzia)
- [x] prompt z bloczków; grupy narzędzi wbudowanych → nazwy CLI
- [x] biblioteka: wspólny skill u wielu agentów, narzędzia skilla, blokada usunięcia, migracja danych
- [x] skill przypina serwery MCP; agent z tym skillem dostaje je bez opcji odznaczenia
- [x] źródło URL/repo może wskazać istniejące poświadczenie; jego usunięcie jest blokowane
- [x] użycie serwera MCP pokazuje agentów, którzy wybrali go bezpośrednio lub przez skill
- Komenda: `cd backend && .venv/Scripts/python -m pytest modules/agents`

## (f) Referencje
- PLAN-REALIZACJI.md: model pojęciowy „Agent”, Faza 1 p.8



**Lista z filtrami (0.20.0):** `GET /api/agents` filtruje po `model`, `effort`, `skill`, `sub_agents` i stronicuje (`app/core/listing.py`), po zawężeniu uprawnieniami. Eksport `AgentFilters`.

**Strony przy dużej skali:** uprawnienia, zakres i folder zawęża SQL przed stroną, pełne encje czytane są tylko dla pozycji ze strony. Wybory w UI używają `limit`/`offset`/`q`, `ids`, `exclude` i `text`. Bez `limit` lista oddaje najwyżej 200 pozycji (`total` i `offset` dają resztę), więc nowy odbiorca potrzebujący wszystkich musi brać stronami.
