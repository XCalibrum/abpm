# A34: quick_actions (szybkie akcje obiektów)

> Wspólne ustalenia: [AGENT-COMMON.md](../../../docs/AGENT-COMMON.md)

**wersja kontraktu:** 0.1.0 · **Źródło:** nowy.

## (a) Cel
Na obiekcie definiuje się szybkie akcje: etykieta, opis, ikona, proces i jego dane wejściowe. Akcje pojawiają się
w menu na widoku rekordu, a kliknięcie od razu uruchamia proces z danymi z tego rekordu.

## (b) Kontrakt
**provides:** zob. `manifest.json`. **requires:** A03, A04, A14 `processes`, A20 `forms`, A22 `objects`, core.
Router woła `container.engine.start` (A15).

## (c) Jak działa
1. Parametr wejściowy procesu dostaje wartość z pola rekordu (`source=field`), stałą (`value`) albo sam rekord
   (`record`, tylko parametr typu „Rekord” tego obiektu). Parametr „Rekord” innego obiektu wypełnia pole „Odwołanie”.
2. Reguła widoczności to drzewo filtra (`app/core/filter_expr.py`) na polach rekordu, oceniane przez
   `objects.records.matches`, czyli tymi samymi regułami co lista rekordów. Pusta reguła: akcja zawsze widoczna.
3. `problems` sprawdza akcję wobec opublikowanej wersji procesu i obiektu: proces widoczny dla osoby, opublikowany,
   startowany przez człowieka, bez uwag, znane parametry i pola, wymagane parametry wypełnione, stałe poprawne
   (`forms.validate_values`). Zapis z uwagami: 422. Akcja, która później dostała uwagi (zmiana procesu albo pola),
   zostaje zapisana, pokazuje uwagi w konfiguracji i znika z menu rekordu.
4. Uruchomienie powtarza sprawdzenie (409 `quick_actions.unavailable`), potem `engine.start` ze źródłem
   „Szybka akcja: etykieta”. Bez parametru „Ten rekord” rekord jest dołączony do przebiegu (`records`).
5. Usunięcie obiektu usuwa jego akcje (klucz obcy). Usunięty proces zostawia akcję z uwagą.

## (c2) Wyzwalacze rekordów (`record_triggers.py`)
1. `RecordTrigger`: nazwa, opis, `enabled`, `event` (`create`, `update`, `both`), proces z `params` jak w akcji
   (wymagany parametr `source=record`, proces dostaje zapisany rekord), `condition` (filtr na polach po zapisie),
   `fields` (zmiana uruchamia proces tylko, gdy zmieniło się któreś z pól). Proces startuje w imieniu `owner_id`
   (kto ostatnio zapisał wyzwalacz, `engine.system_actor`). Włączony zapisuje się tylko bez uwag (422).
2. `objects.records.create_record|update_record` wołają `CHANGE_HOOKS` (wpięte w `wiring`) w sesji zapisu z
   `RecordChange` (zmienione pola, `run_id`). Zmiana bez różnicy w danych nic nie wywołuje. `note_change` dopisuje
   pasujące wyzwalacze do `session.info`, a `after_commit` startuje je w tle (`asyncio` task, osobna sesja),
   `after_rollback` je porzuca. Dotyczy każdej drogi zapisu: ekran rekordu, formularz strony, API zewnętrzne,
   kroki procesu, Budowniczy, import.
3. Pętla: ślad `RecordTriggerRun.depth`. Zapis rekordu przez przebieg z wyzwalacza (albo jego podproces, po
   `state.parent`) daje głębokość +1, powyżej `MAX_DEPTH = 3` proces nie startuje (status `loop`).
4. Ślad: `started` (z `run_id`), `failed` (uwagi albo błąd startu), `loop`. Zostaje 100 ostatnich na wyzwalacz,
   audyt `object.record_trigger_run`, przebieg ma źródło `record_trigger` z nazwą wyzwalacza.

## (d) Granice
- Nie zapisuje rekordów i nie zna kroków procesu. Uprawnienia: konfiguracja `object.manage`, uruchomienie
  dodatkowo `process.run` (bez niego menu jest puste).
- Akcje nie wchodzą do eksportu obiektu (tak jak widoki list i listy powiązane).

## (e) Testy
- `cd backend && .venv/Scripts/python -m pytest modules/quick_actions`
