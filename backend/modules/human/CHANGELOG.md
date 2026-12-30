# CHANGELOG — A16 human

## 0.22.0 (2026-12-30)
- Zadanie z decyzją o usunięciu: pole `deletion` w odpowiedzi API, sprawdzenie praw decydującego przy zgodzie (`VALIDATORS["deletion"]`).

## 0.21.0 — 2026-12-27
- Lista zadań oddaje `in_loop` (zadanie manualne w pętli), port `RUN_LOOP_STEPS`.

## 0.20.0 — 2026-12-27
- Odpowiedź akceptacji zawiera `by` (identyfikator decydującego).
- Zadanie `checkpoint`: `approve` z `values.accept` (bez klucza wszystkie poprawki, pusta lista bez zmian), `reject` z powodem odrzuca cały proces. `checkpoint_corrections(task)`.

## 0.19.2 — 2026-12-27
- Pole tylko do odczytu w podglądzie nie blokuje akceptacji swoją długością ani wzorcem i zostaje w całości.

## 0.19.1 — 2026-12-26
- `human.claimed` to wyjątek `claims.Taken` z `holder_name`, żeby API aplikacji mogło dać komunikat w swoim języku. Komunikat w UI bez zmian.

## 0.19.0 — 2026-12-26
- Poprawka: lista zadań brała 200 najnowszych zadań z całej firmy i dopiero potem sprawdzała widoczność, więc starsze zadania osoby znikały. Widoczność i prawo decyzji liczy teraz baza (`visible_where`, `decide_where`), przed stronicowaniem. `GET /api/tasks`: `q`, `process`, `limit`, `offset`, `around`, `count`, w odpowiedzi `total`, `offset`, `processes`, `total_all`, `same_run`.
- Poprawka: `cancel_for_run` i widok przebiegu obejmują wszystkie zadania przebiegu (dotąd najwyżej 200).
- `RUN_ACCESS` oddaje zapytanie o identyfikatory przebiegów (dotąd zbiór), nowy port `RUN_NAME_COLUMN`, `TaskFilter`.

## 0.18.0 — 2026-12-26
- Hak `CREATED` (obserwatorzy nowego zadania, błąd zostaje w logu) i `untouched_values` (wartości podglądu przyjętego bez zmian), oba dla modułu `autonomy`. Zachowanie zadań bez zmian.
- Eksport `get_to_decide` (przyjmowanie zadań w API zewnętrznym).

## 0.17.0 — 2026-12-26
- Przyjęcie zadania (`claims`): „Biorę to”, oddanie, przejęcie, wygaśnięcie po 30 min bez aktywności (migracja `0115`). Odpowiedź, szkic i propozycje asystenta są odrzucane, gdy zadanie ma kto inny (`human.claimed`). Zadanie nieprzyjęte przyjmuje odpowiedź jak dawniej. Zamknięcie zadania jest warunkowe, więc z dwóch równoczesnych odpowiedzi zapisuje się jedna.
- Zadania z przebiegów próbnych (`human_tasks.world_id`, migracja `0113`): nie ma ich na listach i w powiadomieniach, rozstrzyga je tylko osoba prowadząca próbę w module `twin`. `record_result` w próbie odmawia.

## 0.16.0 — 2026-12-25
- `needs_input`: czy zadanie wymaga czegoś więcej niż decyzji (używa go odpowiedź zbiorcza, moduł `attention`). Rozstrzyganie bez zmian.

## 0.15.0 — 2026-12-24
- Wyniki: własne foldery (rodzaj `results`), przenoszenie między folderami procesów (`POST /results/{id}/move`), własna nazwa folderu procesu (`PUT /results/shelves`), migracja `0109`.

## 0.14.0 — 2026-12-21
- Rodzaj zadania `ack` (do odhaczenia): tytuł, treść i przycisk „Zrobione”, odpowiedź `{decision: approve, done: true, text, by}`, odrzucenie 422.
- Pole `notify` zadania (aplikacje pokazują nowe zadanie jako powiadomienie systemowe), `create(..., notify=)`, `to_dict` zwraca `notify`. Migracja `0100`.
- `create` jest idempotentne po kroku, rodzaju i wskazanych osobach, więc krok może mieć osobne otwarte zadanie dla każdej osoby.

## 0.13.0 — 2026-12-18
- Zadanie z osobami albo grupami wskazanymi w kroku rozstrzygają tylko one i administrator (`can_decide`, `get_to_decide`). Pozostali z dostępem do procesu je widzą, `GET /api/tasks` i `GET /api/tasks/{id}` zwracają `can_decide`. Szkic, propozycje asystenta i odpowiedź dostają 403.

## Przydział zadań — 2026-12-15
- `assignees` zadania (osoby i grupy użytkowników, `only`), widoczność przez dostęp do procesu (`RUN_ACCESS`); migracja `0082`.

## 0.12.0 — 2026-12-14
- GET /api/tasks: parametr `order` (`newest`, `oldest`) i nazwa procesu `process_name` (dostawca `RUN_NAMES`).

## 0.11.0 — 2026-12-14
- Zadanie manualne z asystentem: szkic odpowiedzi, propozycje zmian i zgoda człowieka, migracja `0073`.

## 0.10.0 — 2026-12-07
- Odpowiedź zadania manualnego: poprawki rekordów pod kluczem elementu „Obiekt”.

## 0.9.0 — 2026-12-02
- `TaskResult.headline`, `summary`, `highlights` i `set_digest`: opis wyniku od AI (tytuł rozpoznawczy, krótki opis, najważniejsze informacje) na liście „Wyników zadań”. Szukanie obejmuje tytuł i opis. Migracja `0057`.

## 0.8.0 — 2026-12-02
- Rodzaje zadań `repair` (wznów proces z danymi, formularz i pewność w `prefill["$repair"]`) i `repair_process` (zmiana procesu). Zadania naprawy widzą tylko osoby z uprawnieniem do uruchamiania (`repair`) albo edycji procesów (`repair_process`).

## 0.7.0 — 2026-11-28
- `record_result(update=, missing=)`: aktualizuje ostatni wynik tego kroku (ten sam proces i właściciel) powiązany z tym samym rekordem, wynik wraca jako nieprzeczytany. Brak wyniku: nowy albo błąd `human.result_missing`.

## 0.6.0 — 2026-11-26
- Zadanie manualne z formularzem obiektu: poprawki rekordów (`values["$object"]`) i autor odpowiedzi trafiają do `response` (`OBJECT_KEY`).

## 0.5.0 — 2026-11-25
- `TaskResult` ma powiązanie z rekordem (`subject_*`), `status` i `search_text` (migracja `0044`). `GET /api/results` filtruje po `process`, `status`, `subject` i szuka też po numerach z wyniku, a odpowiedź zawiera listy procesów i statusów do filtrów.

## 0.4.0 — 2026-11-24
- Wyniki zadań: `TaskResult` (migracja `0032`) zapisuje migawkę formularza z wartościami i źródłami pól po kroku „Podgląd i akceptacja”. API: `GET /api/results` (filtry `unread`, `q`, `run_id`, strony; odpowiedź z `unread`), `GET /api/results/{id}`, `POST /api/results/{id}/read`. Wynik widzi odbiorca, administrator wszystkie. Funkcje: `record_result`, `list_results`, `get_result`, `mark_read`, `unread_count`, `result_to_dict`.

## 0.3.0 — 2026-11-23
- Tabela w odpowiedzi: klient wysyła numery wierszy, wiersze z `prefill`; prefill także dla zadań manualnych.

## 0.2.0 — 2026-11-23
- `allow_reject` zadania podglądu (odrzucenie → 422), wartości pól edytowalnych w odrzuceniu; migracja `0029`.

## 0.1.0 — 2026-11-23
- Pierwsza wersja: zadania `question`, `approval`, `manual`; odpowiedź z walidacją; nasłuchiwacze wpinane w wiring (silnik A15).
