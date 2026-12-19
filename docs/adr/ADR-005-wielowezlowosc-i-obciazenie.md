# ADR-005: wielowęzłowość i obciążenie (audyt, 2026-12-19)

Status: zaakceptowany 2026-12-19, wdrożony (migracja `0091`, opis wdrożenia w `docs/KLASTER.md`). Źródło pytania: `todo/rozwoj.md` pkt 6.

Pytanie: czy XBPM udźwignie firmę z 1000 pracowników, z wieloma węzłami API, wieloma CLI i jedną bazą?

## Werdykt

Dziś XBPM jest gotowy na **jeden węzeł API z PostgreSQL**, a nie na kilka równorzędnych węzłów. Dla kilkudziesięciu
do kilkuset osób jeden dobrze wyposażony węzeł wystarczy. Dla 1000 osób z pracą na wielu węzłach brakuje kilku
konkretnych elementów (niżej). Żaden z nich nie wymaga przepisywania architektury, to są lokalne zmiany.

## Co jest dobrze

- Praca w tle (silnik, wyzwalacze, indeks wektorowy, źródła wiedzy, czyszczenie) startuje tylko na węźle
  „primary” (`app/api/internal.py`), a węzeł „standby” jej nie rusza.
- Sesje, blokady kont i ustawienia siedzą w bazie, więc logowanie działa na dowolnym węźle.
- Baza: SQLite w trybie WAL z `busy_timeout` 30 s lokalnie, PostgreSQL 15 w Dockerze, pula 10 plus 20 na węzeł.
- Przebiegi mają trwałe zdarzenia (`RunEvent`), więc po restarcie można je odtworzyć i wznowić (`recover`).

## Znalezione luki (od najgroźniejszej)

| # | Luka | Skutek przy kilku węzłach | Miejsce |
|---|------|---------------------------|---------|
| 1 | Brak właściciela przebiegu. `recover()` wznawia **wszystkie** przebiegi „running” z bazy | Restart węzła B wznawia przebiegi, które właśnie prowadzi węzeł A, więc praca jest wykonana dwa razy | `engine/service.py` `recover`, `runtime/manager.py` |
| 2 | `engine.tick()` zmienia status bez zajęcia wiersza (brak `FOR UPDATE SKIP LOCKED` i warunkowego UPDATE) | Dwa węzły „primary” budzą ten sam przebieg dwa razy | `engine/service.py` `tick` |
| 3 | `NODE_ROLE` domyślnie `primary`, a compose nie ma nadzorcy | Dwie repliki `api` to dwa węzły z zegarami, czyli luki 1 i 2 od razu | `app/core/config.py`, `infra/docker-compose.yml` |
| 4 | Anulowanie przebiegu to `asyncio.Event` w pamięci | Przycisk „Przerwij” trafia na węzeł, który nie prowadzi przebiegu, i nic nie robi | `runtime/manager.py` `_cancel` |
| 5 | Zdarzenia na żywo (`RunHub`, `LiveHub`) są w pamięci procesu | Strumień SSE otwarty na innym węźle niż przebieg pokazuje stare zdarzenia i same „ping” | `runtime/manager.py` `RunHub`, `runtime/live.py` |
| 6 | Limit równoległości (`max_parallel_runs`) liczy się lokalnie w `_running` | Z N węzłami realny limit to N razy więcej, a procesy CLI zjadają pamięć i limity abonamentu | `runtime/manager.py` |
| 7 | Blokady są w pamięci procesu (odświeżanie tokenów w `credentials` i `services/auth`, `sources`, `triggers` per zdarzenie, `human/draft`, `delegation`) | Dwa węzły odświeżają ten sam token, a powtórne użycie starego tokenu odświeżającego unieważnia zgodę (znane ryzyko Salesforce) | wymienione moduły |
| 8 | Pliki, katalogi przebiegów i sesje CLI (`--resume`) leżą w lokalnym `data_dir` i `~/.claude` | Wznowienie lub pobranie wyniku na innym węźle nie znajdzie plików | `core/config.py` `data_dir`, runtime |
| 9 | `RateLimiter` jest w pamięci węzła | Limit publicznych formularzy mnoży się przez liczbę węzłów (opisane w kodzie, akceptowalne) | `core/ratelimit.py` |
| 10 | `alembic upgrade head` w CMD każdego kontenera | Dwa węzły startujące razem migrują równolegle | `backend/Dockerfile` |
| 11 | Pule połączeń 30 na węzeł, SQLite jako jedyny pisarz | PostgreSQL: `max_connections` trzeba policzyć. SQLite: powyżej kilkudziesięciu aktywnych osób blokady zapisu | `core/db.py` |

## Obciążenie (1000 osób)

Wąskim gardłem nie jest API, tylko procesy Claude CLI: każdy przebieg to osobny proces (rzędu setek MB) oraz
tokeny z abonamentu lub klucza. 1000 zarejestrowanych osób to zwykle kilkadziesiąt jednoczesnych przebiegów.
Pojemność planuje się liczbą przebiegów równoległych na węzeł (`max_parallel_runs`), nie liczbą użytkowników.
Z tego wynika sens limitów tokenów (etap 4) i globalnego licznika równoległości (luka 6).

## Decyzje do akceptacji

1. **Model docelowy: jeden „lider” pracy w tle plus wiele węzłów roboczych na wspólnym PostgreSQL.**
   Węzeł roboczy przyjmuje żądania HTTP i prowadzi przebiegi, które sam rozpoczął.
2. **Dzierżawa przebiegu.** Kolumny `owner_node` i `lease_until` w `agent_runs` i `process_runs`, odnawiane
   w pętli prowadzącego węzła. `recover()` wznawia tylko wiersze z wygasłą dzierżawą, `tick()` zajmuje wiersz
   jednym warunkowym `UPDATE ... WHERE owner_node IS NULL OR lease_until < now() RETURNING`. Rozwiązuje luki 1 i 2.
3. **Lider wybierany w bazie.** Tabela `node_lease(name, node_id, until)` z jednym wierszem „background”,
   zamiast ręcznego `promote/demote`. `NODE_ROLE=primary` zostaje tylko dla trybu dev. Rozwiązuje lukę 3.
4. **Sterowanie przebiegiem przez bazę.** Anulowanie to flaga `cancel_requested` w wierszu, którą węzeł-właściciel
   sprawdza przy odnawianiu dzierżawy (do kilku sekund). Zdarzenia na żywo: węzeł niebędący właścicielem
   dopytuje `RunEvent` (po `seq`) co sekundę zamiast czekać na `RunHub`. PostgreSQL `LISTEN/NOTIFY` jako późniejsza
   optymalizacja. Rozwiązuje luki 4 i 5.
5. **Globalny limit równoległości** jako liczenie wierszy ze statusem „running” i niewygasłą dzierżawą w jednej
   transakcji przy starcie (z `pg_advisory_xact_lock`). Rozwiązuje lukę 6.
6. **Blokady rozproszone przez `pg_advisory_xact_lock`** (SQLite: dalej blokada w procesie) w odświeżaniu tokenów,
   wysyłce zdarzeń wyzwalaczy i źródłach wiedzy. Rozwiązuje lukę 7.
7. **Pliki: wspólny wolumen** (NFS lub PVC) dla `data_dir` jako wymóg wdrożenia wielowęzłowego, bez zmian w kodzie.
   Wznowienie sesji CLI wymaga powinowactwa (`--resume` tylko na węźle właściciela katalogu), a przy zmianie węzła
   agent zaczyna nową sesję z historią zdarzeń. Rozwiązuje lukę 8.
8. **Migracje jako osobny krok** (`alembic upgrade head` w jednym zadaniu przed startem replik), CMD kontenera
   bez migracji gdy ustawione `ABPM_SKIP_MIGRATE=1`. Rozwiązuje lukę 10.
9. Luki 9 i 11 zostają opisane w dokumentacji wdrożenia (limit na węzeł, liczenie `max_connections`).

## Kolejność wdrożenia (jeden etap na krok)

1. Dzierżawa przebiegów, wybór lidera, anulowanie i zdarzenia przez bazę (decyzje 2 do 4). Test: dwie instancje
   na jednym PostgreSQL, przebieg startuje na A, anulowany i oglądany na B, restart B nie wznawia przebiegu A.
2. Globalny limit i blokady rozproszone (5 i 6).
3. Migracje osobno, opis wdrożenia wielowęzłowego w `docs/wydanie` (8 i 9).

Wdrożenie: decyzje 1 do 6 i 8 w kodzie (`app/core/nodes.py`, `app/leader.py`, `app/core/locks.py`, dzierżawy w `runtime` i `engine`), decyzja 7 i 9 jako wymagania wdrożenia w `docs/KLASTER.md`. Nie sprawdzone na prawdziwym PostgreSQL z kilkoma procesami (testy: SQLite).
