# A43 — twin (bliźniak procesu)

> Wspólne ustalenia: [AGENT-COMMON.md](../../../docs/AGENT-COMMON.md) · status: PROGRESS.md

**wersja kontraktu:** 0.1.0 · **Źródło:** nowy

## (a) Cel
Uruchomić opublikowany proces na próbę w zamkniętym świecie: nic nie wychodzi na zewnątrz, prawdziwe dane się nie
zmieniają, a trzy dni czekania mijają od razu. To etap 1 planu (zamknięty świat). Modelu usług, agentów na modelu
i ekranu jeszcze nie ma.

## (b) Kontrakt
- **provides:** `Twins` (port `engine.Worlds` i API prób), `RecordLayer` (port `objects.overlay.Layer`), `reseal`,
  encje `TwinWorld`, `TwinRecord`, trasy `/api/twin/worlds`.
- **requires:** A03, A04, A05, A14, A15, A16, A22, core (`world`, `crypto`, `db`). **api_requires:** A03.
- Uprawnienie `process.run`, próbę widzi właściciel i administrator. Treść rekordów wymaga `record.view`.
- Ustawienie `twin.enabled` jest domyślnie wyłączone. Włącza je `PUT /api/settings/twin.enabled`.

## (c) Jak działa
1. Start zakłada świat (`twin_worlds`) i przebieg z `world_id` w jednym commicie. Kroki, których bliźniak nie wykona, dają
   409 z listą. `partial: true` zaczyna mimo to, a próba kończy się odmową na takim kroku.
2. O tym, czy przebieg jest próbny, decyduje baza. Silnik wchodzi do świata (`app.core.world.entered`) na czas pracy.
3. Trzy warstwy blokady w `app/core/world.py`, każda domyślnie zamknięta:
   - `world.forbid` na wejściu każdej znanej drogi (HTTP, usługi, brokery, poczta, push, CLI, AI, MCP, komendy, sejf, LDAP),
   - zapis do bazy tylko w tabelach z `allow_tables` (lista w konstruktorze `Twins`) i tylko w wierszach swojego świata,
   - hak audytu Pythona na gniazda, DNS, podprocesy i pliki z serwera w sieci, także w puli wątków.
4. Każda odmowa zostaje w `World.refused`, więc kończy próbę także wtedy, gdy ktoś połknie wyjątek. Świat dostaje stan
   `refused` z powodem, wszystkie jego przebiegi kończą się błędem, a ścieżka błędu i obsługa błędów się nie uruchamiają.
5. Wywołanie usługi to odmowa `twin.unknown` („nieznane w bliźniaku”), także w trybie MOCK.
6. Rekordy czyta się z bazy, a dodane, zmienione i usunięte zostają w `twin_records` (pola poufne zaszyfrowane).
7. Zegar rusza dopiero, gdy w świecie nikt nie pracuje i nikt nie czeka na człowieka: skacze do najbliższego terminu.
   `advance` przesuwa go mimo otwartych zadań. Granice: 366 dni i 5000 kroków na próbę.
8. Zadania człowieka rozstrzyga osoba prowadząca próbę (`…/tasks/{id}/complete`), nikt inny ich nie widzi.
9. Zamknięte próby starsze niż 30 dni znikają przy następnym starcie. Najwyżej 20 otwartych prób na osobę.

## (d) Granice — czego moduł NIE robi
- Krok agenta i bramka słowna są odrzucane, bo nie da się dowieść, że CLI nie ma wyjścia.
- Transakcja na rozgałęzieniu jest odrzucana. Nowy rodzaj kroku też, dopóki nie trafi do `engine/worlds.py: WORLD_STEPS`.
- Wątek z gołego `threading.Thread` nie dziedziczy kontekstu, więc hak audytu go nie widzi. Kod, który taki zakłada, musi
  mieć `world.forbid` na wejściu. Tak samo zapis na gnieździe otwartym przed wejściem do świata (pula połączeń).
- Bliźniak wymaga standardowej pętli asyncio. Na innej (np. uvloop) odmawia startu.
- Losowa kolejność odczytu rekordów nie ma ziarna, więc dwie próby mogą się różnić (etap 3).
- Narzędzie Budowniczego `builder_run_in_twin` i ekran należą do etapu 4, świadomie ich tu nie ma.

**Nowa droga na zewnątrz w XBPM** (klient HTTP poza `HttpFactory`, gniazdo, podproces): dodaj `world.forbid` na wejściu,
próbę w `tests/test_exits.py` i wpis w spisie `KNOWN`. Bez tego test spisu nie przejdzie.

## (e) Kryteria akceptacji i testy
- [x] każda znana droga odmawia na bramie, drogi bez bramy zatrzymuje hak audytu (`test_exits.py`)
- [x] test zbiorczy z podmienionymi gniazdami, DNS i podprocesami przechodzi cały proces bez próby wyjścia
- [x] prawdziwe rekordy, wyniki, listy, Doktor i dziennik skutków bez śladu po próbie
- [x] trzy dni czekania od razu, granica zegara i kroków, restart węzła
- Komenda: `cd backend && .venv/Scripts/python -m pytest modules/twin`

## (f) Referencje
- `todo/przyszlosc/05-blizniak-PLAN.md`, etap 1
