# A15 — engine (wykonanie procesu)

> Wspólne ustalenia: [AGENT-COMMON.md](../../../docs/AGENT-COMMON.md) · status: PROGRESS.md

**wersja kontraktu:** 0.58.0 · **Źródło:** adaptacja — xbpm `engine` (stan w bazie, wznowienie po zdarzeniu,
ścieżka błędu, idempotentne zadania człowieka). Zmiany: jeden krok bieżący zamiast tokenów (rozgałęzienie równoległe
tworzy przebiegi gałęzi), bez lease
i kolejki arq (jeden proces API, zadanie asyncio na przebieg), wykonawcą kroku jest agent (A09).

## (a) Cel
Wykonanie procesu z A14: kolejne kroki agentów, pytania i akceptacje człowieka, zadania manualne, czekanie.

## (b) Kontrakt
**provides:** zob. `manifest.json`. **requires:** A03, A04, A09, A10, A14, A16, A17, A20, core.

## (c) Jak działa
1. `start` blokuje proces z uwagami (409 `engine.not_ready`), zapisuje przebieg z **migawką** definicji
   (edycja procesu nie zmienia trwającego przebiegu) i uruchamia zadanie w tle.
2. Stan (`ProcessRun.state`): `results` (wyniki kroków po kolei — agent dostaje je w poleceniu), `rounds`, `notes`
   (uwagi do poprawki), `pending` (na co czeka), `error` (obsłużony błąd). Czekanie nie trzyma procesu: człowiek
   (`on_task_done`) albo czas (`tick`, co 15 s) wznawia od zapisanego miejsca.
3. **Zadanie:** polecenie = nazwa procesu i kroku, focus, dane wejściowe, wyniki wcześniejszych kroków, poprzednia
   wersja i uwagi do poprawy; cel pracy jest w definicji agenta. Umowa tekstowa w odpowiedzi agenta
   (`protocol.py`): `PYTANIE: …` (opcja `ask_human`, najwyżej 5 pytań, sesja CLI wznawiana `--resume`) i
   `WERDYKT: OK` / `WERDYKT: ODRZUCONE …` (zadanie z drogą „gdy odrzucone”, bez `approval`).
4. **Odrzucenie** (agent-recenzent albo człowiek przy `approval`): uwagi trafiają do kroku docelowego drogi `rework`
   (bez niej — do tego samego zadania); po `max_rounds` poprawkach człowiek decyduje (akceptacja `final`: przyjmij
   wynik albo zatrzymaj proces).
5. **Zadanie manualne:** zadanie człowieka z formularzem (A16/A20); wynik = podsumowanie „etykieta: wartość”.
6. **Bramka:** z warunkami z danych (`when`) rozstrzyga silnik bez agenta (pierwsza pasująca gałąź, porównania w
   `structured.rule_matches`, brak wartości nie pasuje do żadnej). Ze słownymi: agent z poola (a w poolu systemowym — pierwszy agent procesu) odpowiada numerem drogi; brak
   rozstrzygnięcia → droga bez warunku, a jej brak → błąd. **Oczekiwanie:** `wake_at`, po czasie ponowienie
   wcześniejszego kroku (`rework`, najwyżej `max_rounds`) albo dalej.
7. **Błąd kroku:** wejście ścieżki błędu (krok poola `error` bez przejść do niego; agent widzi komunikat jako wynik),
   a bez niej — przebieg `failed` z komunikatem. Koniec przez ścieżkę błędu = `succeeded` z adnotacją „Obsłużony błąd”.
   **Poczekalnia (A41):** krok „Wywołaj usługę” z operacją `hold_minutes` zapisuje numer skutku w `state.pending`
   (faza `effect`), zanim go odłoży, i czeka jako `waiting_time` bez `wake_at`. Budzi go `wake_effect` (`holds.py`).
8. `cancel` przerywa uruchomienie agenta i zamyka zadania człowieka.
9. **Wznawianie:** `resume_run` (API „Wznów”) i `recover` po restarcie serwera ustawiają `state.resume` (sesja i katalog
   ostatniego uruchomienia kroku) i prowadzą przebieg od bieżącego kroku: agent dostaje `--resume` tej samej sesji i
   polecenie „dokończ od miejsca przerwania” (bez sesji — pełne polecenie kroku + ta informacja). Restart liczy się w
   `state.restarts` (zerowane po ukończeniu kroku); po 10 próbach bez postępu przebieg kończy się błędem. Czekające na
   człowieka/czas zostają bez zmian.

10. **Rozgałęzienie** (`parallel.py`): każda gałąź to przebieg potomny, rodzic czeka na kroku `fork`. Transakcja
    Przed rozdziałem warunki gałęzi: `when` liczy silnik, wszystkie `condition` ocenia agent jednym pytaniem
    (nieczytelna odpowiedź to błąd kroku). Niespełniona gałąź nie ma przebiegu, bez żadnej idzie się za `join`.
    (`locking.py`, `objects.locks`) blokuje zapisane rekordy do `join` i cofa zapisy przy błędzie albo anulowaniu.
11. **Wznawianie od kroku** (`rewind.py`): `from_step` unieważnia dalsze kroki, `stop_at` zatrzymuje przed krokiem
    (`paused`), `continue` idzie dalej. Utworzone wcześniej rekordy są aktualizowane, nie tworzone drugi raz.

12. **Pochodzenie danych** (`provenance.py`, `state.taint`): etykieta zaufane, wewnętrzne albo obce dla wejścia, każdego
    kroku i pól formularza. Każdy zapis wyniku idzie przez `_put_result`, który ją nadaje. Etykieta kroku tylko się
    pogarsza. Wartość wpisana przez człowieka jest zaufana, przyjęta z podpowiedzi zachowuje pochodzenie
    (`confirmed`). Sama obserwacja: błąd etykiety zostaje w logu.

13. **Skrócone treści** (`excerpts.py`): polecenie kroku, bramki i kontekst asystenta zadania pokazują początek długiej
   treści (6000 znaków, asystent 12000) z oznaczeniem, a pełny tekst z chwili budowy polecenia zapisuje się w
   `process_step_excerpts` i `process_excerpt_texts` (raz na przebieg). `step_read` (asystent: `task_read`) oddaje porcje po
   12000 znaków. Dostęp: przebieg agenta tej samej sesji kroku, bez delegacji i cudzych kroków. Agent przez API bez
   narzędzi dostaje samo „skrócone”.

13. **Duże dane** (`structured.py`): zapisujemy całość do twardych limitów (`MAX_VALUE_CHARS`, `MAX_STATE_CHARS`), ponad nie jest
    czytelny błąd. Skracane jest tylko polecenie dla AI (z oznaczeniem, z narzędziami doczytywane przez `step_read`).
    Zapytania list nie mogą wczytywać `ProcessRun.state`.

## (d) Granice
- Brak wyzwalaczy zdarzenia/cron (tylko start ręczny — `spec.trigger` jest ignorowany), gałęzie równoległe to przebiegi
  potomne (`parallel.py`), a ich agentów ogranicza `processes.max_parallel_branches`.

## (e) Testy
- Komenda: `cd backend && .venv/Scripts/python -m pytest modules/engine`

## Szukanie w przebiegach

`search.py` buduje warunek dla pola szukania listy przebiegów. Indeks zakłada migracja `0123`: w SQLite tabele FTS5
`trigram` z wyzwalaczami, w PostgreSQL indeksy GIN `pg_trgm`. Frazy krótsze niż 3 znaki i pospolite idą przeglądem.
Migracja, która przebudowuje `process_runs` albo `process_step_runs` (tryb batch w SQLite), musi odtworzyć wyzwalacze
(`search.remove` i `search.install`), czego pilnuje `tests/test_migrations.py`.

## Dane strukturalne kroków
Dane strukturalne kroków (`structured.py`: blok `abpm-data`, odpowiedzi narzędzi z RunEvent), `_at_publish`, `step-samples`, `retry`. Testy: `tests/test_publish.py`, `tests/test_event_paths.py`.

## Przebiegi próbne (bliźniak, A43)
`ProcessRun.world_id` oznacza przebieg próbny. `worlds.py` prowadzi go w zamkniętym świecie (`app/core/world.py`), a stanem świata
zarządza moduł `twin` przez port `Worlds`. Nowy rodzaj kroku jest w próbie zamknięty, dopóki nie trafi do `WORLD_STEPS`. Terminy
i czasy kroków licz przez `world.now()`, dzierżawy przez `utcnow()`. Nowa lista albo statystyka przebiegów musi pomijać
wiersze z `world_id`.

## Krok „Skrypt”
`_at_script`: `script_inputs` (nazwa → źródło jak w `record_map`) trafiają do `main(data)` w Starlarku. Słownik z
wyniku to dane kroku (`data:<krok>.<pole>`), jego `text` to wynik dla człowieka. Starlark nie ma plików, sieci,
zegara ani importów, więc nie wymaga osobnego uprawnienia (wystarczy edycja i publikacja procesu). Wykonanie w
procesie potomnym `app.script_runner` (limit 10 s, 512 MB na Linux), który po limicie jest zabijany.

## Punkty kontrolne
- Przejście przez linię wykrywa `_go` (kolejka `state["checkpoint_due"]` od góry), zatrzymuje `_dispatch`. Logika w `checkpoints.py`, treść polecenia i raport w `checkpoint_report.py`. Bez migracji: `StepRun.kind` i `HumanTask.kind` = `checkpoint`, identyfikator rekordu z uuid5 (dwa węzły nie założą dwóch).
- Gałęzie równoległe: kto dojdzie pierwszy, parkuje (`waiting_time`, faza `checkpoint_wait`), ostatni prowadzi sprawdzenie. Gałąź, która nie może dojść do linii albo się skończyła, nie blokuje. W pętli punkt sprawdza każde przejście.
- Agent: tylko narzędzia odczytu (`runtime.Restriction`), bez zewnętrznych MCP. Raport to blok `abpm-check`. „Było” liczy silnik, nie agent. Nieczytelny raport trafia do człowieka, błąd agenta kończy przebieg błędem (wznowienie sprawdza ponownie).
- Człowiek: przyjmuje wszystkie albo wybrane poprawki (historia w `state["corrections"]` przebiegu głównego, najwyżej 200, i audyt `process.checkpoint`), idzie dalej bez zmian albo odrzuca cały proces (ta sama ścieżka co przerwanie). Poprawka nie powtarza zapisów rekordów, usług ani publikacji, zadanie je wymienia.
