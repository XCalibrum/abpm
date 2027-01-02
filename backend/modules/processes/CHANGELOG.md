# CHANGELOG — A14 processes

## 0.47.0 (2027-01-02)
- Zadanie agenta ma `refs`: wskazane elementy XBPM (obiekt, strona, formularz, proces).

## 0.46.0 (2026-12-31)
- `POST /api/processes/script/check|format|run`: sprawdzanie, formatowanie i próba kodu kroku „Skrypt”.

## 0.45.0 (2026-12-31)
- Krok „Wywołaj usługę” ma `service_environment` (stała albo źródło).

## 0.44.0 (2026-12-30)
- Pole `foreign_shell` (powłoka przy danych spoza firmy), domyślnie wyłączone i nieobecne w zapisie. Włącza je tylko `create`, `update` i `publish` z `allow_shell`, zmiana trafia do audytu `process.foreign_shell`. Kopia procesu startuje bez niego.

## 0.43.1 — 2026-12-27
- `loop_body` w publicznym API.

## 0.43.0 — 2026-12-27
- `ProcessSpec.checkpoints` (najwyżej 20): punkt kontrolny to linia pozioma na procesie (`Checkpoint`, `checkpoints.above/cut/ordered`). Walidacja: nieznany krok, pusta linia, dwie w tym samym miejscu, krzyżujące się, brak agenta (`processes.checkpoint_*`). Różnice wersji i lista agentów procesu obejmują punkty.

## 0.42.0 — 2026-12-27
- `GET /api/processes?startable=true`: tylko procesy do ręcznego uruchomienia (opublikowane, opublikowana wersja bez uwag, start inny niż proces i zdarzenie), liczone przed stroną (`startable_ids`).
- Bez `limit` lista oddaje najwyżej 200 procesów, `total` i `offset` dają resztę.

## 0.41.0 — 2026-12-27
- `GET /api/processes`: strona liczona bez wczytywania całej tabeli (uprawnienia w SQL, definicje tylko dla pozycji ze strony), nowe `ids`, `exclude`, `first_trigger=process`, a z `limit` `folder_id=root` obejmuje procesy z niewidocznych folderów.
- Kafelki listy czytają agentów i opublikowane wersje raz na odpowiedź, nie osobno dla każdego procesu.

## 0.40.0 — 2026-12-26
- Przejścia z `fork` mogą mieć `condition` albo `when` (jedno na gałąź, różne rodzaje w jednej bramce).

## 0.39.1 — 2026-12-26
- Poprawka: w procesie zapisanym z polem `proof` każdy zapis kończył się błędem „Proces zmienił się”. Wczytanie definicji nie zmienia już zapisanych danych.

## 0.39.0 — 2026-12-26
- Usunięte pole kroku `proof`. Definicje z 0.4.9, które je mają, wczytują się dalej (pole jest pomijane).

## 0.38.0 — 2026-12-26
- Pole kroku `skip_hold`: wywołania z tego kroku, także agenta, pomijają poczekalnię (A41).
- Krok `task`: pole `proof` („Wynik z dowodem”), domyślnie wyłączone.

## Niewydane
- Bramka równoległa (`fork`) może stać w torze agenta, jak `gate`. Uwagi walidacji nazywają ją „Bramką”.
- Rodzaj kroku `script` (`script`, `script_inputs`) i jego walidacja.
- Wersja szkicu `revision` w odpowiedziach i `PUT /api/processes/{id}?base=`: zapis z nieaktualnej wersji kończy się `409 processes.stale`. Bez `base` działa jak dawniej.

## 0.37.0 — 2026-12-26
- `GET /api/processes`: filtry `trigger`, `human_tasks`, `published`, `agent` oraz strony (`limit`, `offset`, `letter`, `sort`, `dir`, `in_folder`). Lista zwraca `human_tasks`. Eksport `ProcessFilters`.

## 0.36.0 — 2026-12-24
- Krok `task`: `scope` (zawężenie narzędzi MCP i usług) i `scope_fallback`.

## 0.35.0 — 2026-12-23
- Kroki `fork` („Rozdziel”, pola `branch_names`, `transaction`, `lock_timeout_seconds`) i `join` („Połącz”, pole `join_mode`: `all` albo `first`) w ścieżce systemowej. Uwagi `fork_branches`, `fork_join`, `join_orphan`, `fork_boundary`, `fork_end`, `fork_error_pool`. Eksport `analyze_forks`, `branch_steps`, `Fork`, `Branch`.
- Bramka z warunkami z danych może stać w ścieżce systemowej, więc proces da się zbudować bez żadnego agenta i wykonać bez tokenów. Bramka słowna w ścieżce systemowej to uwaga `gate_system_data`. Edytor: bramka w palecie ścieżki systemowej, formularz bez trybu AI.
- Komunikaty widoczne dla użytkownika walidatorów i serwisu (`pool_missing`, `system_pool`, `system_pools`, `agent_missing`): koncept „Pool” zastąpiony „Agent”. Model danych, pola API i zapisany JSON bez zmian.
- Polla w odpowiedzi procesu (`pools`) mają `description` agenta toru (puste, gdy agenta nie ma); używane jako podpowiedź po najechaniu na pool na kanwie.

## 0.34.0 — 2026-12-18
- Nowe kroki `loop_end` tylko zamykają pętlę i nie konfigurują liczenia zgodnych przejść. Istniejące procesy z `loop_check` zachowują dotychczasowe wykonanie.

## 0.33.0 — 2026-12-18
- Pole `channels` w `ProcessSpec` („Dostępny w”): `desktop`, `mail`, `salesforce`, z `input_key`, mapowaniem poczty `mail` i `show_result`. Uwagi `channel_param` i `channel_process_only`. Eksport `Channel`, `MailMap`, `CHANNEL_KINDS`.

## 0.32.0 — 2026-12-15
- Rodzaj kroku `service_call` (pool systemowy): `service_id`, `service_operation`, `call_params`. Uwagi `service_missing`, `service_source`, `service_gone`, `service_operation_gone`, `service_operation_off`, `service_params_changed`, `service_params_missing`.

## 0.31.0 — 2026-12-14
- Zadanie manualne może stać w torze agenta (agent jest asystentem).

## 0.30.0 — 2026-12-14
- Bramka z warunkami z danych: `Edge.when` (`Rule`: źródło, operator, wartość) zamiast warunku słownego. Uwagi `gate_mixed` i `gate_rule`, pytanie bramki wymagane tylko przy warunkach słownych.

## 0.29.0 — 2026-12-14
- `accepting_record` w publicznym API modułu (używa go start zbiorczy silnika).

## 0.28.0 — 2026-12-08
- Start `object` (`trigger.object_id`): parametr z rekordem dodaje się sam. Start `schedule` nie istnieje. W `param_map` pola nowego rekordu jako `parametr.pole`.

## 0.27.0 — 2026-12-08
- `GET /processes/accepting-record/{object_id}`: procesy do uruchomienia na rekordzie.

## 0.26.0 — 2026-12-07
- `Step.object_form` zastąpiony elementem formularza `object` (stary zapis migruje się przy wczytaniu). Walidacja `object_element_*`.

## 0.25.1 — 2026-12-02
- Walidacja: `trigger_param_column` (kolumna w `columns` startu, której nie ma w parametrze) i `input_table_columns` (tabela kroku ze źródłem „Dane zdarzenia” ma kolumny, których nie ma w parametrze).

## 0.25.0 — 2026-12-01
- `Trigger.kind` bez `schedule` (harmonogram to usługa wyzwalająca A19). Dawny zapis (`kind = schedule`, pole `schedule`) czyta się jako start ręczny bez parametrów, uwaga `trigger_schedule` zniknęła.

## 0.24.0 — 2026-11-28
- Publikacja wyniku: `result_update` (domyślnie `false`, nowy wynik przy każdym wejściu) i `result_missing` (`create`|`error`). Stary zapis: ustawiony `result_subject` bez `result_update` = aktualizacja włączona, `result_status` przeniesiony do formularza jako pole typu `status` ze źródłem (`const`, `input`, `step`, `field`, `data`, `tool`), nieprzenośny (np. `tpl:`) zostaje.

## 0.23.0 — 2026-11-28
- Uwaga `processes.source_unreachable`: źródło wartości (wyrażenia `step:`/`field:`/`data:`/`tool:` i pola formularza ze źródłem `step`) może wskazywać tylko krok leżący przed krokiem na drodze od startu albo od wejścia ścieżki błędu (krok ścieżki błędu widzi cały główny przebieg). `reachable_before` w `validation.py`.

## 0.22.0 — 2026-11-26
- Zaawansowane odszukanie rekordu w kroku zapisu `upsert`: `record_match` (do 8 reguł `MatchRule`: `filters` jak `record_filters`, `on_one` update|skip|fail, `on_many` update_first|fail|next) i `record_match_fallback` (create|skip|fail). Pusta lista = tryb prosty, stare procesy wczytują się bez zmian.
- Walidacja: reguła bez warunku albo z warunkiem bez pola, wartość z kroku, który nie poprzedza zapisu (`processes.object_match`), pole, którego obiekt nie ma albo które nie jest unikalne ani filtrowalne (`processes.object_match_field`, nowa zależność od A22).

## 0.21.1 — 2026-11-26
- Walidacja `processes.read_only_source`: pole bez źródła (manual bez AI) w formularzu tylko do odczytu. Stare procesy wczytują się bez zmian.

## 0.21.0 — 2026-11-26
- Krok `manual`: `object_form` (obiekt, rekordy z kroku odczytu albo jeden po kluczu, `save`). Walidacja `processes.object_form_object|records`, formularz kroku może być wtedy pusty.

## 0.20.1 — 2026-11-26
- Krok `subprocess` może stać w poolu systemowym albo w torze agenta (`ANY_POOL_KINDS`, tylko układ, wykonanie bez zmian).

## 0.20.0 — 2026-11-26
- Start `process` (Inny proces): proces pomocniczy, uruchamia go tylko krok „Uruchom proces”. Krok `subprocess`: `param_prompt` (polecenie, według którego AI buduje parametry) i `param_map` (klucz parametru → źródło albo `ask:opis`). Walidacja: wymagane parametry mają źródło albo jest polecenie, mapowanie zgodne z `inputs` podprocesu (`processes.subprocess_params_missing|changed`). Lista procesów podaje `trigger_kind`.

## 0.19.0 — 2026-11-26
- `Step.record_filters` to drzewo filtra (`FilterGroup`), dawna lista z `group` wczytuje się jako drzewo, zapis zawsze w nowym formacie.

## 0.18.0 — 2026-11-26
- `ProcessSpec.error_handling` (`default`, `process`, `none`) i `error_process_id`. Walidacja: wybrany proces wymagany, istniejący, opublikowany i inny niż ten (`processes.error_process_missing|self|gone|unpublished`). Stare procesy wczytują się z `default`.

## 0.17.0 — 2026-11-25
- `record_skip_empty`, źródła `tpl:` i `system:`, ścieżki `input:` bez wymogu startu ze zdarzenia (podproces dostaje zdarzenie), `tool:` z metadanymi (`@request`, `@status`).

## 0.16.0 — 2026-11-25
- Krok „Publikuj wynik” (`publish`, pool systemowy): formularz z źródłami pól, `result_subject` (rekord z `object_id` i `record_key`), `result_status`, `result_search`. Źródła `data:krok.ścieżka` i `tool:krok.operacja.ścieżka` w krokach obiektowych i publikacji. Walidacja uwag `publish_source` i `publish_subject`.

## 0.15.0 — 2026-11-25
- Walidacja źródeł `input:` ze ścieżką (tylko przy starcie ze zdarzenia) i `record_rows` z `input:`.

## 0.14.0 — 2026-11-25
- `Step.record_keys`: kolejne pola dopasowania upsertu (po `record_key`). Walidacja wymaga źródła dla każdego z nich.

## 0.13.0 — 2026-11-25
- Usunięto formularz zewnętrzny: `ProcessSpec.public`, `PublicForm`, `find_public`, uwagi `public_slug` i `public_slug_taken`. Zapisany klucz `public` w starych procesach jest pomijany przy wczytaniu. Start bez logowania zapewniają webhooki (A19).

## 0.12.0 — 2026-11-24
- Szkic i publikacja: `Process.spec` to szkic, `published_version` wskazuje wersję działającą, `ProcessVersion.note`. Endpointy `publish`, `versions/{n}`, `versions/{n}/restore`, `discard-draft`, `diff` (migracja `0039`). Podproces musi być opublikowany. `published_spec(s)`/`published_specs(s)` jako jedyny punkt zasady.

## 0.11.0 — 2026-11-24
- Kroki „Zapisz do obiektu” (`object_save`) i „Odczytaj z obiektu” (`object_read`) w poolu systemowym: `object_id`, `record_mode`, `record_key`, `record_map`, `record_rows`, `record_filters`, `record_limit`; uwagi grafu `object_*`.

## 0.10.1 — 2026-11-24
- Publiczne API: `create_process`, `update_process` (dla Budowniczego A21).

## 0.10.0 — 2026-11-23
- `EdgeKind` += `error` (najwyżej jeden z kroku, nie z końca; cel liczy się jako osiągalny).

## 0.9.0 — 2026-11-23
- `Step.allow_reject` (podgląd bez odrzucania); droga „gdy odrzucone” (`rework`) także z kroku `review`; `timeout_minutes` domyślnie bez limitu.

## 0.8.0 — 2026-11-24
- `ProcessSpec.public` (formularz zewnętrzny: włączony, adres, komunikat), uwagi `public_slug` i `public_slug_taken`; `find_public`. Parametr startu zdarzenia może wskazywać pole ładunku (`{"event": "a.b"}`).

## 0.7.0 — 2026-11-23
- Krok „Zadanie manualne” (`manual`): wykonuje je człowiek, wypełniając formularz `Step.form` (A20; `instructions` = polecenie). Stoi w poolu systemowym razem z oczekiwaniami (`SYSTEM_KINDS`); uwaga `manual_form` przy pustym formularzu. Schemat bazy bez zmian.

## 0.6.0 — 2026-11-23
- Bez kroku „Przegląd” — recenzja to zadanie agenta-recenzenta. `rework` z zadania = droga „gdy odrzucone” (dowolny krok, opcjonalna), z oczekiwania = ponowienie; uwaga `many_rework` zamiast `no_rework`/`many_retry`; `REVIEWING` usunięte.
- Migracja `0013`: kroki `review` → `task` (kryteria jako focus, zwrot do poprawki zostaje).

## 0.5.0 — 2026-11-23
- Ścieżka błędu: `Pool.error`; jej kroki nie muszą być osiągalne ze startu, uwaga `error_entry`, gdy nie ma kroku wejścia.
- Krok „Oczekiwanie” (`wait`, `wait_minutes`) tylko w poolu systemowym (`Pool.system`, bez agenta; uwagi `system_pool`, `system_pools`); ponowienie wcześniejszego kroku przejściem `rework` (`REWORK_SOURCES` = przegląd, oczekiwanie; uwaga `many_retry`).
- Zadanie bez wymaganego polecenia — cel pracy jest w definicji agenta, `instructions` to opcjonalny focus w procesie; `no_instructions` tylko dla przeglądu.

## 0.4.0 — 2026-11-23
- Człowiek jako opcja zadania zamiast poola i kroków: `Step.ask_human` (agent może dopytać), `Step.approval` (człowiek akceptuje wynik; odrzucenie = poprawka w zadaniu). Bez kroków „pytanie”, „akceptacja” i poola człowieka (`Pool` = agent, bez `kind`); usunięte `STEP_KINDS` i uwaga `kind_pool`.
- Migracja `0012`: akceptacja → `approval` zadania przed nią, pytanie → `ask_human` sąsiedniego zadania (krok odłączony bez rwania procesu), kroki z poola człowieka → pierwszy pool agenta.

## 0.3.0 — 2026-11-23
- `trigger` w definicji (bloczek startowy): `manual` (człowiek z czatu), `event` (nazwa zdarzenia), `schedule` (cron, 5 pól). Uwagi `trigger_event`, `trigger_schedule` (nie blokują zapisu). Stare definicje dostają `manual` (domyślna wartość, bez migracji).

## 0.2.0 — 2026-11-23
- Krok bez pola `row` — położenie na kanwie wylicza autolayout F06. Migracja `0011` usuwa `row` z zapisanych definicji i wersji.

## 0.1.0 — 2026-11-23
- Proces = poole (agent albo człowiek) + kroki (zadanie, przegląd, pytanie, akceptacja, bramka, koniec) + przejścia (dalej / do poprawki).
- Walidacja grafu jako uwagi (nie blokują zapisu, blokują uruchomienie): start, koniec, rodzaj kroku a pool, jedna droga dalej, zwrot do poprawki z przeglądu/akceptacji, gałęzie bramki (najwyżej jedna bez warunku), osiągalność, pętla bez wyjścia, brakujący agent.
- Wersje: migawka przy każdej zmianie (bez zmian = bez nowej wersji); duplikowanie z unikalną nazwą. Migracja `0010`.
