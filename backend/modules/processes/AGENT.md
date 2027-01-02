# A14 — processes (definicje procesów)

> Wspólne ustalenia: [AGENT-COMMON.md](../../../docs/AGENT-COMMON.md) · status: PROGRESS.md

**wersja kontraktu:** 0.39.0 · **Źródło:** adaptacja — pliki xbpm: `backend/modules/flow_def/spec.py`,
`flow_def/validation.py` (`_edges`, `_graph`, `_bfs`), `conditions/gateways.py` (lista zmian: bez zmiennych,
formularzy, wyzwalaczy i pod-bloków; węzeł → krok w poolu; warunek bramki słowami zamiast języka wyrażeń —
rozstrzyga go A15; bez szkicu/publikacji — każda zmiana to wersja, gotowość = brak uwag).

## (a) Cel
Definicja procesu: poole agentów, kroki i przejścia, z wersjami i uwagami do grafu.

## (b) Kontrakt
**provides:** zob. `manifest.json` — `ProcessSpec`, `validate`/`issues`, `get_version`, encje, API.
**requires:** A03, A04, A10 (agenci poolów), core · **api_requires:** A03

## (c) Jak działa
1. Pool = tor jednego agenta (`agent_id`); `error` = ścieżka błędu (wejście: krok bez przejść do niego, kroki nie muszą
   być osiągalne ze startu); pool systemowy (`system`, bez agenta) mieści oczekiwania i zadania manualne. Kroki: zadanie (cel pracy
   w definicji agenta, `instructions` = dodatkowy focus w procesie; recenzja = zadanie agenta-recenzenta), bramka, oczekiwanie (`wait_minutes`,
   opcjonalne ponowienie wcześniejszego kroku przejściem `rework`, najwyżej `max_rounds` razy), zadanie manualne (`manual`: człowiek wypełnia formularz `form` z A20, `instructions` = jego polecenie), koniec. Człowiek nie ma poola —
   zadanie agenta ma opcje `ask_human` (agent może dopytać) i `approval` (człowiek akceptuje wynik przed
   dalszym krokiem; odrzucenie = poprawka w tym zadaniu, najwyżej `max_rounds`).
2. Przejścia: `next` (dalej) i `rework` — z zadania „gdy odrzucone” (człowiek przy `approval` albo agent-recenzent;
   dowolny krok, bez przejścia odrzucony wynik wraca do tego samego zadania z uwagami), z oczekiwania — ponowienie;
   `max_rounds` ogranicza pętlę. Bramka ma ≥ 2 gałęzie z warunkiem słownym (`condition`,
   drogę wybiera agent) albo z danych (`when`, bez agenta), nigdy oba rodzaje naraz, najwyżej
   jedna bez warunku („w pozostałych przypadkach”); pytanie rozstrzygające = `instructions`.
   **Rozgałęzienie równoległe:** para `fork` („Bramka” wszystkimi naraz, 2 do 10 przejść `next`) i `join` („Połącz”) w poolu
   systemowym, gałęzie bez przejść między sobą i poza parę, pary można zagnieżdżać (`forks.py`, `analyze_forks`).
   `fork`: `branch_names`, `transaction`, `lock_timeout_seconds`. `join`: `join_mode` `all` albo `first`.
   Gałąź `fork` może mieć `condition` albo `when` (jedno na przejście, w jednej bramce mogą być oba rodzaje). Bez nich
   rusza zawsze.
3. `PUT` zapisuje całą definicję; struktura (typy, unikalne id) → 422, graf → `issues` w odpowiedzi.
   Zapis z uwagami jest dozwolony (proces buduje się krok po kroku), `ready = false` blokuje start (A15).
4. Zmiana = nowa wersja (`process_versions`); A15 przypina wersję (`get_version`).
5. Definicja nie zapisuje położenia kroków — układ kanwy wynika z grafu (F06).
6. Usunięty agent nie psuje definicji — pool dostaje `missing`, uwaga `processes.agent_missing`.

## (d) Granice — czego moduł NIE robi
- Nie wykonuje procesu ani nie rozstrzyga warunków (A15), nie zadaje pytań człowiekowi (A16),
  nie definiuje wejść procesu (Faza 3 p.14).

## (e) Kryteria akceptacji i testy
- [x] proces 3 agentów z recenzją (droga „gdy odrzucone”), zadaniami z udziałem człowieka i bramką jest gotowy
- [x] uwagi grafu: start/koniec, rodzaj kroku a pool, drogi dalej, bramka, osiągalność, pętla bez wyjścia
- [x] usunięty agent → uwaga, definicja zostaje; wersje tylko przy zmianie; audyt; duplikat; konflikt nazwy
- Komenda: `cd backend && .venv/Scripts/python -m pytest modules/processes`

## (f) Referencje
- PLAN-REALIZACJI.md: model pojęciowy „Proces”, Faza 3 p.12

## Publikacja wyniku i źródła wartości
Krok `publish` („Publikuj wynik”), `record_keys`, `record_skip_empty`, źródła `input:` ze ścieżką, `data:`, `tool:`, `tpl:`, `system:`.

**Lista z filtrami (0.37.0):** `GET /api/processes` filtruje po `trigger`, `human_tasks`, `published`, `agent` i stronicuje (`app/core/listing.py`), po zawężeniu uprawnieniami. Eksport `ProcessFilters`.

**Strony przy dużej skali:** uprawnienia, zakres i folder zawęża SQL przed stroną, pełne encje czytane są tylko dla pozycji ze strony. Wybory w UI używają `limit`/`offset`/`q`, `ids`, `exclude` i `first_trigger`. Bez `limit` lista oddaje najwyżej 200 pozycji (`total` i `offset` dają resztę), więc nowy odbiorca potrzebujący wszystkich musi brać stronami.

## Wskazane elementy XBPM
`Step.refs` (najwyżej 10: `object`, `page`, `form`, `process`). Moduł tylko je przechowuje. Wybór (`GET /api/process-elements`),
opis w prompcie i narzędzie `element_read` są w `backend/app/element_refs.py` (testy `backend/tests/test_element_refs.py`).
Agent czyta wyłącznie elementy swojego kroku z prawami osoby uruchamiającej proces, zapis wymaga skilla z budowaniem.
Nowy rodzaj: `ElementRef.kind`, `element_refs.py`, `ElementRefsField.tsx`. Paczki nie przemapowują id z `refs`.

## Punkty kontrolne
Punkt zapisuje kroki tuż nad linią (`after`). Nad linią są one i ich poprzednicy po przejściach `next`, więc linia przecina każdą drogę na tej wysokości i przeżywa wstawienie kroku w przecięte przejście. Przejścia `rework` i `error` nie są cięte. Linie są zagnieżdżone: nie krzyżują się i nie pokrywają. Te same reguły ma `frontend/src/modules/process_editor/checkpoints.ts`.
